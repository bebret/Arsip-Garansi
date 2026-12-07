-- Media tambahan per barang: foto barang dan invoice (untuk pembelian online).
-- Struk memakai kolom receipt_path yang sudah ada. Idempoten.
ALTER TABLE items ADD COLUMN IF NOT EXISTS photo_path   text;
ALTER TABLE items ADD COLUMN IF NOT EXISTS invoice_path text;
