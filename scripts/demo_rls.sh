#!/usr/bin/env bash
# Bukti RLS lewat curl + psql. Jalankan dari root repo: bash scripts/demo_rls.sh
# Butuh: alice & bob sudah ada (docker compose run --rm seed), curl, docker.
set -uo pipefail

BASE_URL="${BASE_URL:-http://localhost}"
ALICE_EMAIL="${ALICE_EMAIL:-alice@example.com}"
BOB_EMAIL="${BOB_EMAIL:-bob@example.com}"
PASSWORD="${SEED_PASSWORD:?SEED_PASSWORD harus di-set (export atau dari .env)}"

pass=0
fail=0

check() {
  local label="$1" actual="$2" expected="$3"
  if [[ "$actual" == "$expected" ]]; then
    echo "  [OK]   $label = $actual"
    pass=$((pass + 1))
  else
    echo "  [FAIL] $label = $actual (harap $expected)"
    fail=$((fail + 1))
  fi
}

login() {
  curl -sS -X POST "$BASE_URL/api/auth/login" \
    -H 'Content-Type: application/json' \
    -d "{\"email\":\"$1\",\"password\":\"$PASSWORD\"}" | python -c 'import json,sys; print(json.load(sys.stdin)["access_token"])'
}

echo "1) Login alice & bob"
ALICE_TOKEN="$(login "$ALICE_EMAIL")"
BOB_TOKEN="$(login "$BOB_EMAIL")"
[[ -n "$ALICE_TOKEN" && -n "$BOB_TOKEN" ]] && echo "  token diterima" || { echo "  gagal login"; exit 1; }

curl_json() { curl -sS -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $1" "${@:2}"; }

echo "2) Alice: baca daftar + ambil satu barang"
ALICE_LIST="$(curl -sS -H "Authorization: Bearer $ALICE_TOKEN" "$BASE_URL/api/items")"
ALICE_ITEM_ID="$(echo "$ALICE_LIST" | python -c 'import json,sys; d=json.load(sys.stdin); print(d[0]["id"] if d else "")')"
check "jumlah barang alice > 0" "$([[ -n $ALICE_ITEM_ID ]] && echo yes || echo no)" "yes"
check "alice GET barang sendiri" "$(curl_json "$ALICE_TOKEN" "$BASE_URL/api/items/$ALICE_ITEM_ID")" "200"

echo "3) Bob: barang milik alice harus 404 dan tidak berubah"
curl -sS -H "Authorization: Bearer $ALICE_TOKEN" "$BASE_URL/api/items/$ALICE_ITEM_ID" > /tmp/alice_before.json
check "bob GET barang alice" "$(curl_json "$BOB_TOKEN" "$BASE_URL/api/items/$ALICE_ITEM_ID")" "404"
check "bob PUT barang alice" "$(curl_json "$BOB_TOKEN" -X PUT -H 'Content-Type: application/json' \
  -d '{"name":"diretas","purchase_date":"2024-01-01","warranty_months":1}' \
  "$BASE_URL/api/items/$ALICE_ITEM_ID")" "404"
check "bob DELETE barang alice" "$(curl_json "$BOB_TOKEN" -X DELETE "$BASE_URL/api/items/$ALICE_ITEM_ID")" "404"

curl -sS -H "Authorization: Bearer $ALICE_TOKEN" "$BASE_URL/api/items/$ALICE_ITEM_ID" > /tmp/alice_after.json
check "data alice tidak berubah" "$(cmp -s /tmp/alice_before.json /tmp/alice_after.json && echo same || echo changed)" "same"

BOB_ONLY="$(curl -sS -H "Authorization: Bearer $BOB_TOKEN" "$BASE_URL/api/items" \
  | python -c 'import json,sys; print(len(json.load(sys.stdin)))')"
echo "  bob melihat $BOB_ONLY barang (hanya miliknya)"

echo "4) Bukti langsung di psql sebagai app_user"
BOB_ID="$(curl -sS -X POST "$BASE_URL/api/auth/login" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$BOB_EMAIL\",\"password\":\"$PASSWORD\"}" >/dev/null; \
  curl -sS -H "Authorization: Bearer $BOB_TOKEN" "$BASE_URL/api/me" \
  | python -c 'import json,sys; print(json.load(sys.stdin)["id"])')"

docker compose exec -T db psql -U app_user -d warranty -v ON_ERROR_STOP=1 <<SQL
BEGIN;
SELECT set_config('app.user_id', '$BOB_ID', true);
SELECT count(*) AS baris_alice_terlihat FROM items
  WHERE id = '$ALICE_ITEM_ID';
SELECT count(*) AS total_baris_terlihat_dari_bob FROM items;
COMMIT;
SQL

echo "5) Kebijakan RLS terpasang pada tabel items"
docker compose exec -T db psql -U app_user -d warranty -c '\d+ items' | grep -E 'Row security|Policy' || true

echo
echo "hasil: $pass OK, $fail gagal"
[[ $fail -eq 0 ]]
