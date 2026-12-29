CREATE TABLE IF NOT EXISTS sos (
 id TEXT PRIMARY KEY, receipt_hash TEXT NOT NULL,
 lat DOUBLE PRECISION, lon DOUBLE PRECISION, accuracy DOUBLE PRECISION,
 landmark TEXT NOT NULL, contact TEXT NOT NULL, status TEXT NOT NULL,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sos_queue ON sos(status,created_at);
CREATE TABLE IF NOT EXISTS sos_history (
 report_id TEXT REFERENCES sos(id) ON DELETE CASCADE,
 status TEXT NOT NULL, note TEXT NOT NULL, changed_at TEXT NOT NULL,
 PRIMARY KEY(report_id,status)
);
