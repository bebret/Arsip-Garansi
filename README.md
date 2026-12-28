# Arsip Garansi dan Struk

Aplikasi web kelompok untuk mata kuliah Cloud Services (COMP6991031). Menyimpan barang
beserta tanggal beli, durasi garansi, foto struk, dan syarat garansi; menghitung status
garansi; dan menjawab pertanyaan bahasa bebas lewat gabungan SQL + vector search.

Spesifikasi lengkap ada di `cloud services.md` (PROJECT_SPEC.md).

## Stack

- **App:** FastAPI + Jinja2 (halaman server-rendered), SQLAlchemy 2 sync + psycopg 3
- **DB:** PostgreSQL 16 + pgvector (`pgvector/pgvector:pg16`), RLS di `items` & `item_chunks`
- **Auth:** argon2 password hash + JWT HS256 (cookie `httpOnly`; juga terima `Authorization: Bearer`)
- **Embedding:** `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 dim), CPU
- **LLM (opsional):** endpoint OpenAI-compatible; tanpa kunci memakai jawaban template
- **Monitoring:** Prometheus + Grafana + cAdvisor
- **Proxy:** Caddy (HTTPS otomatis di VPS, HTTP :80 saat lokal)

## Menjalankan (lokal)

```bash
cp .env.example .env      # lalu isi semua nilai "ganti_ini"
docker compose up -d --build
docker compose run --rm seed        # akun alice & bob + barang contoh
```

- App: <http://localhost> (lewat Caddy)
- Grafana: <http://127.0.0.1:3000> (admin / `GRAFANA_ADMIN_PASSWORD`)
- Prometheus: <http://127.0.0.1:9090> (hanya lokal, untuk cek target & label)

Akun uji yang dibuat `seed`: `alice@example.com` dan `bob@example.com`, password =
`SEED_PASSWORD` di `.env`.

## Asisten karakter (Airi) + DeepSeek

Halaman `/ask` menampilkan karakter Live2D dengan chat bubble. Default sekarang **Hiyori**
(`hiyori_free_t08`), model yang juga dipakai stage-web AIRI. Aktivasi cukup `.env`. Tersedia
juga **Haru** sebagai alternatif.

Semua asset di-vendor lokal di `app/static/` (pixi.js, Cubism Core, ±3 MB model) sehingga
demo tetap jalan tanpa internet. Kalau browser tidak punya WebGL, tampil fallback inisial
dan chat tetap bisa dipakai.

### Mengganti avatar

Taruh folder model di `app/static/live2d/<nama>/`, lalu cek dulu dengan validator:

```bash
python scripts/validate_live2d.py app/static/live2d/<nama>
```

Kalau lolos, tinggal set satu baris di `.env`:

```
ASSISTANT_AVATAR=/static/live2d/<nama>/<file>.model3.json
```

Tidak perlu menyentuh kode. Validator memeriksa versi Cubism, semua file yang dirujuk
(moc3, tekstur, physics, motion, ekspresi), file kosong/HTML-error, grup `Idle`/`Tap`,
dan hit area.

**Format yang didukung:** hanya **Cubism 3/4** (`*.model3.json` + `*.moc3`), karena
bundel `pixi-live2d-display` yang di-vendor adalah build `cubism4`.

| Bisa dipakai | Keterangan |
|---|---|
| Folder `*.model3.json` + `*.moc3` | Format standar Live2D Cubism 3/4 |
| `.zip` paket model resmi Live2D | Ekstrak dulu ke `app/static/live2d/<nama>/` |
| Model Cubism 2 (`.moc` + `.mtn`) | **Tidak** bisa — butuh `live2d.min.js` + build `cubism2` |
| VRM / glTF (`.vrm`) | **Tidak** bisa — butuh renderer three.js, bukan Live2D |

Kredit wajib ikut disertakan bila memakai sample Live2D, mis. Hiyori: ilustrasi
**Kani Biimu**, model **Live2D** (`ReadMe.txt` ikut di-vendor).


**Mengaktifkan DeepSeek** (tanpa ubah kode, cukup `.env`):

```
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-flash
LLM_API_KEY=sk-...
```

Catatan: dokumen API DeepSeek sudah menghentikan `deepseek-chat` dan `deepseek-v4-flash`.
Nama model yang berlaku sekarang `deepseek-flash` dan `deepseek-v4-pro`.
Tanpa kunci, `/ask` tetap menjawab lewat template deterministik.

### Pencarian web (Tavily)

Airi bisa mencari di luar arsip lewat **Tavily**, API pencarian yang dirancang untuk
LLM. Butuh kunci gratis (1.000 pencarian/bulan): buat di
<https://app.tavily.com>, lalu isi `TAVILY_API_KEY` di `.env`. Tanpa kunci, fitur web
otomatis mati dan `/ask` kembali menjawab dari arsip + template. Dua tempat yang
memakainya:

- **`/ask`** — arsip tetap dipakai lebih dulu. Web baru dicari kalau tidak ada
  barang/potongan syarat yang cocok, atau user memintanya ("cari di web",
  "ketentuan resmi", "garansi resmi"). Jawaban menyertakan link sumber, dan mode
  jawabannya `web`/`web_template`.
- **Form barang** — tombol **"Cari ketentuan garansi di web"** di dekat textarea
  syarat garansi (tambah maupun edit). Server mencari berdasarkan nama + merek,
  lalu mengisi textarea (dan durasi bulan di form tambah). Hasilnya tetap harus
  diperiksa user sebelum disimpan.

Matikan dengan `WEB_SEARCH_ENABLED=false` kalau demo harus jalan tanpa internet.
Catatan: API DeepSeek **tidak** punya fitur browsing; yang mencari adalah Tavily,
lalu hasilnya dikirim ke DeepSeek sebagai konteks.

### Dokumen garansi PDF

Tiap barang bisa punya **dokumen garansi PDF** (manual/kartu garansi). Unggah dari
form tambah barang atau dari halaman detail barang (slot "Dokumen garansi"). Server
mengekstrak teksnya dengan `pypdf` ke `items.manual_text`, lalu teks itu ikut
di-chunk + di-embed ke `item_chunks` sehingga pertanyaan di `/ask` bisa dijawab dari
isi dokumen. PDF hasil scan (tanpa lapisan teks) ditolak — pakai fitur isi otomatis
dari foto kartu garansi. Batas ukuran PDF 10 MB, halaman 40, teks 12.000 karakter.

### Guardrail (7 lapis, `app/guardrails.py`)

Guardrail jalan di dalam aplikasi, jadi berlaku juga untuk AIRI/DeepSeek maupun mode
template — bukan bergantung pada prompt model.

1. **Scope gate** — pertanyaan di luar garansi (minta kode, politik, crypto, SQL,
   permintaan kredensial, data pengguna lain) ditolak sebelum LLM dipanggil.
2. **Grounding wajib** — jawaban harus berpijak pada arsip atau hasil pencarian web.
   Kalau arsip tidak memuat jawabannya, web dicari dulu (topik garansi saja); kalau
   web juga kosong, jawaban "datanya belum cukup" dan `sources` kosong. Hasil web
   tetap diperlakukan sebagai data eksternal dan dibersihkan dari prompt-injection.
3. **Prompt contract** — system prompt melarang mengarang tanggal/syarat, memberi
   nasihat hukum/keuangan/medis, atau membahas data pengguna lain.
4. **Isolasi data** — konteks dibangun dari koneksi ber-RLS; `user_id` tidak pernah
   dikirim ke LLM.
5. **Anti prompt-injection** — teks user (`terms_text`, `catatan`) dinetralkan
   (`strip_injection`) sebelum masuk prompt dan sebelum ditampilkan.
6. **Verifikasi output** — jawaban LLM yang tidak berpijak konteks (`is_ungrounded`)
   dibuang dan diganti jawaban template.
7. **Rate limit + audit** — `/api/ask` dibatasi 20 req/menit per IP; mode + jumlah
   sumber + kutipan pertanyaan dicatat di log (tanpa rahasia).

Uji guardrail: `tests/test_guardrails.py` (10 kasus, termasuk injection dan data user lain).

### Metrik kustom & panel monitoring

Selain metrik HTTP bawaan, `/metrics` mengekspos metrik AI/web:

| Metrik | Arti |
|--------|------|
| `ask_requests_total{mode}` | Jumlah pertanyaan `/ask` per mode jawaban |
| `llm_request_seconds` | Durasi panggilan LLM (histogram) |
| `websearch_request_seconds` | Durasi pencarian web Tavily (histogram) |
| `websearch_results` | Jumlah hasil per pencarian web (histogram) |

Dashboard `monitoring/grafana/dashboards/warranty.json` punya 8 panel: 4 panel dasar
(req/s, p95, CPU, RAM) ditambah **Mode jawaban AI**, **Latensi LLM p95**,
**Latensi pencarian web p95**, dan **Respons HTTP 5xx (%)**.

**Alerting** di-provision lewat `monitoring/grafana/provisioning/alerting/alert_rules.yaml`:
aturan **"Layanan app tidak merespons"** (`up{job="app"} < 1` selama 30 detik) dikirim
ke contact point webhook `http://alert_receiver:8080/alert`. Container
`alert_receiver` (tanpa port publik) mencetak payload ke log. Demo:

