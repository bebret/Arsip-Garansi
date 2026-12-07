/* Avatar Live2D gaya AIRI (model Haru, Live2D Free Material License).
 * Kanvas selalu mengikuti ukuran kotak (resizeTo), lalu model di-scale agar
 * seluruh badan terlihat. Tanpa WebGL, tampil fallback inisial.
 */
(() => {
  const script = document.currentScript;
  const modelUrl =
    script?.dataset.model || '/static/live2d/hiyori/runtime/hiyori_free_t08.model3.json';
  const name = script?.dataset.name || 'Airi';

  const canvas = document.getElementById('live2d-canvas');
  const wrap = canvas?.parentElement?.classList.contains('avatar-wrap')
    ? canvas.parentElement
    : canvas?.parentElement;
  const fallback = document.getElementById('avatar-fallback');
  const form = document.getElementById('ask-form');
  const submit = document.getElementById('ask-submit');

  const showFallback = (reason) => {
    if (fallback) fallback.classList.add('visible');
    if (canvas) canvas.style.display = 'none';
    if (reason) console.warn('[avatar]', reason);
  };

  if (!canvas || !wrap) return;
  if (typeof PIXI === 'undefined' || !PIXI.live2d) {
    return showFallback('PIXI / pixi-live2d-display tidak termuat');
  }

  let app;
  try {
    app = new PIXI.Application({
      view: canvas,
      resizeTo: wrap, // kanvas ikut ukuran kotak, bukan default 800x600
      autoStart: true,
      transparent: true,
      antialias: true,
      resolution: Math.min(window.devicePixelRatio || 1, 2),
      autoDensity: true,
    });
  } catch (err) {
    return showFallback(err?.message || String(err));
  }

  PIXI.live2d.Live2DModel.from(modelUrl, { autoInteract: true })
    .then((model) => {
      app.stage.addChild(model);

      // Ukuran asli model (bukan hasil scale) diambil sekali.
      const baseWidth = model.internalModel.width || model.width;
      const baseHeight = model.internalModel.height || model.height;

      const fit = () => {
        const width = app.renderer.width / app.renderer.resolution;
        const height = app.renderer.height / app.renderer.resolution;
        if (!width || !height || !baseWidth || !baseHeight) return;

        // Cover, bukan contain: karakter mengisi panggung (whitespace kiri penuh).
        // Live2DModel tidak punya `anchor`, jadi posisi dihitung dari ukuran
        // terskala: horizontal center, alas model menempel di dasar panggung.
        const scale = Math.max(width / baseWidth, height / baseHeight);
        model.scale.set(scale);
        model.position.set(
          width / 2 - (baseWidth * scale) / 2,
          height - baseHeight * scale,
        );
      };

      fit();
      if (app.renderer.resize) app.renderer.on('resize', fit);
      window.addEventListener('resize', fit);

      // resizeTo hanya mengukur sekali saat init. Kalau tata letak berubah
      // setelahnya (tinggi chat, font loading), kanvas harus ikut.
      if (typeof ResizeObserver !== 'undefined') {
        new ResizeObserver(() => {
          app.renderer.resize(wrap.clientWidth, wrap.clientHeight);
          fit();
        }).observe(wrap);
      }

      // Hiyori hanya punya hit area "Body"; Haru punya Head+Body.
      // Fallback ke motion pertama yang tersedia supaya tidak error.
      const tapMotions = ['Tap', 'TapBody', 'Flick'];
      const playTap = () => {
        for (const group of tapMotions) {
          try {
            model.motion(group);
            return;
          } catch {
            /* coba grup berikutnya */
          }
        }
      };

      model.on('hit', (areas) => {
        if (areas.includes('Head') || areas.includes('Body')) playTap();
      });

      if (form) {
        form.addEventListener('submit', () => {
          playTap();
          if (submit) {
            submit.disabled = true;
            submit.textContent = 'Mikir…';
          }
        });
      }

      document.body.dataset.avatarReady = 'true';
      if (fallback) fallback.classList.remove('visible');
    })
    .catch((err) => showFallback(err?.message || String(err)));

  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    app.stop();
    app.render();
  }

  window.__airiAvatar = { app, name };
})();
