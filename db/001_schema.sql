CREATE TABLE IF NOT EXISTS site (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, zone TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meter (
    id TEXT PRIMARY KEY, site_id TEXT NOT NULL REFERENCES site(id),
    name TEXT NOT NULL, in_total BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS app_user (
    login TEXT PRIMARY KEY, secret TEXT NOT NULL, role TEXT NOT NULL CHECK (role IN ('specialist','admin'))
);
CREATE TABLE IF NOT EXISTS import_batch (
    id TEXT PRIMARY KEY, actor TEXT NOT NULL REFERENCES app_user(login),
    created_at TIMESTAMPTZ NOT NULL, filename TEXT NOT NULL, raw_file BYTEA NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('accepted','rejected')), note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS measurement (
    meter_id TEXT NOT NULL REFERENCES meter(id), ts TIMESTAMPTZ NOT NULL,
    kwh NUMERIC(18,6) NOT NULL CHECK (kwh >= 0),
    batch_id TEXT NOT NULL REFERENCES import_batch(id), PRIMARY KEY (meter_id,ts)
);
CREATE TABLE IF NOT EXISTS model_version (
    id TEXT PRIMARY KEY, meter_id TEXT NOT NULL REFERENCES meter(id),
    created_at TIMESTAMPTZ NOT NULL, cutoff TIMESTAMPTZ NOT NULL,
    data_hash TEXT NOT NULL, artifact TEXT NOT NULL, validation TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('candidate','published','archived','baseline'))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_published ON model_version(meter_id) WHERE state='published';
CREATE TABLE IF NOT EXISTS forecast (
    id TEXT PRIMARY KEY, meter_id TEXT NOT NULL REFERENCES meter(id),
    model_id TEXT REFERENCES model_version(id), method TEXT NOT NULL,
    target_day DATE NOT NULL, created_at TIMESTAMPTZ NOT NULL, data_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecast_hour (
    forecast_id TEXT NOT NULL REFERENCES forecast(id), ts TIMESTAMPTZ NOT NULL,
    prediction NUMERIC(18,6) NOT NULL CHECK (prediction >= 0),
    baseline NUMERIC(18,6) CHECK (baseline >= 0), PRIMARY KEY (forecast_id,ts)
);
CREATE TABLE IF NOT EXISTS quality_score (
    forecast_id TEXT NOT NULL REFERENCES forecast(id), method TEXT NOT NULL,
    n INTEGER NOT NULL CHECK (n BETWEEN 1 AND 24),
    mae DOUBLE PRECISION NOT NULL, rmse DOUBLE PRECISION NOT NULL, wape DOUBLE PRECISION,
    evaluated_at TIMESTAMPTZ NOT NULL, PRIMARY KEY (forecast_id,method)
);
CREATE TABLE IF NOT EXISTS audit_event (
    id TEXT PRIMARY KEY, actor TEXT NOT NULL REFERENCES app_user(login),
    at_time TIMESTAMPTZ NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL
);
