# Deploy ke AWS EC2 — langkah demi langkah

Panduan paling gampang: **satu EC2 + Docker Compose** (sama seperti lokal), jadi
tidak perlu belajar ECS/RDS. Perkiraan biaya dengan `t3.medium` + Elastic IP + disk
30 GB sekitar **$36/bulan**, jadi credit $100 cukup ~2,5–3 bulan.

> Jangan aktifkan RDS, ALB, atau NAT Gateway — mahal dan tidak perlu.

## 1. Sebelum mulai

1. Buka **AWS Console → Billing → Credits**, catat sisa credit dan tanggal expired.
   Kalau credit dari **AWS Academy/Vocareum**, cek aturan lab (biasanya sesi punya
   batas waktu; `Lightsail` tidak tersedia, `EC2` tersedia).
2. Pilih satu region dan konsisten, misalnya **Asia Pacific (Singapore) ap-southeast-1**
   atau **US East (N. Virginia) us-east-1**.
3. Set budget supaya tidak kaget: **Billing → Budgets → Create budget → Monthly cost**
   isi `20` USD, tambahkan email kamu.

## 2. Buat key pair (kunci SSH)

**EC2 → Network & Security → Key Pairs → Create key pair**

- Name: `arsip-key`
- Type: RSA, format `.pem`
- Download → simpan di `C:\Users\<nama>\Downloads\arsip-key.pem`

## 3. Launch EC2

**EC2 → Instances → Launch instances**

- Name: `arsip-garansi`
- AMI: **Ubuntu Server 24.04 LTS (64-bit x86)**
- Instance type: **t3.medium** (2 vCPU, 4 GB RAM)
- Key pair: `arsip-key`
- Network settings → Create security group, rules:
  - `SSH` port 22 → **My IP** (jangan `0.0.0.0/0`)
  - Add rule: `HTTP` port 80 → Anywhere `0.0.0.0/0`
  - Add rule: `HTTPS` port 443 → Anywhere `0.0.0.0/0`
- Storage: **30 GiB, gp3**
- Launch instance.

## 4. Elastic IP (IP tetap)

**EC2 → Elastic IPs → Allocate Elastic IP address → Allocate**
lalu pilih **Associate** ke instance `arsip-garansi`.

Catat IP-nya, misal `43.212.34.5` (contoh; pakai IP kamu sendiri).

> Jangan release Elastic IP selama dipakai. Public IPv4 kena ~$3,6/bulan (masuk
> hitungan $36 tadi).

## 5. Masuk ke server

Tunggu sampai Instance state **Running** dan Status check **2/2 passed**.

**Di Windows PowerShell:**

```powershell
icacls "$env:USERPROFILE\Downloads\arsip-key.pem" /inheritance:r
icacls "$env:USERPROFILE\Downloads\arsip-key.pem" /grant:r "$($env:USERNAME):(R)"
ssh -i "$env:USERPROFILE\Downloads\arsip-key.pem" ubuntu@43.212.34.5
```

**Atau di Git Bash:**

```bash
chmod 400 /c/Users/alber/Downloads/arsip-key.pem
ssh -i /c/Users/alber/Downloads/arsip-key.pem ubuntu@43.212.34.5
```

Kalau muncul pertanyaan `Are you sure you want to continue connecting` → ketik `yes`.

## 6. Install Docker + ambil kode

Di dalam server (setelah login sebagai `ubuntu`):

```bash
git clone https://github.com/bebret/Arsip-Garansi.git
cd Arsip-Garansi
bash scripts/setup_ec2.sh
```

Script itu install Docker + Compose plugin + **swap 2 GB** (penting saat build model
embedding). Setelah selesai, **logout lalu login lagi** supaya izin grup docker aktif:

```bash
exit
# ssh lagi seperti langkah 5
cd ~/Arsip-Garansi
docker compose version
```

> Kalau repo GitHub-mu private, clone pakai token/SSH key. Kalau public, perintah di
> atas langsung jalan.

## 7. Salin `.env` dari laptop

Di laptop (folder repo, PowerShell atau Git Bash):

```powershell
scp -i "$env:USERPROFILE\Downloads\arsip-key.pem" .env ubuntu@43.212.34.5:~/Arsip-Garansi/.env
```

Lalu di server edit 3 baris ini saja:

```bash
cd ~/Arsip-Garansi
nano .env
```

```env
DOMAIN=43.212.34.5.nip.io
GRAFANA_DOMAIN=grafana.43.212.34.5.nip.io
CADDY_CONFIG=Caddyfile
```