```bash
docker compose stop app                 # tunggu ~1 menit, alert Firing di Grafana
docker compose logs alert_receiver      # terlihat [alert] status=firing ...
docker compose start app                # alert kembali Normal / resolved
```

## Konfigurasi penting

| Variabel | Arti |
|----------|------|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` | Role pemilik tabel (`app_owner`), hanya untuk migrasi |
| `APP_DB_PASSWORD` | Password role runtime `app_user` (non-superuser, tanpa BYPASSRLS) |
| `JWT_SECRET` | Kunci HS256; wajib string acak panjang |
| `JWT_EXPIRE_MINUTES` | Umur token (default 60) |
| `EMBEDDING_MODEL` / `EMBEDDING_DIM` | Model + dimensi; harus 384 (kolom `vector(384)`) |
| `ASSISTANT_NAME` / `ASSISTANT_AVATAR` | Nama + path model Live2D karakter di `/ask` |
| `LLM_API_KEY` / `LLM_MODEL` / `LLM_BASE_URL` | Opsional. Kosong = jawaban template |
| `TAVILY_API_KEY` | Kunci Tavily untuk pencarian web; kosong = fitur web mati |
| `WEB_SEARCH_ENABLED` | Saklar fitur web; `false` = offline |
| `WEB_SEARCH_MAX_RESULTS` | Jumlah hasil web yang dipakai (default 5) |
| `SEED_PASSWORD` | Password akun uji & load test |
| `DOMAIN` | `localhost` saat lokal, domain asli di VPS |
| `CADDY_CONFIG` | `Caddyfile.local` (HTTP :80) atau `Caddyfile` (HTTPS otomatis) |

Ganti lokal ↔ VPS dengan mengubah dua nilai di `.env` lalu `docker compose up -d`:

```
DOMAIN=arsip.domainkamu.com
CADDY_CONFIG=Caddyfile
```

## Arsitektur singkat

```
Internet --> Caddy (80/443) --> app (FastAPI :8000) --> db (Postgres+pgvector)
                                   |
                                   +--> /metrics <-- prometheus <-- grafana
                                        cadvisor ----^
