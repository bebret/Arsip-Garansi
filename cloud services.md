# PROJECT_SPEC.md: Arsip Garansi dan Struk

Spesifikasi proyek kelompok Cloud Services (COMP6991031). Dokumen ini ditulis supaya bisa langsung dibagikan ke anggota kelompok dan ke AI coding assistant.

## 1. Ringkasan

**Masalah sehari-hari:** pas barang rusak, orang lupa garansinya masih berlaku atau tidak, dan struknya entah di mana.

**Solusi:** aplikasi web tempat user menyimpan barang beserta tanggal beli, durasi garansi, foto struk, dan syarat garansi. Aplikasi menghitung status garansi dan menjawab pertanyaan bahasa bebas seperti "garansi apa yang masih aktif bulan ini?" atau "laptop saya rusak di engsel, ditanggung nggak?".

**Empat syarat tugas yang harus terpenuhi:**

| # | Syarat | Dipenuhi oleh |
|---|--------|---------------|
| 1 | Web + database, di-deploy ke URL, data tetap ada setelah logout/login | FastAPI + PostgreSQL di Docker Compose, deploy ke VPS/cloud VM |
| 2 | Vector search + satu fitur AI | Embedding syarat garansi di pgvector, fitur tanya jawab (RAG) |
| 3 | Login + Row Level Security, 2 akun uji | JWT login, kebijakan RLS di PostgreSQL, rahasia di server |
| 4 | Monitoring | Prometheus + Grafana (+ cAdvisor untuk CPU/RAM) |

## 2. Cakupan Fitur

**Wajib (MVP):**
- Register, login, logout.
- CRUD barang milik sendiri: nama, merek, toko, tanggal beli, durasi garansi (bulan), harga (opsional), syarat garansi (teks), catatan.
- Unggah dan lihat foto struk (opsional per barang).
- Daftar barang dengan status garansi: `aktif`, `segera_habis` (kurang dari 30 hari), `habis`.
- Halaman tanya jawab AI.
- Endpoint `/metrics` untuk Prometheus.

**Di luar cakupan (jangan dikerjakan dulu):** OCR otomatis struk, notifikasi email/WA, berbagi barang antar user, aplikasi mobile.

## 3. Stack dan Arsitektur

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2 (atau psycopg langsung), Alembic atau skrip SQL untuk migrasi.
- **Frontend:** halaman server-rendered (Jinja2) dengan sedikit JavaScript biasa. Tidak perlu SPA.
- **Database:** PostgreSQL 16 dengan ekstensi pgvector (image `pgvector/pgvector:pg16`).
- **Embedding:** `sentence-transformers` model `paraphrase-multilingual-MiniLM-L12-v2` (384 dimensi, gratis, jalan di CPU, tanpa API key). Model di-download saat build image, bukan saat runtime. Alternatif yang lebih ringan: `fastembed`.
- **LLM (opsional):** API LLM untuk merangkai jawaban dari hasil pencarian. Kunci API hanya di environment variable server. Kalau kunci tidak ada, sistem tetap jalan dengan jawaban berbasis template (lihat bagian 8).
- **Monitoring:** `prometheus-fastapi-instrumentator`, Prometheus, Grafana, cAdvisor.
- **Reverse proxy:** Caddy (HTTPS otomatis) di depan aplikasi.

```
Internet --> Caddy (80/443) --> app (FastAPI :8000) --> db (PostgreSQL+pgvector :5432)
                                   |
                                   +--> /metrics <-- prometheus <-- grafana
                                        cadvisor ----^
```

Hanya Caddy yang membuka port ke publik. `db`, `prometheus`, `cadvisor`, dan `/metrics` hanya bisa diakses lewat jaringan internal Docker. Grafana dibuka lewat port atau subdomain tersendiri dengan akun viewer agar dosen bisa melihat dashboard.

### Layanan Docker Compose

| Service | Image | Catatan |
|---------|-------|---------|
| `caddy` | `caddy:2` | Satu-satunya yang expose 80/443 |
| `app` | build lokal | FastAPI, konek ke DB sebagai `app_user` |
| `db` | `pgvector/pgvector:pg16` | Volume `pgdata` agar data persisten |
| `prometheus` | `prom/prometheus` | Scrape `app` dan `cadvisor` |
| `grafana` | `grafana/grafana` | Datasource Prometheus di-provision otomatis |
| `cadvisor` | `gcr.io/cadvisor/cadvisor` | Metrik CPU/RAM per container |

