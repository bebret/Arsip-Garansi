/* Perilaku halaman tanya: saran pertanyaan, autoscroll, dan state kirim. */
(() => {
  const form = document.getElementById('ask-form');
  const input = document.getElementById('question');
  const submit = document.getElementById('ask-submit');
  const chat = document.getElementById('chat');

  // Klik saran pertanyaan -> isi composer, fokus, dan kirim.
  for (const example of document.querySelectorAll('.example[data-q]')) {
    example.addEventListener('click', () => {
      if (!input) return;
      input.value = example.dataset.q;
      input.focus();
      if (form) form.requestSubmit();
    });
  }

  // Scroll ke pesan terbaru supaya jawaban tidak tersembunyi di atas.
  if (chat) chat.scrollTop = chat.scrollHeight;

  // Enter mengirim, Shift+Enter baris baru.
  if (input) {
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        if (form) form.requestSubmit();
      }
    });
    input.focus();
  }

  if (form && submit) {
    form.addEventListener('submit', () => {
      submit.disabled = true;
      submit.textContent = 'Mengirim…';
    });
  }
})();
