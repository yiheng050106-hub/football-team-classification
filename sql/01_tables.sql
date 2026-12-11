CREATE TABLE IF NOT EXISTS ingestion (
  filename VARCHAR(160) PRIMARY KEY, fetched_at VARCHAR(48), bytes BIGINT, sha256 CHAR(64), http_status INT
);
CREATE TABLE IF NOT EXISTS batch_stats (
  split_name VARCHAR(10), team INT, observations BIGINT, tracks BIGINT, mean_height DOUBLE,
  PRIMARY KEY(split_name,team)
);
CREATE TABLE IF NOT EXISTS model_scores (
  model VARCHAR(32) PRIMARY KEY, metrics JSON NOT NULL
);
CREATE TABLE IF NOT EXISTS replay_windows (
  source VARCHAR(90), start_sec INT, team INT, observations BIGINT, uncertain BIGINT,
  PRIMARY KEY(source,start_sec,team)
);