## 4. Struktur Repo

```
.
├── docker-compose.yml
├── .env.example            # tanpa nilai rahasia asli
├── Caddyfile
├── PROJECT_SPEC.md
├── db/
│   ├── init/01-roles.sh    # buat role app_user dari env
│   └── migrations/         # skema + RLS (bagian 5)
├── app/
│   ├── Dockerfile
│   ├── main.py
│   ├── auth.py             # hash password, JWT, dependency current_user
│   ├── db.py               # koneksi + set_config app.user_id per transaksi
│   ├── routers/            # auth, items, receipts, ask
│   ├── ai/                 # embedding.py, retrieval.py, answer.py
│   ├── templates/ static/
├── monitoring/
│   ├── prometheus.yml
│   └── grafana/provisioning/ + dashboards/
└── scripts/
    ├── seed.py             # akun alice & bob + 1-2 barang tiap akun
    ├── demo_rls.sh         # bukti RLS lewat curl
    └── load_test.py        # kirim 100+ request
```

## 5. Skema Database dan RLS

### Role database

- `app_owner`: pemilik tabel, hanya dipakai untuk migrasi (ini `POSTGRES_USER`).
- `app_user`: dipakai aplikasi saat runtime. **Bukan superuser, tidak punya `BYPASSRLS`, bukan pemilik tabel.** Kalau aplikasi konek sebagai superuser atau pemilik tabel, RLS terlewati dan demo B-tidak-bisa-baca-A akan gagal.

