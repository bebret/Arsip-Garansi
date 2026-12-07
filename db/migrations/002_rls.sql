-- Fungsi bantu + kebijakan RLS. Dijalankan sebagai app_owner (pemilik tabel).
-- app_user bukan pemilik tabel dan tidak punya BYPASSRLS, jadi RLS benar-benar berlaku.

CREATE OR REPLACE FUNCTION app_user_id() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT NULLIF(current_setting('app.user_id', true), '')::uuid
$$;

ALTER TABLE items       ENABLE ROW LEVEL SECURITY;
ALTER TABLE items       FORCE  ROW LEVEL SECURITY;
ALTER TABLE item_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE item_chunks FORCE  ROW LEVEL SECURITY;

DROP POLICY IF EXISTS items_select ON items;
DROP POLICY IF EXISTS items_insert ON items;
DROP POLICY IF EXISTS items_update ON items;
DROP POLICY IF EXISTS items_delete ON items;

CREATE POLICY items_select ON items FOR SELECT USING (user_id = app_user_id());
CREATE POLICY items_insert ON items FOR INSERT WITH CHECK (user_id = app_user_id());
CREATE POLICY items_update ON items FOR UPDATE
  USING (user_id = app_user_id()) WITH CHECK (user_id = app_user_id());
CREATE POLICY items_delete ON items FOR DELETE USING (user_id = app_user_id());

DROP POLICY IF EXISTS chunks_select ON item_chunks;
DROP POLICY IF EXISTS chunks_insert ON item_chunks;
DROP POLICY IF EXISTS chunks_update ON item_chunks;
DROP POLICY IF EXISTS chunks_delete ON item_chunks;

CREATE POLICY chunks_select ON item_chunks FOR SELECT USING (user_id = app_user_id());
CREATE POLICY chunks_insert ON item_chunks FOR INSERT WITH CHECK (user_id = app_user_id());
CREATE POLICY chunks_update ON item_chunks FOR UPDATE
  USING (user_id = app_user_id()) WITH CHECK (user_id = app_user_id());
CREATE POLICY chunks_delete ON item_chunks FOR DELETE USING (user_id = app_user_id());

-- users: ENABLE tanpa FORCE. fn_register / fn_login_lookup berjalan sebagai
-- app_owner (SECURITY DEFINER); FORCE akan ikut memblokir pemilik tabel.
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS users_select_self ON users;
CREATE POLICY users_select_self ON users FOR SELECT USING (id = app_user_id());
