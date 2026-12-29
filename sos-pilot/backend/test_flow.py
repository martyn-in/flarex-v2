import os
import secrets
import tempfile
import unittest
from uuid import uuid4
from unittest.mock import patch

from fastapi.testclient import TestClient
from api import index


class Pilot(unittest.TestCase):
    def test_round_trip(self):
        sender, operator = secrets.token_hex(20), secrets.token_hex(20)
        with tempfile.TemporaryDirectory() as tmp, patch.object(index, "local", True), patch.dict(
            os.environ, SOS_SENDER_KEY=sender, SOS_OPERATOR_KEY=operator, SOS_DB=tmp + "/test.db"
        ), TestClient(index.app) as client:
            url = "/api/sos"
            def auth(key):
                return {"Authorization": "Bearer " + key}
            data = dict(id=str(uuid4()), receipt=secrets.token_hex(32), lat=12.5, lon=78.6)
            item = url + "/" + data["id"]
            assert client.get(url, headers=auth(sender)).status_code == 401
            assert client.post(url, json=data).status_code == 401
            for bad in [dict(lat=91), dict(lon=None), dict(status="verified"), dict(lat=None, lon=None)]:
                assert client.post(url, json=data | bad, headers=auth(sender)).status_code == 422
            for _ in range(2):
                assert client.post(url, json=data, headers=auth(sender)).json()["status"] == "pending"
            rows = client.get(url, headers=auth(operator)).json()
            assert len(rows) == 1 and "receipt_hash" not in rows[0]
            assert client.get(item, headers=auth("wrong")).status_code == 404
            def change(state, key=operator):
                return client.patch(item, json=dict(status=state, note="drill"), headers=auth(key))
            assert change("verified", sender).status_code == 401
            assert change("dispatched").status_code == 409
            for state in ["verified", "dispatched", "resolved"]:
                assert change(state).status_code == 200
                assert change(state).status_code == 409
                result = client.get(item, headers=auth(data["receipt"])).json()
                assert result["status"] == state and "note" not in result
            preflight = {"Access-Control-Request-Method": "PATCH", "Origin": "https://flarex26.vercel.app"}
            assert client.options(url, headers=preflight).status_code == 200
            assert client.options(url, headers=preflight | {"Origin":"https://example.com"}).status_code == 400


if __name__ == "__main__":
    unittest.main()
