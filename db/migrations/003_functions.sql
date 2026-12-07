-- Register/login terjadi sebelum app.user_id diketahui, jadi lewat fungsi SECURITY DEFINER.
-- Hak akses minimum: app_user hanya bisa SELECT users miliknya (via policy) + execute fungsi ini.

CREATE OR REPLACE FUNCTION fn_register(p_email text, p_hash text, p_name text) RETURNS uuid
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  INSERT INTO users(email, password_hash, display_name)
  VALUES (lower(p_email), p_hash, p_name)
  RETURNING id
$$;

CREATE OR REPLACE FUNCTION fn_login_lookup(p_email text)
RETURNS TABLE(id uuid, password_hash text, display_name text)
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  SELECT u.id, u.password_hash, u.display_name FROM users u WHERE u.email = lower(p_email)
$$;

REVOKE ALL ON FUNCTION fn_register(text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION fn_login_lookup(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_user_id() FROM PUBLIC;

GRANT EXECUTE ON FUNCTION fn_register(text, text, text) TO app_user;
GRANT EXECUTE ON FUNCTION fn_login_lookup(text) TO app_user;
GRANT EXECUTE ON FUNCTION app_user_id() TO app_user;

GRANT SELECT ON users TO app_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON items, item_chunks TO app_user;
