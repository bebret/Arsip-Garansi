/* Isi otomatis form tambah barang dari foto barang/invoice/struk.
 * Server yang memvalidasi; di sini hanya menempel hasil yang sudah bersih. */
(() => {
  const input = document.getElementById('f-extract');
  const button = document.getElementById('extract-btn');
  if (!input || !button) return;

  const targets = {
    name: document.getElementById('f-name'),
    brand: document.getElementById('f-brand'),
    store: document.getElementById('f-store'),
    purchase_date: document.getElementById('f-date'),
    warranty_months: document.getElementById('f-months'),
    price_idr: document.getElementById('f-price'),
    terms_text: document.getElementById('f-terms'),
    notes: document.getElementById('f-notes'),
  };

  // Nilai awal: kolom yang masih sama dengan ini dianggap belum diisi user,
  // jadi hasil ekstraksi boleh menimpanya.
  const initialValues = Object.fromEntries(
    Object.entries(targets).map(([key, element]) => [key, element.value]),
  );

  const status = document.createElement('p');
  status.className = 'hint';
  status.setAttribute('role', 'status');
  button.parentElement.appendChild(status);

  const say = (text, bad) => {
    status.textContent = text;
    status.classList.toggle('bad', Boolean(bad));
  };

  button.addEventListener('click', async () => {
    if (!input.files || !input.files.length) {
      say('Pilih foto dulu.', true);
      return;
    }
    button.disabled = true;
    say('Membaca gambar…');
    try {
      const body = new FormData();
      body.append('file', input.files[0]);
      const response = await fetch('/items/extract', { method: 'POST', body });
      const data = await response.json();
      if (!response.ok) {
        say(data.detail || 'Gagal membaca gambar.', true);
        return;
      }
      let filled = 0;
      for (const [key, element] of Object.entries(targets)) {
        const value = data[key];
        if (value === null || value === undefined || value === '') continue;
        // Jangan timpa yang sudah diketik user.
        if (element.value !== initialValues[key]) continue;
        element.value = value;
        filled += 1;
      }
      say(
        filled
          ? `${filled} kolom terisi dari gambar. Periksa dulu sebelum menyimpan.`
          : 'Tidak ada data yang bisa dibaca dari gambar itu.',
        !filled,
      );
    } catch (err) {
      say('Gagal menghubungi server: ' + (err?.message || err), true);
    } finally {
      button.disabled = false;
    }
  });
})();

/* Menu urutan: tutup saat klik di luar atau tekan Esc. */
(() => {
  const menu = document.getElementById('sort-menu');
  if (!menu) return;

  document.addEventListener('click', (event) => {
    if (menu.open && !menu.contains(event.target)) menu.open = false;
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && menu.open) {
      menu.open = false;
      menu.querySelector('summary')?.focus();
    }
  });
})();

/* Ringkasan arsip: minta versi terbaru (LLM bila aktif, template bila tidak). */
(() => {
  const button = document.getElementById('digest-btn');
  const text = document.getElementById('digest-text');
  if (!button || !text) return;

  button.addEventListener('click', async () => {
    const original = button.textContent;
    button.disabled = true;
    button.textContent = 'Menyusun…';
    try {
      const response = await fetch('/items/digest', { method: 'POST' });
      const data = await response.json();
      if (!response.ok) {
        text.textContent = data.detail || 'Ringkasan belum bisa dimuat.';
      } else {
        text.textContent = data.summary;
        button.textContent = data.mode === 'llm' ? 'Perbarui ringkasan' : 'Muat ulang ringkasan';
      }
    } catch (err) {
      text.textContent = 'Gagal menghubungi server: ' + (err?.message || err);
    } finally {
      button.disabled = false;
      if (button.textContent === 'Menyusun…') button.textContent = original;
    }
  });
})();
