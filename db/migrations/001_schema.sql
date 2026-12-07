-- Skema dasar: tables + indexes. Idempoten supaya migrate bisa dijalankan ulang.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS users (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email         text UNIQUE NOT NULL,
  password_hash text NOT NULL,
  display_name  text NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS items (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id         uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name            text NOT NULL,
  brand           text,
  store           text,
  purchase_date   date NOT NULL,
  warranty_months int  NOT NULL CHECK (warranty_months >= 0),
  price_idr       bigint CHECK (price_idr >= 0),
  receipt_path    text,
  terms_text      text,
  notes           text,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS items_user_idx ON items(user_id);

CREATE TABLE IF NOT EXISTS item_chunks (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  item_id     uuid NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  chunk_index int  NOT NULL,
  content     text NOT NULL,
  embedding   vector(384) NOT NULL
);

CREATE INDEX IF NOT EXISTS item_chunks_user_idx ON item_chunks(user_id);

-- HNSW opsional pada dataset sekecil ini, tapi diminta spec.
CREATE INDEX IF NOT EXISTS item_chunks_embedding_idx
  ON item_chunks USING hnsw (embedding vector_cosine_ops);
