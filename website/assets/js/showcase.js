/* Vice Custom Community Showcase Interactive Controls */
(() => {
  const toastEl = document.getElementById('vc-sc-toast');
  let toastTimer = null;

  // Universal showroom image guard: retries thumbs_hq 404s via assets/thumbs, uses data-fallback-src,
  // and swaps any unavailable garment render into a crisp colour-swatch tile.
  const thumbFallbackFor = (src) => {
    if (!src || !src.includes('/explorer/assets/thumbs_hq/')) return '';
    return src.replace('/explorer/assets/thumbs_hq/', '/explorer/assets/thumbs/').replace(/_f\d+\.webp(\?.*)?$/i, '.webp$1');
  };
  const makeSwatchTile = (host, isCard) => {
    const nm = host.getAttribute('data-piece-name') || host.getAttribute('title') || 'Outfit piece';
    const slot = host.getAttribute('data-piece-slot') || '';
    const c1 = host.getAttribute('data-piece-rgb1') || '';
    const c2 = host.getAttribute('data-piece-rgb2') || '';
    const bg = c1 ? (c2 ? `linear-gradient(135deg,${c1} 50%,${c2} 50%)` : c1) : 'linear-gradient(135deg,#ff4da6,#24e5ff)';
    const box = document.createElement('div');
    box.className = 'vc-sc-swatch-tile' + (isCard ? ' is-card' : '');
    const dot = document.createElement('span');
    dot.className = 'vc-sc-swatch-dot';
    dot.style.background = bg;
    box.appendChild(dot);
    if (slot) {
      const em = document.createElement('em');
      em.className = 'vc-sc-swatch-slot';
      em.textContent = slot;
      box.appendChild(em);
    }
    if (!isCard) {
      const st = document.createElement('strong');
      st.className = 'vc-sc-swatch-name';
      st.textContent = nm;
      box.appendChild(st);
    }
    return box;
  };
  document.querySelectorAll('.vc-sc-stage img, .vc-sc-upload-img, .vc-sc-piece-card img, .vc-sc-lb-tile img').forEach((img) => {
    if (img.classList.contains('vc-sc-car-shadow') || img.classList.contains('vc-ws-still-shadow')) {
      img.addEventListener('error', () => { img.style.display = 'none'; });
      return;
    }
    const recover = () => {
      const step = Number(img.dataset.fbStep || '0');
      const fb = img.getAttribute('data-fallback-src') || '';
      if (step === 0 && fb && fb !== img.getAttribute('src')) {
        img.dataset.fbStep = '1';
        if (fb.startsWith('http')) img.setAttribute('referrerpolicy', 'no-referrer');
        else img.removeAttribute('referrerpolicy');
        img.classList.add('is-explorer-fit');
        img.src = fb;
        return;
      }
      if (step < 2) {
        const altThumb = thumbFallbackFor(img.getAttribute('src') || '');
        if (altThumb && altThumb !== img.getAttribute('src')) {
          img.dataset.fbStep = '2';
          img.setAttribute('referrerpolicy', 'no-referrer');
          img.src = altThumb;
          return;
        }
      }
      if (step < 3 && img.classList.contains('vc-sc-car-img')) {
        img.dataset.fbStep = '3';
        img.removeAttribute('referrerpolicy');
        img.src = '/assets/screens/garage-studio.png';
        return;
      }
      img.dataset.fbStep = '9';
      const tile = img.closest('.vc-sc-lb-tile');
      if (tile) {
        tile.classList.add('is-swatch');
        img.replaceWith(makeSwatchTile(tile, false));
        return;
      }
      const pcard = img.closest('.vc-sc-piece-card');
      if (pcard) {
        img.replaceWith(makeSwatchTile(pcard, true));
        return;
      }
      img.style.visibility = 'hidden';
    };
    img.addEventListener('error', recover);
    if (img.complete && img.naturalWidth === 0) recover();
  });

  function showToast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add('is-show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove('is-show'), 2600);
  }

  async function copyText(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch {}
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch {}
    ta.remove();
    return ok;
  }

  document.addEventListener('click', async (ev) => {
    const sensBtn = ev.target.closest('[data-sens-toggle]');
    if (sensBtn) {
      const box = sensBtn.closest('.vc-sc-detail-media');
      if (box) {
        const revealed = box.classList.toggle('is-revealed');
        sensBtn.setAttribute('aria-pressed', revealed ? 'true' : 'false');
        sensBtn.textContent = revealed ? 'Hide preview' : 'Tap or hover to preview';
      }
      return;
    }

    const copyBtn = ev.target.closest('[data-copy-code]');
    if (copyBtn) {
      const code = copyBtn.getAttribute('data-copy-code') || '';
      if (!code) return;
      const ok = await copyText(code);
      if (ok) {
        const orig = copyBtn.textContent;
        copyBtn.textContent = 'Copied!';
        setTimeout(() => { copyBtn.textContent = orig; }, 1600);
        showToast('Copied ' + code + ' - paste it in Vice Custom Showcase or Import!');
        if (!copyBtn.hasAttribute('data-no-dl') && (code.startsWith('VO-') || code.startsWith('VV-') || code.startsWith('VA-'))) {
          fetch('/api/showcase.php?action=download', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({code}),
          }).then((r) => r.json()).then((d) => {
            if (d && d.ok && typeof d.downloads === 'number') {
              const card = copyBtn.closest('[data-code]') || document;
              card.querySelectorAll('.vc-sc-dl-n').forEach((n) => { n.textContent = d.downloads.toLocaleString(); });
            }
          }).catch(() => {});
        }
      } else {
        showToast('Could not copy automatically. Highlight the code and press Ctrl+C.');
      }
      return;
    }

    const linkBtn = ev.target.closest('[data-copy-url]');
    if (linkBtn) {
      const url = linkBtn.getAttribute('data-copy-url') || window.location.href;
      if (await copyText(url)) {
        showToast('Share link copied! Paste it in Discord, TikTok, or YouTube.');
      }
      return;
    }

    const likeBtn = ev.target.closest('[data-like-code]');
    if (likeBtn) {
      const code = likeBtn.getAttribute('data-like-code') || '';
      if (!code || likeBtn.disabled) return;
      likeBtn.disabled = true;
      try {
        const res = await fetch('/api/showcase.php?action=like', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({code}),
        });
        const data = await res.json();
        if (data && data.ok) {
          likeBtn.classList.toggle('is-liked', !!data.liked);
          const svg = likeBtn.querySelector('svg');
          if (svg) svg.setAttribute('fill', data.liked ? 'currentColor' : 'none');
          const num = likeBtn.querySelector('.vc-sc-like-n');
          if (num) num.textContent = Number(data.likes || 0).toLocaleString();
        } else {
          showToast(data?.error || 'Could not update like right now.');
        }
      } catch {
        showToast('Network error updating like.');
      } finally {
        likeBtn.disabled = false;
      }
      return;
    }

    const repBtn = ev.target.closest('[data-report-code]');
    if (repBtn) {
      const code = repBtn.getAttribute('data-report-code') || '';
      const reason = window.prompt('Why are you reporting ' + code + '? (e.g. broken code, spam, offensive title)');
      if (!reason || !reason.trim()) return;
      try {
        const res = await fetch('/api/showcase.php?action=report', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({code, reason: reason.trim()}),
        });
        const data = await res.json();
        showToast(data?.ok ? 'Thanks for reporting. Our moderation check has logged it.' : (data?.error || 'Could not submit report.'));
      } catch {
        showToast('Network error sending report.');
      }
    }
  });

  // ---- Interactive Web Studio (Mod Shop 360° Turntable & Boutique Scene Switcher) ----
  document.querySelectorAll('[data-web-studio]').forEach((studio) => {
    const stage = studio.querySelector('[data-ws-stage]');
    const panes = studio.querySelectorAll('[data-ws-pane]');
    const modeBtns = studio.querySelectorAll('[data-ws-mode]');
    const sceneBtns = studio.querySelectorAll('[data-ws-scene]');

    modeBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        const mode = btn.getAttribute('data-ws-mode') || 'studio';
        studio.setAttribute('data-ws-active', mode);
        modeBtns.forEach((b) => {
          const on = b.getAttribute('data-ws-mode') === mode;
          b.classList.toggle('is-on', on);
          b.setAttribute('aria-selected', on ? 'true' : 'false');
        });
        panes.forEach((p) => {
          p.hidden = p.getAttribute('data-ws-pane') !== mode;
        });
      });
    });

    sceneBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        const url = btn.getAttribute('data-ws-scene') || '';
        if (stage && url) stage.style.backgroundImage = `url("${url}")`;
        sceneBtns.forEach((b) => b.classList.toggle('is-on', b === btn));
      });
    });

    // 16-frame 360° transparent RGBA vehicle turntable (CSS sprite strip — zero CORS issues)
    const carBox = studio.querySelector('[data-ws-spin]');
    if (carBox) {
      const spinUrl = carBox.getAttribute('data-ws-spin') || '';
      const sprite = carBox.querySelector('[data-ws-sprite]');
      const shadows = carBox.querySelectorAll('[data-ws-shadow]');
      const hint = studio.querySelector('[data-ws-hint]');
      const frameBtns = studio.querySelectorAll('[data-ws-frame]');
      const autoBtn = studio.querySelector('[data-ws-autospin]');
      const FRAMES = 16;
      let frame = 0;
      let ready = false;
      let dragging = false;
      let startX = 0;
      let startFrame = 0;
      let autoOn = false;
      let raf = 0;
      let lastT = 0;

      const applyFrame = () => {
        if (!ready || !sprite) return;
        const idx = ((Math.round(frame) % FRAMES) + FRAMES) % FRAMES;
        const pos = `${(idx / (FRAMES - 1)) * 100}% 0%`;
        sprite.style.backgroundPosition = pos;
        shadows.forEach((sh) => { sh.style.backgroundPosition = pos; });
        frameBtns.forEach((b) => {
          const target = Number(b.getAttribute('data-ws-frame') || '0');
          const d = Math.min(Math.abs(idx - target), FRAMES - Math.abs(idx - target));
          b.classList.toggle('is-on', d <= 1);
        });
      };

      const tick = (now) => {
        if (!autoOn) { raf = 0; return; }
        const dt = lastT ? Math.min(0.05, (now - lastT) / 1000) : 0.016;
        lastT = now;
        if (!dragging) {
          frame = (frame + dt * 4.2) % FRAMES;
          applyFrame();
        }
        raf = requestAnimationFrame(tick);
      };

      const pre = new Image();
      pre.referrerPolicy = 'no-referrer';
      pre.onload = () => {
        if (!pre.naturalWidth || !sprite) return;
        ready = true;
        const bgUrl = `url("${spinUrl}")`;
        sprite.style.backgroundImage = bgUrl;
        shadows.forEach((sh) => { sh.style.backgroundImage = bgUrl; });
        carBox.classList.add('is-spin-ready');
        applyFrame();
      };
      pre.src = spinUrl;

      carBox.addEventListener('pointerdown', (e) => {
        if (!ready || e.button !== 0) return;
        dragging = true;
        autoOn = false;
        autoBtn?.classList.remove('is-on');
        startX = e.clientX;
        startFrame = frame;
        carBox.classList.add('is-dragging');
        carBox.setPointerCapture?.(e.pointerId);
        if (hint) hint.classList.add('is-fade');
      });
      carBox.addEventListener('pointermove', (e) => {
        if (!dragging) return;
        frame = startFrame - (e.clientX - startX) / 24;
        applyFrame();
      });
      const stopDrag = () => {
        dragging = false;
        carBox.classList.remove('is-dragging');
      };
      carBox.addEventListener('pointerup', stopDrag);
      carBox.addEventListener('pointercancel', stopDrag);

      frameBtns.forEach((b) => {
        b.addEventListener('click', () => {
          autoOn = false;
          autoBtn?.classList.remove('is-on');
          frame = Number(b.getAttribute('data-ws-frame') || '0');
          applyFrame();
        });
      });
      autoBtn?.addEventListener('click', () => {
        if (!ready) return;
        autoOn = !autoOn;
        autoBtn.classList.toggle('is-on', autoOn);
        lastT = 0;
        if (autoOn && !raf) raf = requestAnimationFrame(tick);
      });
    }
  });
})();