Simpan: `Ctrl+O` → Enter → `Ctrl+X`. Baris lain (password DB, `JWT_SECRET`,
`LLM_API_KEY`, `TAVILY_API_KEY`, `GRAFANA_ADMIN_PASSWORD`, `SEED_PASSWORD`) biarkan
sama seperti di laptop.

`nip.io` itu domain gratis yang otomatis mengarah ke IP kamu — tidak perlu beli domain.
Kalau punya domain sendiri (mis. `arsip.domainkamu.com`), buat A record `@` dan
`grafana` ke IP Elastic, lalu ganti dua nilai di atas dengan domain itu.

## 8. Jalankan aplikasi

```bash
docker compose up -d --build
docker compose run --rm seed
docker compose restart grafana
docker compose ps
```

Tunggu sampai semua `Up` / `healthy` (bisa 2–5 menit saat build pertama).

Cek di browser:

- Aplikasi: **https://43.212.34.5.nip.io**
- Grafana: **https://grafana.43.212.34.5.nip.io**

Kalau HTTPS `nip.io` gagal (jarang, karena rate limit Let's Encrypt), fallback cepat
ke HTTP:

```env
CADDY_CONFIG=Caddyfile.local
DOMAIN=localhost
```

lalu `docker compose up -d` dan buka `http://43.212.34.5` (login tetap jalan karena
cookie tidak dipaksa `Secure` saat `DOMAIN=localhost`). Tapi kalau bisa, pakai domain
sendiri supaya HTTPS + Caddy berjalan sesuai spec.

## 9. Akun viewer Grafana untuk dosen

Login Grafana sebagai `admin`, lalu:

**Administration → Users and access → Users → New user**

- Username: `dosen` (atau nama dosen)
- Role: **Viewer**
- Set password, Save.

Beri dosen: URL aplikasi, akun uji alice/bob, URL Grafana + akun viewer.

## 10. Auto deploy dari GitHub

**GitHub repo → Settings → Secrets and variables → Actions → New repository secret**:

| Secret | Isi |
|--------|-----|
| `AWS_HOST` | Elastic IP (`43.212.34.5`) |
| `AWS_USER` | `ubuntu` |
| `AWS_SSH_KEY` | seluruh isi file `.pem` (termasuk baris `-----BEGIN...` dan `-----END...`) |

Pastikan semua perubahan kode sudah di-commit & di-push ke `main` (termasuk
`scripts/setup_ec2.sh` dan `.github/workflows/deploy-aws.yml`).

Lalu buka **GitHub → Actions → Deploy ke AWS → Run workflow**.

Setelah berhasil, buka `.github/workflows/deploy-aws.yml`, hapus tanda `#` pada:

```yaml
  push:
    branches: [main]
```

dan nonaktifkan workflow lama **Deploy Arsip-Garansi to PC** (Actions → pilih workflow
→ menu `...` → Disable workflow), supaya push berikutnya otomatis deploy ke AWS.

## 11. Hemat credit & backup

- Cek **Billing → Budgets** sudah memberi email kalau mendekati batas.
- Backup database manual kapan saja:

  ```bash
  docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup-$(date +%F).sql
  ```

- Kalau sudah selesai demo dan tidak dipakai: `docker compose down`, lalu **stop/terminate**
  EC2. Kalau terminate, jangan lupa **release Elastic IP** supaya tidak ditagih.
- Backup EBS: EC2 → Volumes → pilih volume → Actions → Create snapshot (opsional,
  biaya kecil).

## 12. Troubleshooting cepat

| Gejala | Perbaikan |
|--------|-----------|
| `permission denied ... docker.sock` | logout/login lagi atau `newgrp docker` |
| Build mati / OOM | cek `free -h`; pastikan swap 2 GB dari `setup_ec2.sh` aktif |
| Caddy gagal ambil sertifikat | DNS harus mengarah ke IP Elastic; port 80 & 443 terbuka di Security Group; kalau Cloudflare, set DNS **grey cloud** dulu |
| Deploy GitHub Actions gagal SSH | cek `AWS_HOST`, `AWS_USER=ubuntu`, dan `AWS_SSH_KEY` berisi seluruh file `.pem` |
| Migrasi baru tidak jalan | `docker compose run --rm migrate` |
| Lupa password Grafana | reset: `docker compose exec -T grafana sh -c 'grafana cli admin reset-admin-password "$GF_SECURITY_ADMIN_PASSWORD"'` |