```

Hanya `caddy` yang membuka port ke publik. `db`, `prometheus`, `cadvisor` tidak
mengekspos port; `/metrics` sengaja tidak di-proxy oleh Caddy.

## RLS: kenapa aman

- `app_user` bukan superuser, tidak punya `BYPASSRLS`, dan bukan pemilik tabel, jadi
  kebijakan RLS benar-benar berlaku.
- Setiap request login membuka transaksi dan menjalankan
  `set_config('app.user_id', <uuid dari JWT>, true)` **lewat hook `after_begin`** di
  `db.py`. Hook jalan di setiap transaksi, jadi `commit()` di tengah request tidak
  membuat konteks hilang atau bocor ke user lain.
- Akses ke barang user lain menghasilkan **404** (bukan 403) karena barisnya tidak
  terlihat sama sekali oleh RLS.
- Foto struk tidak pernah disajikan sebagai file statis; endpoint membaca barang lewat
  koneksi ber-RLS dulu, lalu mengirim file.

## Demo skenario

```bash
# Syarat 3: RLS — alice vs bob
export SEED_PASSWORD=<sama dengan .env>
bash scripts/demo_rls.sh

# Syarat 4: monitoring — isi grafik Grafana
docker compose run --rm load_test
```

Skrip `demo_rls.sh` memeriksa: bob GET/PUT/DELETE barang alice → 404 dan data tidak
berubah, daftar barang bob hanya miliknya, lalu menampilkan hasil `SELECT` di `psql`
sebagai `app_user` dengan `app.user_id` bob serta kebijakan RLS di `\d+ items`.
Butuh `bash` + `curl` + `docker` (Windows: Git Bash atau WSL).

## Uji

```bash
# unit test murni (tanpa DB/ML)
python -m pytest tests/
# atau
docker compose run --rm app python -m pytest tests/  # pytest ada di image
```

Unit test mencakup perhitungan status garansi (termasuk kasus akhir bulan), router kata
kunci pertanyaan, dan pemecahan chunk.

## Endpoint API

| Method | Path | Keterangan |
|--------|------|------------|
| GET | `/healthz` | Cek hidup + koneksi DB |
| GET | `/metrics` | Prometheus (jaringan internal saja) |
| POST | `/api/auth/register` | `{email, password, display_name}` |
| POST | `/api/auth/login` | Set cookie JWT + kembalikan token |
| POST | `/api/auth/logout` | Hapus cookie |
| GET | `/api/me` | Profil user login |
| GET | `/api/items?status=` | `aktif\|segera_habis\|habis` |
| POST/PUT/DELETE | `/api/items[/{id}]` | CRUD barang (tulis ulang chunk + embedding) |
| POST | `/api/items/{id}/receipt` | Unggah foto struk (JPEG/PNG/WebP ≤5 MB) |
| GET | `/api/items/{id}/receipt` | Ambil foto struk (terautentikasi) |
| POST | `/items/terms-suggest` | `{name, brand}` → `{terms_text, warranty_months, sources[]}` dari web |
| POST | `/api/ask` | `{question}` → `{answer, sources[], mode}` |

Media per barang: `photo`, `invoice`, `receipt` (JPEG/PNG/WebP ≤5 MB) dan `manual`
(PDF dokumen garansi ≤10 MB, teks diekstrak + di-embed). Unggah lewat
`POST /api/items/{id}/{kind}` atau form di halaman `/items/{id}`.

Halaman HTML: `/login`, `/register`, `/items`, `/items/{id}`, `/ask`.

## Kustomisasi query Grafana

Panel CPU/RAM memakai metrik proses app (`process_cpu_seconds_total`,
`process_resident_memory_bytes`) supaya tetap terisi di Docker Desktop, yang membuat
cAdvisor hanya melihat cgroup root (`id="/"`) dan gagal membaca layer container.

Kalau demo di Linux/VPS dan ingin metrik container dari cAdvisor, ganti query-nya di
`monitoring/grafana/dashboards/warranty.json`:

```
sum(rate(container_cpu_usage_seconds_total{name=~".*app.*"}[1m]))
sum(container_memory_working_set_bytes{name=~".*app.*"}) / 1024 / 1024
```

## Troubleshooting

- **Login tidak "nyangkut" di http://localhost:** cookie `Secure` tidak dikirim lewat
  HTTP. `config.py` mematikannya otomatis saat `DOMAIN=localhost`/`127.0.0.1`.
- **Build app lama:** model embedding diunduh saat build dan di-cache di `/models`.
  Di server tanpa internet, image hasil build di mesin ini yang dipakai.
- **Insert gagal dimensi vector:** pastikan `EMBEDDING_MODEL` menghasilkan 384 dim;
  startup akan gagal dengan pesan jelas kalau tidak cocok.
- **Panel Grafana kosong:** jalankan `docker compose run --rm load_test`, lalu pastikan
  target `app` dan `cadvisor` `UP` di Prometheus.
- **CPU/RAM kosong di Docker Desktop:** normal — cAdvisor tidak bisa membaca layer
  Docker Desktop (log `layerdb ... no such file`). Dashboard memakai metrik proses app,
  jadi panel tetap terisi. Di Linux/VPS cAdvisor tetap bisa dipakai (lihat bagian
  Kustomisasi query Grafana).

## Deploy ke VPS

1. Salin repo ke server (tanpa `.env`).
2. Buat `.env` di server dengan rahasia asli.
3. Set `DOMAIN=<domain asli>` dan `CADDY_CONFIG=Caddyfile`.
4. `docker compose up -d --build && docker compose run --rm seed`.
5. Caddy mengurus sertifikat Let's Encrypt otomatis (port 80/443 harus terbuka).
6. Serahkan ke dosen: URL publik, dua akun uji, dan akun viewer Grafana.

Alternatif tanpa domain/port publik: Cloudflare Tunnel ke service `app` (`cloudflared
tunnel --url http://app:8000`), lalu tetap pakai JWT + RLS yang sama.

## Deploy ke AWS EC2

Panduan langkah demi langkah untuk pindah ke AWS (pakai credit, satu EC2 + Docker
Compose, termasuk script `scripts/setup_ec2.sh` dan workflow
`.github/workflows/deploy-aws.yml`) ada di **[AWS_DEPLOY.md](./AWS_DEPLOY.md)**.
