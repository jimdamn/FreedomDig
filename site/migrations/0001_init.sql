-- Update subscribers. Email is the key; stored lowercased.
CREATE TABLE IF NOT EXISTS subscribers (
  email       TEXT PRIMARY KEY,
  created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- Petition signatures. One per email.
CREATE TABLE IF NOT EXISTS signatures (
  email          TEXT PRIMARY KEY,
  first_initial  TEXT NOT NULL CHECK (length(first_initial) = 1),
  last_name      TEXT NOT NULL CHECK (length(last_name) BETWEEN 1 AND 50),
  city           TEXT NOT NULL CHECK (length(city) BETWEEN 1 AND 60),
  state          TEXT NOT NULL CHECK (length(state) = 2),
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
