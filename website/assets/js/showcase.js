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
        if (!copyBtn.hasAttribute('data-no-dl') && (code.startsWith('VO-') || code.startsWith('VV-'))) {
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
})();
