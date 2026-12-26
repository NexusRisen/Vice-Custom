/* Vice Custom - Miami Beach Sunset Canvas & Interactive UI */
(function () {
  'use strict';
  if (window.__vcMiamiInit) return;
  window.__vcMiamiInit = true;

  // ---- Toast helper ----
  window.vcToast = function (msg) {
    let el = document.getElementById('vc-toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'vc-toast';
      el.className = 'vc-toast';
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove('show'), 2800);
  };

  // ---- Sticky Nav Scroll & Mobile Drawer (tap-outside & Escape close) ----
  const nav = document.querySelector('.vc-nav');
  if (nav) {
    window.addEventListener('scroll', () => {
      nav.classList.toggle('is-scrolled', window.scrollY > 18);
    }, { passive: true });
    const toggle = nav.querySelector('.vc-nav-toggle');
    if (toggle) {
      const closeNav = () => {
        nav.classList.remove('nav-open');
        toggle.setAttribute('aria-expanded', 'false');
      };
      toggle.addEventListener('click', (e) => {
        e.stopPropagation();
        nav.classList.toggle('nav-open');
        toggle.setAttribute('aria-expanded', nav.classList.contains('nav-open') ? 'true' : 'false');
      });
      document.addEventListener('click', (e) => {
        if (nav.classList.contains('nav-open') && !nav.contains(e.target)) closeNav();
      });
      document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') closeNav();
      });
    }
  }

  // ---- Screenshot Lightbox Zoom (tap any showcase/hero preview) ----
  const lightbox = document.getElementById('vc-lightbox');
  const lightboxImg = document.getElementById('vc-lightbox-img');
  if (lightbox && lightboxImg) {
    const closeLb = () => {
      lightbox.classList.remove('is-open');
      lightbox.setAttribute('aria-hidden', 'true');
    };
    document.querySelectorAll('.vc-window-img, #vc-showcase-img, .vc-zoomable').forEach((img) => {
      img.addEventListener('click', () => {
        lightboxImg.src = img.currentSrc || img.src;
        lightboxImg.alt = img.alt || 'Vice Custom preview';
        lightbox.classList.add('is-open');
        lightbox.setAttribute('aria-hidden', 'false');
      });
    });
    lightbox.addEventListener('click', (e) => {
      if (e.target === lightbox || e.target.closest('.vc-lightbox-close')) closeLb();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && lightbox.classList.contains('is-open')) closeLb();
    });
  }

  // ---- Scroll Reveal ----
  const reveals = document.querySelectorAll('.vc-reveal');
  if (reveals.length && 'IntersectionObserver' in window) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) {
          e.target.classList.add('is-in');
          io.unobserve(e.target);
        }
      });
    }, { threshold: 0.08 });
    reveals.forEach((el) => io.observe(el));
  } else {
    reveals.forEach((el) => el.classList.add('is-in'));
  }

  // ---- Animated Miami Beach Sunset & Ocean Shimmer Canvas ----
  const canvas = document.getElementById('vc-miami-canvas');
  if (canvas && canvas.getContext) {
    const ctx = canvas.getContext('2d');
    const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let w = 0, h = 0, dpr = Math.min(window.devicePixelRatio || 1, 2);
    let mx = 0.5, my = 0.4;

    const stars = Array.from({ length: 65 }, () => ({
      x: Math.random(),
      y: Math.random() * 0.44,
      r: Math.random() * 1.4 + 0.4,
      p: Math.random() * Math.PI * 2,
    }));

    const bokeh = Array.from({ length: 24 }, () => ({
      x: Math.random(),
      y: 0.25 + Math.random() * 0.65,
      vx: (Math.random() - 0.5) * 0.00018,
      vy: -0.00012 - Math.random() * 0.0002,
      r: Math.random() * 2.4 + 1.1,
      col: Math.random() > 0.45 ? 'rgba(0,240,255,' : 'rgba(255,209,102,',
    }));

    const buildings = [
      [0.02, 0.045, 0.13], [0.068, 0.036, 0.18], [0.11, 0.052, 0.12],
      [0.17, 0.032, 0.22], [0.205, 0.042, 0.15], [0.26, 0.038, 0.11],
      [0.68, 0.042, 0.14], [0.728, 0.035, 0.21], [0.77, 0.048, 0.16],
      [0.825, 0.034, 0.24], [0.865, 0.046, 0.15], [0.92, 0.055, 0.12],
    ];

    function resize() {
      const rect = canvas.getBoundingClientRect();
      w = Math.max(300, rect.width);
      h = Math.max(420, rect.height);
      dpr = Math.min(window.devicePixelRatio || 1, w < 640 ? 1.5 : 2);
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function drawPalm(baseX, baseY, height, lean, sway, flip) {
      ctx.save();
      ctx.translate(baseX, baseY);
      const topX = lean * height + sway * 16;
      const topY = -height;

      // Trunk silhouette
      ctx.strokeStyle = 'rgba(7, 7, 22, 0.88)';
      ctx.lineWidth = Math.max(7, height * 0.036);
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.quadraticCurveTo(topX * 0.35, -height * 0.55, topX, topY);
      ctx.stroke();

      // Fronds
      const angles = [-2.5, -1.9, -1.25, -0.55, 0.05, 0.62, 1.15];
      angles.forEach((a, idx) => {
        const ang = (flip ? Math.PI - a : a) + sway * 0.12 * (idx % 2 === 0 ? 1 : -1);
        const len = height * (0.28 + (idx % 3) * 0.055);
        const ex = topX + Math.cos(ang) * len;
        const ey = topY + Math.sin(ang) * len + len * 0.24;
        const cx = topX + Math.cos(ang) * len * 0.52;
        const cy = topY + Math.sin(ang) * len * 0.35 - 10;

        ctx.strokeStyle = 'rgba(8, 9, 26, 0.86)';
        ctx.lineWidth = 3.2;
        ctx.beginPath();
        ctx.moveTo(topX, topY);
        ctx.quadraticCurveTo(cx, cy, ex, ey);
        ctx.stroke();
      });
      ctx.restore();
    }

    function draw(ts) {
      const t = (ts || 0) * 0.001;
      const horizonY = h * 0.64;

      // Sky gradient (twilight violet -> Miami flamingo -> warm sunset tangerine)
      const sky = ctx.createLinearGradient(0, 0, 0, horizonY);
      sky.addColorStop(0.0, '#07081a');
      sky.addColorStop(0.42, '#1a0f38');
      sky.addColorStop(0.76, '#641a52');
      sky.addColorStop(0.94, '#d93877');
      sky.addColorStop(1.0, '#ff8d49');
      ctx.fillStyle = sky;
      ctx.fillRect(0, 0, w, horizonY);

      // Twinkling stars in upper twilight sky
      stars.forEach((s) => {
        const alpha = 0.22 + 0.52 * (0.5 + 0.5 * Math.sin(t * 1.7 + s.p));
        ctx.fillStyle = `rgba(235, 245, 255, ${alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(s.x * w, s.y * h, s.r, 0, Math.PI * 2);
        ctx.fill();
      });

      // Glowing Vice Sunset Sun (adapts cleanly for portrait phones)
      const isPortrait = w < 640;
      const sunX = w * (isPortrait ? 0.5 : (0.54 + (mx - 0.5) * 0.03));
      const sunY = horizonY - Math.min(w, h) * (isPortrait ? 0.14 : 0.06);
      const sunR = Math.min(w, h) * (isPortrait ? 0.22 : 0.16);

      const glow = ctx.createRadialGradient(sunX, sunY, sunR * 0.2, sunX, sunY, sunR * 2.5);
      glow.addColorStop(0, 'rgba(255, 214, 110, 0.55)');
      glow.addColorStop(0.45, 'rgba(255, 46, 147, 0.28)');
      glow.addColorStop(1, 'rgba(255, 46, 147, 0)');
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, w, horizonY + 40);

      ctx.save();
      ctx.beginPath();
      ctx.arc(sunX, sunY, sunR, 0, Math.PI * 2);
      ctx.clip();
      const sunGrad = ctx.createLinearGradient(sunX, sunY - sunR, sunX, sunY + sunR);
      sunGrad.addColorStop(0, '#fff29c');
      sunGrad.addColorStop(0.5, '#ff8e47');
      sunGrad.addColorStop(1, '#ff2e93');
      ctx.fillStyle = sunGrad;
      ctx.fillRect(sunX - sunR, sunY - sunR, sunR * 2, sunR * 2);
      // Iconic retro Miami sun horizontal horizon slices
      ctx.fillStyle = 'rgba(28, 12, 46, 0.55)';
      for (let i = 0; i < 6; i++) {
        const sy = sunY + sunR * (0.14 + i * 0.14);
        ctx.fillRect(sunX - sunR, sy, sunR * 2, 1.8 + i * 1.1);
      }
      ctx.restore();

      // Art Deco Ocean Drive skyline silhouette
      buildings.forEach(([bx, bw, bh], idx) => {
        const x = bx * w;
        const bwPx = bw * w;
        const bhPx = bh * h;
        ctx.fillStyle = 'rgba(11, 10, 30, 0.84)';
        ctx.fillRect(x, horizonY - bhPx, bwPx, bhPx);
        // Subtle neon hotel roof stripe
        ctx.fillStyle = idx % 2 === 0 ? 'rgba(0, 240, 255, 0.55)' : 'rgba(255, 46, 147, 0.55)';
        ctx.fillRect(x + 2, horizonY - bhPx + 3, bwPx - 4, 2);
      });

      // Biscayne Bay Ocean water
      const sea = ctx.createLinearGradient(0, horizonY, 0, h);
      sea.addColorStop(0, '#1e1342');
      sea.addColorStop(0.32, '#0d193a');
      sea.addColorStop(1, '#060916');
      ctx.fillStyle = sea;
      ctx.fillRect(0, horizonY, w, h - horizonY);

      // Animated shimmering ocean sun reflection bands
      for (let row = 0; row < 26; row++) {
        const p = row / 26;
        const y = horizonY + 4 + Math.pow(p, 1.45) * (h - horizonY - 8);
        const wave = Math.sin(t * 2.1 + row * 0.72) * (12 + p * 26);
        const rw = sunR * (1.55 - p * 0.75) + Math.sin(t * 1.4 + row) * 14;
        ctx.fillStyle = row % 3 === 0
          ? `rgba(0, 240, 255, ${(0.18 * (1 - p * 0.65)).toFixed(3)})`
          : `rgba(255, 165, 92, ${(0.36 * (1 - p * 0.68)).toFixed(3)})`;
        ctx.fillRect(sunX - rw / 2 + wave * 0.35, y, rw, 2 + p * 2.6);
      }

      // Swaying Miami Beach palms framing left & right edges
      const sway = Math.sin(t * 0.85);
      drawPalm(w * 0.03, h * 1.02, h * 0.56, 0.24, sway, false);
      drawPalm(w * 0.11, h * 1.04, h * 0.39, 0.16, sway * 0.8 + 0.2, false);
      drawPalm(w * 0.97, h * 1.02, h * 0.58, -0.24, -sway, true);
      drawPalm(w * 0.89, h * 1.04, h * 0.41, -0.15, -sway * 0.75, true);

      // Floating neon bokeh particles
      bokeh.forEach((b) => {
        if (!reduced) {
          b.x = (b.x + b.vx + 1) % 1;
          b.y += b.vy;
          if (b.y < 0.05) b.y = 0.95;
        }
        const alpha = 0.18 + 0.22 * Math.sin(t * 2 + b.x * 12);
        ctx.fillStyle = b.col + alpha.toFixed(3) + ')';
        ctx.beginPath();
        ctx.arc(b.x * w, b.y * h, b.r, 0, Math.PI * 2);
        ctx.fill();
      });

      if (!reduced) {
        requestAnimationFrame(draw);
      }
    }

    resize();
    draw(0);
    window.addEventListener('resize', () => { resize(); draw(0); }, { passive: true });
    window.addEventListener('mousemove', (e) => {
      mx = e.clientX / Math.max(1, window.innerWidth);
      my = e.clientY / Math.max(1, window.innerHeight);
    }, { passive: true });
    requestAnimationFrame(draw);
  }

  // ---- Hero Preview Quick-Switcher (4 live desktop captures) ----
  const heroThumbs = document.querySelectorAll('[data-hero-thumb]');
  const heroImg = document.getElementById('vc-hero-preview-img');
  const heroTitle = document.getElementById('vc-hero-win-title');
  if (heroThumbs.length && heroImg) {
    heroThumbs.forEach((btn) => {
      btn.addEventListener('click', () => {
        heroThumbs.forEach((b) => b.classList.remove('is-active'));
        btn.classList.add('is-active');
        heroImg.style.opacity = '0.22';
        setTimeout(() => {
          heroImg.src = btn.dataset.img || heroImg.src;
          heroImg.alt = btn.dataset.alt || heroImg.alt;
          if (heroTitle && btn.dataset.label) heroTitle.textContent = btn.dataset.label;
          heroImg.style.opacity = '1';
        }, 110);
      });
    });
  }

  // ---- Interactive Desktop Cursor Spotlight & 3D Hero Window Tilt ----
  const supportsHover = window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches;
  const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (supportsHover && !reducedMotion) {
    document.querySelectorAll('.vc-card, .vc-stat-tile, .vc-step-card').forEach((card) => {
      card.addEventListener('pointermove', (e) => {
        const r = card.getBoundingClientRect();
        card.style.setProperty('--mx', (e.clientX - r.left) + 'px');
        card.style.setProperty('--my', (e.clientY - r.top) + 'px');
      }, { passive: true });
    });

    const heroWin = document.querySelector('.vc-hero-stage .vc-window');
    if (heroWin) {
      heroWin.addEventListener('pointermove', (e) => {
        const r = heroWin.getBoundingClientRect();
        const rx = ((e.clientY - r.top) / r.height - 0.5) * -4.2;
        const ry = ((e.clientX - r.left) / r.width - 0.5) * 4.8;
        heroWin.style.transform = `perspective(1100px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg)`;
      }, { passive: true });
      heroWin.addEventListener('pointerleave', () => {
        heroWin.style.transform = '';
      });
    }
  }

  // ---- Interactive Screenshot Studio Tabs ----
  const tabBtns = document.querySelectorAll('[data-showcase-tab]');
  if (tabBtns.length) {
    const imgEl = document.getElementById('vc-showcase-img');
    const titleEl = document.getElementById('vc-showcase-title');
    const descEl = document.getElementById('vc-showcase-desc');
    const listEl = document.getElementById('vc-showcase-bullets');
    const badgeEl = document.getElementById('vc-showcase-badge');

    tabBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        tabBtns.forEach((b) => b.classList.remove('is-active'));
        btn.classList.add('is-active');
        if (imgEl) {
          imgEl.style.opacity = '0.2';
          setTimeout(() => {
            imgEl.src = btn.dataset.img || imgEl.src;
            imgEl.alt = btn.dataset.title || '';
            imgEl.style.opacity = '1';
          }, 120);
        }
        if (titleEl) titleEl.textContent = btn.dataset.title || '';
        if (descEl) descEl.textContent = btn.dataset.desc || '';
        if (badgeEl) badgeEl.textContent = btn.dataset.badge || '';
        if (listEl && btn.dataset.bullets) {
          const items = btn.dataset.bullets.split('|');
          listEl.innerHTML = items.map((x) => '<li>' + x.replace(/</g, '&lt;') + '</li>').join('');
        }
      });
    });
  }

  // ---- Interactive Tip Widget (PayPal + Stripe/Ko-fi) ----
  const tipRoot = document.querySelector('[data-tip-widget]');
  if (tipRoot) {
    let freq = 'once';
    let amount = 10;
    const ppBtn = tipRoot.querySelector('[data-tip-paypal]');
    const cardBtn = tipRoot.querySelector('[data-tip-card]');
    const labelEl = tipRoot.querySelector('[data-tip-summary]');
    const customInput = tipRoot.querySelector('[data-tip-custom]');

    function updateTipLinks() {
      const clean = Math.max(1, Math.min(500, Math.round(Number(amount) || 10)));
      const base = 'https://www.paypal.com/donate/?business=billing%40genacnh.com&item_name=Vice+Custom+Tip&currency_code=USD&amount=' + clean + (freq === 'monthly' ? '&recurring=1' : '');
      if (ppBtn) ppBtn.href = base;
      if (cardBtn) cardBtn.href = 'https://ko-fi.com/genacnh';
      if (labelEl) {
        labelEl.textContent = '$' + clean + ' USD ' + (freq === 'monthly' ? 'monthly' : 'one-time') + ' tip directly to NexusRisen';
      }
    }

    tipRoot.querySelectorAll('[data-tip-freq]').forEach((b) => {
      b.addEventListener('click', () => {
        tipRoot.querySelectorAll('[data-tip-freq]').forEach((x) => x.classList.remove('is-active'));
        b.classList.add('is-active');
        freq = b.dataset.tipFreq;
        updateTipLinks();
      });
    });

    tipRoot.querySelectorAll('[data-tip-amt]').forEach((b) => {
      b.addEventListener('click', () => {
        tipRoot.querySelectorAll('[data-tip-amt]').forEach((x) => x.classList.remove('is-active'));
        b.classList.add('is-active');
        amount = Number(b.dataset.tipAmt) || 10;
        if (customInput) customInput.value = '';
        updateTipLinks();
      });
    });

    if (customInput) {
      customInput.addEventListener('input', () => {
        const val = Number(customInput.value);
        if (val >= 1) {
          tipRoot.querySelectorAll('[data-tip-amt]').forEach((x) => x.classList.remove('is-active'));
          amount = val;
          updateTipLinks();
        }
      });
    }
    updateTipLinks();
  }

  // ---- Copy buttons (SHA-256 / JSON / commands) ----
  document.querySelectorAll('[data-copy-target]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = document.getElementById(btn.dataset.copyTarget);
      if (!target) return;
      const text = target.textContent || target.value || '';
      if (navigator.clipboard && text) {
        navigator.clipboard.writeText(text.trim()).then(() => window.vcToast('Copied to clipboard!'));
      }
    });
  });
  document.querySelectorAll('[data-copy-text]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const text = btn.dataset.copyText || '';
      if (navigator.clipboard && text) {
        navigator.clipboard.writeText(text.trim()).then(() => {
          const sp = btn.querySelector('span');
          const orig = sp ? sp.textContent : '';
          if (sp) sp.textContent = 'Copied!';
          btn.classList.add('is-copied');
          window.vcToast('SHA-256 copied to clipboard!');
          setTimeout(() => { if (sp) sp.textContent = orig; btn.classList.remove('is-copied'); }, 1500);
        });
      }
    });
  });

  // ---- OS Verify Command Tabs (releases.php) ----
  document.querySelectorAll('[data-verify-os]').forEach((tab) => {
    tab.addEventListener('click', () => {
      const box = document.getElementById('vc-ps-verify');
      if (!box || !tab.dataset.cmd) return;
      box.textContent = tab.dataset.cmd;
      document.querySelectorAll('[data-verify-os]').forEach((b) => b.classList.toggle('is-active', b === tab));
    });
  });

  // ---- Highlight Visitor's OS Download Button & Card (Windows / macOS / Linux stay all visible) ----
  (function () {
    const ua = (navigator.userAgent || '').toLowerCase();
    const plat = ((navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || '').toLowerCase();
    let osKey = '';
    if (!/iphone|ipad|ipod|android/.test(ua)) {
      if (plat.includes('mac') || ua.includes('mac os x')) osKey = 'macos';
      else if (plat.includes('linux') || ua.includes('linux')) osKey = 'linux';
      else if (plat.includes('win') || ua.includes('windows')) osKey = 'windows';
    }
    if (!osKey) return;
    document.querySelectorAll('[data-os-dl]').forEach((btn) => {
      btn.classList.toggle('is-detected', btn.dataset.osDl === osKey);
    });
    if (osKey !== 'windows') {
      document.querySelectorAll('[data-os-card]').forEach((card) => {
        card.classList.toggle('primary', card.dataset.osCard === osKey);
      });
    }
  })();

  // ---- Real-Time GarlicSaves Free/Priority Queue & Discord Live Polling (every 3s while visible) ----
  const liveGarlicEl = document.getElementById('vc-live-garlic');
  const liveGarlicSubEl = document.getElementById('vc-live-garlic-sub');
  const liveFreeQEl = document.getElementById('vc-live-free-q');
  const liveFreeSubEl = document.getElementById('vc-live-free-sub');
  const liveWorkersEl = document.getElementById('vc-live-workers');
  const livePrioSubEl = document.getElementById('vc-live-prio-sub');
  const liveDiscordEl = document.getElementById('vc-live-discord-online');
  if (liveGarlicEl || liveFreeQEl || liveDiscordEl) {
    const formatGarlicUi = (g) => {
      const w = Number(g.workers_online ?? 0);
      const fq = Number(g.free_queued ?? g.queued ?? 0);
      const pq = Number(g.priority_queued ?? 0);
      const closed = !!g.free_queue_closed;
      const cooldown = !closed && !!g.free_queue_cooldown;
      const reopen = Math.max(0, Number(g.free_queue_reopen_in ?? 0));
      const reopenTxt = reopen > 0 ? (reopen < 60 ? `~${reopen}s` : `~${Math.max(1, Math.round(reopen / 60))} min`) : '';
      if (w <= 0) {
        return {
          headline: 'Offline · 0 workers',
          sub: 'Local PS5 & Backup failback ready',
          freeValue: 'Offline',
          freeSub: 'No GarlicSaves workers online',
          workersValue: '0',
          prioSub: 'Local PS5 / Backup ready',
          color: '#ff9bc2',
        };
      }
      if (closed) {
        return {
          headline: `Free Closed · ${w} workers`,
          sub: `Auto-opens with free · Priority Q: ${pq} (optional)`,
          freeValue: 'Closed',
          freeSub: 'Waiting for GarlicSaves free · Priority optional',
          workersValue: String(w),
          prioSub: `Optional Priority Q: ${pq}`,
          color: '#ff9bc2',
        };
      }
      if (cooldown) {
        return {
          headline: `Free Cooldown · ${w} workers`,
          sub: `${reopenTxt ? 'Reopens ' + reopenTxt : 'Reopens soon'} · Priority Q: ${pq} (optional)`,
          freeValue: 'Cooldown',
          freeSub: `${reopenTxt ? 'Reopens in ' + reopenTxt : 'Free queue paused'} · Priority optional`,
          workersValue: String(w),
          prioSub: `Optional Priority Q: ${pq}`,
          color: '#ffd485',
        };
      }
      return {
        headline: `Free Open · ${w} workers`,
        sub: `Free Q: ${fq} · Priority Q: ${pq} (optional)`,
        freeValue: `Open (${fq})`,
        freeSub: fq <= 25 ? 'Free queue open and fast' : 'Free queue open · busy right now',
        workersValue: String(w),
        prioSub: `Optional Priority Q: ${pq}`,
        color: fq <= 25 ? '#7af5b1' : '#ffd485',
      };
    };
    let statusBusy = false;
    let lastStatusAt = 0;
    const refreshSiteStatus = () => {
      if (statusBusy || document.hidden) return;
      const now = Date.now();
      if (now - lastStatusAt < 5000) return;
      lastStatusAt = now;
      statusBusy = true;
      fetch('/api/status.php', { cache: 'no-store' })
        .then((r) => r.ok ? r.json() : null)
        .then((d) => {
          if (!d) return;
          if (liveDiscordEl && d.discord && typeof d.discord.online === 'number') {
            liveDiscordEl.textContent = d.discord.online + ' online right now';
          }
          if (d.garlic && d.garlic.ok) {
            const ui = formatGarlicUi(d.garlic);
            if (liveGarlicEl) {
              liveGarlicEl.textContent = ui.headline;
              liveGarlicEl.style.color = ui.color;
            }
            if (liveGarlicSubEl) liveGarlicSubEl.textContent = ui.sub;
            if (liveFreeQEl) {
              liveFreeQEl.textContent = ui.freeValue;
              liveFreeQEl.style.color = ui.color;
            }
            if (liveFreeSubEl) liveFreeSubEl.textContent = ui.freeSub;
            if (liveWorkersEl) liveWorkersEl.textContent = ui.workersValue;
            if (livePrioSubEl) livePrioSubEl.textContent = ui.prioSub;
          }
        })
        .catch(() => {})
        .finally(() => { statusBusy = false; });
    };
    refreshSiteStatus();
    setInterval(refreshSiteStatus, 15000);
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) refreshSiteStatus();
    });
  }
})();
