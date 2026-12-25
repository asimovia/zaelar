-- step
-- nothing had written in it: `refused` came, and `again` stopped being unique
DROP TABLE IF EXISTS part;
-- step
-- `mail`. The table as the step before left it, for a store that has none, and what is in it stays
CREATE TABLE IF NOT EXISTS part (id TEXT PRIMARY KEY, inst TEXT NOT NULL, ord TEXT NOT NULL, n INTEGER NOT NULL, act TEXT NOT
  NULL, op TEXT NOT NULL, of TEXT NOT NULL, body TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL, mark TEXT NOT NULL,
  error TEXT NOT NULL, refused TEXT NOT NULL, looked INTEGER, again TEXT, at INTEGER NOT NULL, UNIQUE (inst, ord, n));
ALTER TABLE part ADD COLUMN mail BLOB;
-- step
-- what he was told of it, and how many times it was looked for
ALTER TABLE part ADD COLUMN told TEXT NOT NULL DEFAULT '';
ALTER TABLE part ADD COLUMN looks INTEGER NOT NULL DEFAULT 0;
-- step
-- the connector it leaves by. Those of before all left by one
ALTER TABLE part ADD COLUMN via TEXT NOT NULL DEFAULT '';
UPDATE part SET via='email';