### Tabel

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE users (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email         text UNIQUE NOT NULL,
  password_hash text NOT NULL,
  display_name  text NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE items (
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
CREATE INDEX items_user_idx ON items(user_id);

CREATE TABLE item_chunks (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  item_id     uuid NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  chunk_index int  NOT NULL,
  content     text NOT NULL,
  embedding   vector(384) NOT NULL
);
CREATE INDEX item_chunks_user_idx ON item_chunks(user_id);
CREATE INDEX item_chunks_embedding_idx
  ON item_chunks USING hnsw (embedding vector_cosine_ops);
```

`item_chunks` menyimpan potongan teks (nama, merek, syarat garansi, catatan) beserta embedding-nya. Satu barang bisa punya beberapa chunk. Kolom `user_id` sengaja diduplikasi di sini supaya kebijakan RLS-nya sederhana dan murah.

Status garansi dihitung di query, bukan disimpan:
`purchase_date + make_interval(months => warranty_months)` sebagai tanggal akhir garansi.
Kalau nanti dibuat VIEW untuk status, wajib `WITH (security_invoker = true)` supaya RLS tetap berlaku.

### Fungsi bantu dan kebijakan RLS

```sql
-- Mengembalikan NULL kalau belum di-set, sehingga akses gagal tertutup (0 baris).
CREATE FUNCTION app_user_id() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT NULLIF(current_setting('app.user_id', true), '')::uuid
$$;

ALTER TABLE items       ENABLE ROW LEVEL SECURITY;
ALTER TABLE items       FORCE  ROW LEVEL SECURITY;
ALTER TABLE item_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE item_chunks FORCE  ROW LEVEL SECURITY;

-- items
CREATE POLICY items_select ON items FOR SELECT USING (user_id = app_user_id());
CREATE POLICY items_insert ON items FOR INSERT WITH CHECK (user_id = app_user_id());
CREATE POLICY items_update ON items FOR UPDATE
  USING (user_id = app_user_id()) WITH CHECK (user_id = app_user_id());
CREATE POLICY items_delete ON items FOR DELETE USING (user_id = app_user_id());

-- item_chunks (pola yang sama)
CREATE POLICY chunks_select ON item_chunks FOR SELECT USING (user_id = app_user_id());
CREATE POLICY chunks_insert ON item_chunks FOR INSERT WITH CHECK (user_id = app_user_id());
CREATE POLICY chunks_update ON item_chunks FOR UPDATE
  USING (user_id = app_user_id()) WITH CHECK (user_id = app_user_id());
CREATE POLICY chunks_delete ON item_chunks FOR DELETE USING (user_id = app_user_id());

-- users: hanya baris sendiri yang terlihat
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
CREATE POLICY users_select_self ON users FOR SELECT USING (id = app_user_id());
```

Login dan register terjadi sebelum `app.user_id` diketahui, jadi keduanya lewat dua fungsi `SECURITY DEFINER` milik `app_owner`. Jangan pakai `FORCE ROW LEVEL SECURITY` pada tabel `users`, karena fungsi definer berjalan sebagai pemilik dan akan ikut terblokir.

```sql
CREATE FUNCTION fn_register(p_email text, p_hash text, p_name text) RETURNS uuid
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  INSERT INTO users(email, password_hash, display_name)
  VALUES (p_email, p_hash, p_name) RETURNING id
$$;

CREATE FUNCTION fn_login_lookup(p_email text)
RETURNS TABLE(id uuid, password_hash text)
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
  SELECT id, password_hash FROM users WHERE email = p_email
$$;

REVOKE ALL ON FUNCTION fn_register(text,text,text), fn_login_lookup(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION fn_register(text,text,text), fn_login_lookup(text), app_user_id() TO app_user;

GRANT SELECT ON users TO app_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON items, item_chunks TO app_user;
```

### Cara aplikasi memakai RLS

Di setiap request yang butuh login, buka satu transaksi, lalu jalankan:

```sql
SELECT set_config('app.user_id', '<uuid dari JWT>', true);  -- true = berlaku lokal di transaksi
```

Baru setelah itu jalankan query. Nilai `app.user_id` hanya boleh berasal dari JWT yang sudah diverifikasi, tidak pernah dari body atau query string request. Ini harus diimplementasikan sekali di `db.py` sebagai dependency FastAPI, bukan diulang di tiap endpoint.

## 6. Autentikasi dan Keamanan

- Password di-hash dengan argon2 atau bcrypt. Tidak ada password plaintext di database, log, atau repo.
- JWT (HS256) berumur sekitar 60 menit, disimpan di cookie `httpOnly`, `Secure`, `SameSite=Lax`. Endpoint API juga menerima header `Authorization: Bearer <token>` supaya demo RLS lewat curl atau Postman mudah.
- Semua rahasia ada di `.env` di server (`JWT_SECRET`, password database, kunci API LLM, password Grafana). Yang masuk repo hanya `.env.example` berisi placeholder. `.env` masuk `.gitignore`.
- Foto struk disimpan di volume `/data/receipts/<user_id>/<uuid>.<ext>` dan **tidak** dilayani sebagai static file. File hanya dikirim lewat endpoint terautentikasi yang lebih dulu membaca barangnya lewat koneksi ber-RLS (kalau barang tidak terlihat, jawab 404). Alasannya: RLS hanya melindungi baris database, bukan file di disk.
- Validasi unggahan: hanya `image/jpeg`, `image/png`, `image/webp`, maksimal 5 MB, nama file diganti UUID.
- Semua query memakai parameter terikat (tidak ada string concatenation SQL).
- Rate limit sederhana pada `/api/auth/login` dan `/api/ask`.
- Teks syarat garansi adalah data dari user. Saat dimasukkan ke prompt LLM, perlakukan sebagai data dan bukan instruksi.

## 7. Endpoint API

| Method | Path | Keterangan |
|--------|------|------------|
| GET | `/healthz` | Cek hidup, tanpa login |
| GET | `/metrics` | Metrik Prometheus, hanya jaringan internal (tidak diproxy Caddy) |
| POST | `/api/auth/register` | `{email, password, display_name}` |
| POST | `/api/auth/login` | Set cookie JWT, juga mengembalikan token |
| POST | `/api/auth/logout` | Hapus cookie |
| GET | `/api/me` | Profil user yang login |
| GET | `/api/items` | Daftar barang milik sendiri, filter `?status=aktif\|segera_habis\|habis` |
| POST | `/api/items` | Buat barang, lalu hitung chunk + embedding |
| GET | `/api/items/{id}` | Detail barang |
| PUT | `/api/items/{id}` | Ubah barang, hitung ulang chunk + embedding bila teks berubah |
| DELETE | `/api/items/{id}` | Hapus barang dan chunk-nya |
| POST | `/api/items/{id}/receipt` | Unggah foto struk |
| GET | `/api/items/{id}/receipt` | Ambil foto struk (terautentikasi) |
| POST | `/api/ask` | `{question}` mengembalikan `{answer, sources[]}` |

Akses ke barang milik user lain harus menghasilkan **404** (bukan 403), karena RLS membuat barang itu tidak terlihat sama sekali.

## 8. Fitur AI: Tanya Jawab Garansi

**Indexing** (saat barang dibuat atau diubah):
1. Susun teks: nama, merek, toko, catatan, dan `terms_text`.
2. Pecah `terms_text` per paragraf (maksimal sekitar 500 karakter per chunk). Nama + merek + toko jadi satu chunk tersendiri.
3. Hitung embedding tiap chunk dengan model multilingual, simpan ke `item_chunks`.

**Menjawab pertanyaan** (`POST /api/ask`), semuanya lewat koneksi ber-RLS:
1. **Router sederhana berbasis kata kunci.** Pertanyaan bernuansa waktu ("aktif", "habis", "bulan ini", "sisa", "masih berlaku") dijawab dengan query SQL biasa atas `items` (hitung tanggal akhir garansi dan filter). Pertanyaan makna ("engsel ditanggung nggak?", "syarat klaim apa?") memakai vector search.
2. **Vector search:** embed pertanyaan, lalu
   `SELECT ... FROM item_chunks ORDER BY embedding <=> :q LIMIT 5`.
   Karena RLS aktif, hasilnya otomatis hanya milik user yang login.
3. **Gabungkan** hasil SQL (status garansi) dan hasil vector search (potongan syarat) sebagai konteks.
4. **Susun jawaban:**
   - Jika `LLM_API_KEY` tersedia: kirim konteks + pertanyaan ke LLM dengan instruksi menjawab hanya dari konteks, dan mengakui kalau datanya tidak cukup. Model diatur lewat env `LLM_MODEL`.
   - Jika tidak: jawaban berbasis template, misalnya daftar barang + status + potongan syarat paling relevan.
5. Selalu kembalikan `sources` (id barang dan potongan yang dipakai) agar jawaban bisa diverifikasi.

Catatan: dengan data sekecil ini, indeks HNSW tidak wajib. Kalau hasil terasa kurang pas di RLS, cukup hapus indeks dan biarkan pencarian berurutan.

## 9. Monitoring

**Metrik aplikasi:** `prometheus-fastapi-instrumentator` memunculkan `http_requests_total` dan `http_request_duration_seconds` (histogram) di `/metrics`.

**`monitoring/prometheus.yml` (kerangka):**
```yaml
global:
  scrape_interval: 15s
scrape_configs:
  - job_name: app
    static_configs: [{ targets: ["app:8000"] }]
  - job_name: cadvisor
    static_configs: [{ targets: ["cadvisor:8080"] }]
```

**Panel Grafana** (judul panel harus memuat satuan dan layanan, dan rentang waktu dashboard default 15 menit terakhir):

| Panel | PromQL (contoh) | Satuan |
|-------|-----------------|--------|
| Laju permintaan, layanan `app` | `sum(rate(http_requests_total{job="app"}[1m]))` | req/s |
| Waktu respons p95, layanan `app` | `histogram_quantile(0.95, sum by (le)(rate(http_request_duration_seconds_bucket{job="app"}[5m])))` | detik (atau ms) |
| CPU container `app` | `rate(container_cpu_usage_seconds_total{name=~".*app.*"}[1m])` | core |
| RAM container `app` | `container_memory_working_set_bytes{name=~".*app.*"}` | MiB |

Nama label container di cAdvisor bergantung pada nama project Compose, jadi cek dulu di Prometheus sebelum menulis query final. Datasource dan dashboard di-provision lewat file supaya Grafana langsung siap setelah `docker compose up`.

`scripts/load_test.py` mengirim minimal 100 request campuran (`/healthz`, `GET /api/items`, `POST /api/ask`) selama 1 sampai 2 menit supaya grafik terisi saat demo.

## 10. Data Uji

`scripts/seed.py` membuat:
- `alice@example.com` dengan 1 sampai 2 barang (misalnya laptop dengan syarat garansi lengkap).
- `bob@example.com` dengan 1 sampai 2 barang berbeda.

Password akun uji dibaca dari env (`SEED_PASSWORD`), tidak ditulis di repo.

## 11. Skenario Demo (mapping ke syarat tugas)

**Syarat 1: persistensi data**
1. Buka URL publik, login sebagai alice.
2. Buat satu barang baru.
3. Logout, login lagi, barang masih ada.
4. (Bonus) `docker compose restart` atau `down` lalu `up`, data masih ada karena volume `pgdata`.

**Syarat 2: vector search + AI**
1. Tanya "garansi apa yang masih aktif bulan ini?" dan tunjukkan jawaban beserta `sources`.
2. Tanya pertanyaan makna, misalnya "kalau layar retak ditanggung nggak?", dan tunjukkan potongan syarat yang terambil.

**Syarat 3: RLS** (`scripts/demo_rls.sh`)
1. Alice dan Bob masing-masing sudah punya satu catatan.
2. Alice: `GET /api/items` menampilkan catatannya, `PUT` pada catatannya berhasil.
3. Bob: `GET /api/items/{id_milik_alice}` mengembalikan 404, `PUT` atau `DELETE` pada id itu mengembalikan 404 dan data Alice tidak berubah, `GET /api/items` hanya menampilkan miliknya.
4. Tunjukkan di `psql` (sebagai `app_user` dengan `app.user_id` Bob) bahwa `SELECT * FROM items` tidak memuat baris Alice, lalu tampilkan hasil `\d+ items` yang memuat kebijakan RLS.
5. Tunjukkan bahwa `.env` ada di server dan tidak ada di repo.

**Syarat 4: monitoring**
1. Jalankan `scripts/load_test.py`.
2. Buka Grafana: tunjukkan panel req/s, p95 latensi, CPU, dan RAM, dengan satuan, rentang waktu, dan nama layanan terlihat jelas.

## 12. Environment Variables (`.env.example`)

```
POSTGRES_USER=app_owner
POSTGRES_PASSWORD=ganti_ini
POSTGRES_DB=warranty
APP_DB_PASSWORD=ganti_ini          # password role app_user
DATABASE_URL=postgresql://app_user:${APP_DB_PASSWORD}@db:5432/warranty
JWT_SECRET=ganti_dengan_string_acak_panjang
JWT_EXPIRE_MINUTES=60
EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
LLM_API_KEY=                       # opsional; kosong = jawaban template
LLM_MODEL=                         # opsional
GRAFANA_ADMIN_PASSWORD=ganti_ini
SEED_PASSWORD=ganti_ini
DOMAIN=contoh.domain.kamu          # untuk Caddy
```

## 13. Deploy

- Jalankan `docker compose up -d` di VPS atau cloud VM yang punya IP publik. Caddy mengurus HTTPS otomatis kalau ada domain.
- Kalau tidak ada domain atau port bisa dibuka, alternatifnya Cloudflare Tunnel ke service `app`.
- Pastikan dosen mendapat: URL aplikasi, dua akun uji (atau cara membuat akun), dan akses lihat ke Grafana (akun viewer).

## 14. Kriteria Selesai (Acceptance Criteria)

- [ ] Aplikasi bisa dibuka lewat URL publik, bukan localhost.
- [ ] Data barang bertahan setelah logout/login dan setelah restart container.
- [ ] `/api/ask` menjawab pertanyaan waktu (SQL) dan pertanyaan makna (vector search), lengkap dengan `sources`.
- [ ] RLS aktif di `items` dan `item_chunks`, aplikasi konek sebagai `app_user` non-superuser.
- [ ] Bob tidak bisa membaca atau mengubah barang Alice (404, data tidak berubah), dan sebaliknya.
- [ ] Tidak ada rahasia di repo, hanya di `.env` server.
- [ ] Dashboard Grafana menampilkan req/s, latensi p95, CPU, dan RAM dengan satuan, rentang waktu, dan layanan yang jelas.
- [ ] `/metrics`, `db`, dan Prometheus tidak bisa diakses dari internet.

## 15. Usulan Pembagian Kerja

| Anggota | Fokus | Output |
|---------|-------|--------|
| A | Web + database + deploy | Compose, Caddy, CRUD, persistensi, URL publik |
| B | Fitur AI | Embedding, chunking, `/api/ask`, router SQL vs vector |
| C | Login + RLS | Auth, role database, kebijakan RLS, `demo_rls.sh` |
| D | Monitoring + laporan | Prometheus, Grafana, `load_test.py`, tangkapan layar, laporan |

## 16. Jebakan Umum

- Aplikasi konek sebagai superuser atau pemilik tabel sehingga RLS tidak bekerja, dan demo B-tidak-bisa-baca-A gagal.
- `SET` tanpa `LOCAL`/`set_config(..., true)` pada connection pool membuat `app.user_id` bocor ke request user lain. Selalu set di dalam transaksi.
- View tanpa `security_invoker = true` melewati RLS.
- Foto struk dilayani sebagai file statis, sehingga siapa pun yang tahu URL-nya bisa membukanya.
- Model embedding di-download saat container pertama jalan, membuat startup lambat atau gagal di server tanpa internet. Download saat build image.
- Dimensi kolom `vector(384)` tidak cocok dengan model yang dipakai, sehingga insert error.
- `/metrics` ikut terproxy ke publik.
