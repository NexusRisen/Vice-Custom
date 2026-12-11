/* Vice Custom Community Showcase Interactive Controls */
(() => {
  const toastEl = document.getElementById('vc-sc-toast');
  let toastTimer = null;

  // Automatic fallback to GTA VI Explorer renders if an uploaded thumbnail fails to load
  document.querySelectorAll('img[data-fallback-src]').forEach((img) => {
    const swap = () => {
      const fb = img.getAttribute('data-fallback-src');
      if (!fb || img.dataset.fbApplied) return;
      img.dataset.fbApplied = '1';
      img.setAttribute('referrerpolicy', 'no-referrer');
      img.classList.add('is-explorer-fit');
      img.src = fb;
    };
    img.addEventListener('error', swap, {once: true});
    if (img.complete && img.naturalWidth === 0) swap();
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
