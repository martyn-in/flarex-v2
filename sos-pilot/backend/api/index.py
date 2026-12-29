"""FlareX SOS. Use a separate Vercel project for this service."""
import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
local = os.getenv("SOS_LOCAL") == "1" and not os.getenv("VERCEL")
origins = os.getenv("DASHBOARD_ORIGIN", "https://flarex26.vercel.app").split(",")
if local:
    origins += ["http://localhost:3000", "http://127.0.0.1:3000"]
app.add_middleware(CORSMiddleware, allow_origins=origins,
                   allow_methods=["GET", "POST", "PATCH"],
                   allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def protect(request: Request, call_next):
    if not local and request.headers.get("x-forwarded-proto", request.url.scheme) != "https":
        return JSONResponse({"detail": "HTTPS required"}, 400)
    response = await call_next(request)
    response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                             "X-Content-Type-Options": "nosniff",
                             "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'"})
    return response


def authorize(role, header):
    sender, operator = os.getenv("SOS_SENDER_KEY", ""), os.getenv("SOS_OPERATOR_KEY", "")
    if min(len(sender), len(operator)) < 24 or sender == operator:
        raise HTTPException(503, "Configure two distinct keys")
    expected = sender if role == "sender" else operator
    if not secrets.compare_digest(header.encode(), ("Bearer " + expected).encode()):
        raise HTTPException(401, "Check access key")


def sender(authorization: str = Header("")):
    authorize("sender", authorization)


def operator(authorization: str = Header("")):
    authorize("operator", authorization)


@contextmanager
def database():
    if local:
        db = sqlite3.connect(os.getenv("SOS_DB", "sos.sqlite3"))
        db.row_factory = sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
    else:
        import psycopg
        from psycopg.rows import dict_row
        if not os.getenv("DATABASE_URL"):
            raise HTTPException(503, "Database unavailable")
        db = psycopg.connect(os.environ["DATABASE_URL"], sslmode="require",
                             row_factory=dict_row, connect_timeout=5, prepare_threshold=None)
    try:
        def query(sql, args=()):
            return db.execute(sql if local else sql.replace("?", "%s"), args)
        if local:
            for statement in Path(__file__).with_name("schema.sql").read_text().split(";"):
                if statement.strip():
                    query(statement)
        yield query
        db.commit()
    finally:
        db.close()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Report(Input):
    id: UUID
    receipt: str = Field(pattern=r"^[a-f0-9]{64}$")
    lat: float | None = Field(None, ge=-90, le=90, strict=True)
    lon: float | None = Field(None, ge=-180, le=180, strict=True)
    accuracy: float | None = Field(None, ge=0, strict=True)
    landmark: str = Field("", max_length=200)
    contact: str = Field("", max_length=60)

    @model_validator(mode="after")
    def location(self):
        if (self.lat is None) != (self.lon is None):
            raise ValueError("Incomplete coordinates")
        if self.lat is None and (len(self.landmark) < 3 or self.accuracy is not None):
            raise ValueError("Provide GPS or address")
        return self


class Decision(Input):
    status: Literal["verified", "dispatched", "resolved", "dismissed"]
    note: str = Field(min_length=3, max_length=240)


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def read_status(q, identifier, receipt):
    row = q("SELECT id,status,updated_at FROM sos WHERE id=? AND receipt_hash=?",
            (identifier, digest(receipt))).fetchone()
    if not row:
        raise HTTPException(404, "Receipt unavailable")
    return dict(row)


@app.post("/api/sos", dependencies=[Depends(sender)])
def submit(report: Report):
    identifier, ts = str(report.id), now()
    with database() as q:
        q("""INSERT INTO sos (id,receipt_hash,lat,lon,accuracy,landmark,contact,status,created_at,updated_at)
             VALUES (?,?,?,?,?,?,?,'pending',?,?) ON CONFLICT (id) DO NOTHING""",
          (identifier, digest(report.receipt), report.lat, report.lon, report.accuracy,
           report.landmark, report.contact, ts, ts))
        return read_status(q, identifier, report.receipt)


@app.get("/api/sos/{identifier}")
def status(identifier: UUID, authorization: str = Header("")):
    with database() as q:
        return read_status(q, str(identifier), authorization.removeprefix("Bearer "))


@app.get("/api/sos", dependencies=[Depends(operator)])
def inbox():
    with database() as q:
        fields = "SELECT id,lat,lon,accuracy,landmark,contact,status,created_at,updated_at,note FROM sos "
        active = q(fields + "WHERE status IN ('pending','verified','dispatched') ORDER BY created_at DESC")
        rows = [dict(row) for row in active]
        closed = q(fields + "WHERE status IN ('resolved','dismissed') ORDER BY updated_at DESC LIMIT 15")
        return rows + [dict(row) for row in closed]


@app.patch("/api/sos/{identifier}", dependencies=[Depends(operator)])
def decide(identifier: UUID, decision: Decision):
    prior = {"verified": "pending", "dispatched": "verified",
             "resolved": "dispatched", "dismissed": "pending"}
    ts = now()
    with database() as q:
        allowed = prior[decision.status]
        alternate = "verified" if decision.status == "dismissed" else allowed
        changed = q("UPDATE sos SET status=?,updated_at=?,note=? WHERE id=? AND status IN (?,?)",
                    (decision.status, ts, decision.note, str(identifier), allowed, alternate))
        if changed.rowcount != 1:
            raise HTTPException(409, "Invalid transition or stale report. Refresh.")
        q("INSERT INTO sos_history (report_id,status,note,changed_at) VALUES (?,?,?,?)",
          (str(identifier), decision.status, decision.note, ts))
        return {"id": str(identifier), "status": decision.status, "updated_at": ts}


if local:
    app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "public", html=True))
