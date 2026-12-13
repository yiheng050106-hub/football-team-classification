CREATE TABLE IF NOT EXISTS auxiliary_catalog (
  url VARCHAR(255) PRIMARY KEY,
  snapshot JSON NOT NULL
);
