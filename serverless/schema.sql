-- Draft PostgreSQL schema for a provider-neutral serverless port.
-- Not executed on a hosted database yet. Do not expose these tables directly
-- to the browser. Apply only from a trusted backend and use bound parameters.
BEGIN;
CREATE TABLE beix_site (
  id smallint PRIMARY KEY CHECK (id = 1),
  revision bigint NOT NULL CHECK (revision >= 0),
  draft jsonb NOT NULL CHECK (jsonb_typeof(draft) = 'object'),
  public jsonb NOT NULL CHECK (jsonb_typeof(public) = 'object')
);
CREATE TABLE beix_design (
  id smallint PRIMARY KEY CHECK (id = 1),
  revision bigint NOT NULL CHECK (revision >= 0),
  draft jsonb NOT NULL CHECK (jsonb_typeof(draft) = 'object'),
  public jsonb NOT NULL CHECK (jsonb_typeof(public) = 'object')
);
CREATE TABLE beix_environment (
  id smallint PRIMARY KEY CHECK (id = 1),
  config jsonb NOT NULL CHECK (jsonb_typeof(config) = 'object')
);
CREATE TABLE beix_dialogue_ai (
  id smallint PRIMARY KEY CHECK (id = 1),
  revision bigint NOT NULL CHECK (revision >= 0),
  config jsonb NOT NULL CHECK (jsonb_typeof(config) = 'object'),
  history jsonb NOT NULL CHECK (jsonb_typeof(history) = 'array'),
  day text NOT NULL CHECK (day = '' OR day ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'),
  used smallint NOT NULL CHECK (used BETWEEN 0 AND 20)
);
CREATE TABLE beix_settings (
  id smallint PRIMARY KEY CHECK (id = 1),
  approval boolean NOT NULL
);
CREATE TABLE beix_guest (
  id text PRIMARY KEY CHECK (id ~ '^[0-9a-f]{24}$'),
  nickname text NOT NULL CHECK (char_length(nickname) BETWEEN 1 AND 40),
  body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 2000),
  secret boolean NOT NULL,
  salt text NOT NULL CHECK (salt ~ '^[0-9a-f]{32}$'),
  hash text NOT NULL CHECK (hash ~ '^[0-9a-f]{128}$'),
  status text NOT NULL CHECK (status IN ('public','pending','hidden','deleted')),
  reply text NOT NULL CHECK (char_length(reply) <= 2000),
  created timestamptz NOT NULL
);
CREATE INDEX beix_guest_public_order ON beix_guest (created DESC, id DESC) WHERE status = 'public';
-- A fresh administrator is required on the target. No admin/session data is
-- accepted by the migration exporter.
CREATE TABLE beix_admin (
  id smallint PRIMARY KEY CHECK (id = 1),
  salt text NOT NULL CHECK (salt ~ '^[0-9a-f]{32}$'),
  hash text NOT NULL CHECK (hash ~ '^[0-9a-f]{128}$')
);
CREATE TABLE beix_sessions (
  token text PRIMARY KEY CHECK (token ~ '^[0-9a-f]{64}$'),
  expires bigint NOT NULL
);
CREATE INDEX beix_session_expiry ON beix_sessions (expires);
-- Use persistent, transactional rate limits (not process memory).
CREATE TABLE beix_rate_hits (
  bucket text NOT NULL,
  expires bigint NOT NULL
);
CREATE INDEX beix_rate_bucket_expiry ON beix_rate_hits (bucket, expires);
CREATE INDEX beix_rate_expiry ON beix_rate_hits (expires);
-- Store private media in bounded chunks. Backend must verify content hash and
-- MIME, authorize reads, and transactionally enforce the 256 MiB site cap.
CREATE TABLE beix_media (
  id text PRIMARY KEY CHECK (id ~ '^[0-9a-f]{64}$'),
  mime text NOT NULL CHECK (mime IN (
    'image/png','image/jpeg','image/gif','image/webp',
    'audio/mpeg','audio/mp3','audio/ogg','audio/wav','audio/x-wav',
    'audio/mp4','audio/aac','audio/webm')),
  size integer NOT NULL CHECK (size BETWEEN 1 AND 8388608)
);
CREATE TABLE beix_media_chunk (
  media_id text NOT NULL REFERENCES beix_media(id) ON DELETE CASCADE,
  chunk_index smallint NOT NULL CHECK (chunk_index BETWEEN 0 AND 15),
  sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  data bytea NOT NULL CHECK (octet_length(data) BETWEEN 1 AND 524288),
  PRIMARY KEY (media_id, chunk_index)
);
-- No browser-facing database permissions and no public view of private data.
REVOKE ALL ON beix_site, beix_design, beix_environment, beix_dialogue_ai,
  beix_settings, beix_guest, beix_admin, beix_sessions, beix_rate_hits,
  beix_media, beix_media_chunk FROM PUBLIC;
COMMIT;
