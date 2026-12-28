-- Dokumen garansi PDF per barang: file disimpan seperti media lain,
-- teks hasil ekstraksinya ikut di-chunk + di-embed untuk pencarian Airi.
ALTER TABLE items ADD COLUMN IF NOT EXISTS manual_path text;
ALTER TABLE items ADD COLUMN IF NOT EXISTS manual_text text;
