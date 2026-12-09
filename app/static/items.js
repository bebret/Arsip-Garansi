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

/* Isi otomatis syarat garansi dari pencarian web (DuckDuckGo di server). */
(() => {
  const button = document.getElementById('terms-suggest-btn');
  if (!button) return;

  const nameInput = document.getElementById(button.dataset.nameInput);
  const brandInput = document.getElementById(button.dataset.brandInput);
  const termsInput = document.getElementById(button.dataset.termsInput);
  const monthsInput = button.dataset.monthsInput
    ? document.getElementById(button.dataset.monthsInput)
    : null;
  if (!termsInput) return;

  const status = document.createElement('p');
  status.className = 'hint';
  status.setAttribute('role', 'status');
  button.parentElement.insertAdjacentElement('afterend', status);

  const say = (text, bad) => {
    status.textContent = text;
    status.classList.toggle('bad', Boolean(bad));
  };

  // Judul/URL berasal dari internet: bangun lewat DOM, jangan innerHTML.
  const showSources = (sources) => {
    if (!Array.isArray(sources) || !sources.length) return;
    status.textContent = 'Terisi dari sumber berikut. Periksa dulu sebelum menyimpan: ';
    let linked = 0;
    for (const source of sources.slice(0, 3)) {
      if (!source || !source.url) continue;
      if (linked) status.append(' · ');
      const link = document.createElement('a');
      link.href = source.url;
      link.textContent = source.title || source.url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      status.append(link);
      linked += 1;
    }
  };

  button.addEventListener('click', async () => {
    const name = (nameInput?.value || '').trim();
    if (!name) {
      say('Isi nama barang dulu supaya pencariannya tepat.', true);
      nameInput?.focus();
      return;
    }
    if (
      termsInput.value.trim() &&
      !confirm('Ganti syarat garansi yang sudah ada dengan hasil pencarian web?')
    ) {
      return;
    }

    button.disabled = true;
    button.textContent = 'Mencari…';
    say('Mencari ketentuan garansi di web…');
    try {
      const response = await fetch('/items/terms-suggest', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, brand: (brandInput?.value || '').trim() }),
      });
      const data = await response.json();
      if (!response.ok) {
        say(data.detail || 'Gagal mencari ketentuan garansi.', true);
        return;
      }
      if (data.terms_text) termsInput.value = data.terms_text;
      if (monthsInput && data.warranty_months) {
        const current = monthsInput.value.trim();
        if (!current || current === '0' || current === monthsInput.defaultValue) {
          monthsInput.value = data.warranty_months;
        }
      }
      showSources(data.sources);
      if (!status.textContent) {
        say('Kolom syarat garansi terisi. Periksa dulu sebelum menyimpan.');
      }
    } catch (err) {
      say('Gagal menghubungi server: ' + (err?.message || err), true);
    } finally {
      button.disabled = false;
      button.textContent = 'Cari ketentuan garansi di web';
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
