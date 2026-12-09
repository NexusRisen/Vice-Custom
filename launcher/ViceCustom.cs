// Vice Custom - Native Windows Launcher with Animated GTA VI Leonida Splash Screen
// Copyright (C) 2026 NexusRisen - Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)
// Free software under the GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Vice Custom")]
[assembly: AssemblyDescription("Vice Custom - GTA VI Story Save Editor (PS5 & Xbox)")]
[assembly: AssemblyProduct("Vice Custom")]
[assembly: AssemblyCompany("Vice Custom (NexusRisen)")]
[assembly: AssemblyCopyright("Copyright (C) 2026 NexusRisen - Based on Save Garage by NotHGM (GPL-3.0)")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

namespace ViceCustomLauncher
{
    internal static class NativeWin
    {
        [DllImport("kernel32.dll")]
        internal static extern bool AttachConsole(int dwProcessId);
        internal const int ATTACH_PARENT_PROCESS = -1;

        [DllImport("user32.dll")]
        internal static extern bool SetProcessDPIAware();

        [DllImport("user32.dll")]
        internal static extern bool ReleaseCapture();

        [DllImport("user32.dll")]
        internal static extern IntPtr SendMessage(IntPtr hWnd, int msg, int wParam, int lParam);

        internal const int WM_NCLBUTTONDOWN = 0xA1;
        internal const int HTCAPTION = 0x2;
    }

    internal sealed class SplashForm : Form
    {
        private const int W = 620;
        private const int H = 350;
        private const int CORNER = 24;

        private readonly string _version;
        private readonly string _targetUrl;
        private readonly bool _openBrowser;
        private readonly bool _hasPendingUpdate;
        private readonly Process _engineProc;
        private readonly StringBuilder _errBuf;
        private readonly Image _emblem;

        private readonly System.Windows.Forms.Timer _animTimer;
        private readonly Stopwatch _clock = Stopwatch.StartNew();
        private readonly float[,] _particles;

        private volatile bool _serverReady;
        private volatile bool _alreadyRunning;
        private volatile bool _engineFailed;
        private volatile int _engineExitCode;
        private volatile string _failReason = "";

        private float _progress = 0.04f;
        private float _targetProgress = 0.22f;
        private string _statusText = "INITIALIZING LEONIDA ENGINE";
        private bool _browserOpened;
        private bool _fadingOut;
        private float _fadeOutStartSec;
        private bool _cancelled;

        internal int ResultCode { get; private set; }
        internal string ErrorDetail { get; private set; }

        internal SplashForm(string version, string targetUrl, bool openBrowser, bool hasPendingUpdate,
                            bool alreadyRunning, Process engineProc, StringBuilder errBuf)
        {
            _version = version;
            _targetUrl = targetUrl;
            _openBrowser = openBrowser;
            _hasPendingUpdate = hasPendingUpdate;
            _alreadyRunning = alreadyRunning;
            _engineProc = engineProc;
            _errBuf = errBuf;
            _emblem = LoadEmbeddedEmblem();

            // Deterministic floating neon dust particles
            var rng = new Random(60602026);
            _particles = new float[26, 4]; // x, y, speed, size
            for (int i = 0; i < 26; i++)
            {
                _particles[i, 0] = (float)(rng.NextDouble() * W);
                _particles[i, 1] = (float)(rng.NextDouble() * H);
                _particles[i, 2] = (float)(12.0 + rng.NextDouble() * 26.0);
                _particles[i, 3] = (float)(1.3 + rng.NextDouble() * 2.4);
            }

            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(W, H);
            BackColor = Color.FromArgb(6, 8, 16);
            ShowInTaskbar = true;
            Text = "Vice Custom";
            TopMost = true;
            DoubleBuffered = true;
            Opacity = 0.0;

            try
            {
                using (var ico = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location))
                {
                    if (ico != null) Icon = (Icon)ico.Clone();
                }
            }
            catch { }

            using (var rpath = CreateRoundedRect(new RectangleF(0, 0, W, H), CORNER))
            {
                Region = new Region(rpath);
            }

            MouseDown += OnSplashMouseDown;
            KeyDown += (s, e) =>
            {
                if (e.KeyCode == Keys.Escape)
                {
                    _cancelled = true;
                    Close();
                }
            };

            if (_alreadyRunning)
            {
                _serverReady = true;
                _statusText = "STUDIO ALREADY ACTIVE · OPENING BROWSER";
                _targetProgress = 1.0f;
            }
            else if (_hasPendingUpdate)
            {
                _statusText = "APPLYING SIGNED UPDATE · PLEASE WAIT";
            }

            _animTimer = new System.Windows.Forms.Timer { Interval = 16 };
            _animTimer.Tick += OnTick;

            Shown += (s, e) =>
            {
                _animTimer.Start();
                if (!_alreadyRunning)
                {
                    var poller = new Thread(PollEngineLoop) { IsBackground = true };
                    poller.Start();
                }
            };
        }

        private void OnSplashMouseDown(object sender, MouseEventArgs e)
        {
            if (e.Button != MouseButtons.Left) return;
            // Subtle close hotspot in top-right corner
            if (e.X >= W - 40 && e.Y <= 40)
            {
                _cancelled = true;
                Close();
                return;
            }
            NativeWin.ReleaseCapture();
            NativeWin.SendMessage(Handle, NativeWin.WM_NCLBUTTONDOWN, NativeWin.HTCAPTION, 0);
        }

        private void PollEngineLoop()
        {
            string healthUrl = _targetUrl.TrimEnd('/') + "/api/state";
            var sw = Stopwatch.StartNew();
            int timeoutMs = _hasPendingUpdate ? 45000 : 25000;

            while (!_cancelled && sw.ElapsedMilliseconds < timeoutMs)
            {
                if (_engineProc != null && _engineProc.HasExited)
                {
                    int code = _engineProc.ExitCode;
                    // Check if another instance became reachable (e.g. second launch)
                    if (ProbeHealth(healthUrl, 600))
                    {
                        _serverReady = true;
                        return;
                    }
                    if (code != 0)
                    {
                        _engineExitCode = code;
                        _engineFailed = true;
                        _failReason = _errBuf != null ? _errBuf.ToString().Trim() : "";
                        return;
                    }
                    // Exited 0 cleanly (e.g. already_running delegated)
                    _serverReady = true;
                    return;
                }

                if (ProbeHealth(healthUrl, 600))
                {
                    _serverReady = true;
                    return;
                }

                Thread.Sleep(160);
            }

            if (!_cancelled)
            {
                // If process is still alive after timeout, still open browser so user sees any status
                _serverReady = true;
            }
        }

        internal static bool ProbeHealth(string url, int timeoutMs)
        {
            try
            {
                var req = (HttpWebRequest)WebRequest.Create(url);
                req.Method = "GET";
                req.Timeout = timeoutMs;
                req.ReadWriteTimeout = timeoutMs;
                req.Proxy = null;
                using (var resp = (HttpWebResponse)req.GetResponse())
                {
                    return (int)resp.StatusCode >= 200 && (int)resp.StatusCode < 500;
                }
            }
            catch
            {
                return false;
            }
        }

        private void OnTick(object sender, EventArgs e)
        {
            float t = (float)_clock.Elapsed.TotalSeconds;

            if (_engineFailed)
            {
                _animTimer.Stop();
                ResultCode = _engineExitCode != 0 ? _engineExitCode : 1;
                ErrorDetail = _failReason;
                Close();
                return;
            }

            // Smooth entrance fade-in
            if (!_fadingOut)
            {
                double targetOp = Math.Min(1.0, t / 0.24);
                if (Math.Abs(Opacity - targetOp) > 0.01) Opacity = targetOp;
            }

            float minShowSec = _alreadyRunning ? 0.65f : 1.35f;

            if (_serverReady)
            {
                _targetProgress = 1.0f;
                if (t >= minShowSec * 0.65f)
                {
                    _statusText = _openBrowser
                        ? "STUDIO READY · OPENING IN BROWSER"
                        : "STUDIO READY · ENGINE ONLINE";
                }
            }
            else
            {
                if (_hasPendingUpdate)
                {
                    _statusText = "INSTALLING SIGNED UPDATE · LEONIDA CORE";
                    _targetProgress = Math.Min(0.84f, 0.14f + t * 0.14f);
                }
                else if (t < 0.45f)
                {
                    _statusText = "INITIALIZING LEONIDA ENGINE";
                    _targetProgress = 0.34f;
                }
                else if (t < 0.95f)
                {
                    _statusText = "STARTING LOCAL STUDIO SERVICE";
                    _targetProgress = 0.66f;
                }
                else
                {
                    _statusText = "CONNECTING TO LOCAL API";
                    _targetProgress = Math.Min(0.88f, 0.66f + (t - 0.95f) * 0.08f);
                }
            }

            float ease = _serverReady ? 0.16f : 0.06f;
            _progress += (_targetProgress - _progress) * ease;
            if (_serverReady && _progress > 0.992f) _progress = 1.0f;

            if (_serverReady && t >= minShowSec && _progress >= 0.995f && !_fadingOut)
            {
                if (_openBrowser && !_browserOpened)
                {
                    _browserOpened = true;
                    try
                    {
                        Process.Start(new ProcessStartInfo
                        {
                            FileName = _targetUrl,
                            UseShellExecute = true
                        });
                    }
                    catch { }
                }
                _fadingOut = true;
                _fadeOutStartSec = t;
            }

            if (_fadingOut)
            {
                float dt = t - _fadeOutStartSec;
                double op = Math.Max(0.0, 1.0 - dt / 0.28);
                Opacity = op;
                if (op <= 0.01)
                {
                    _animTimer.Stop();
                    ResultCode = 0;
                    Close();
                    return;
                }
            }

            Invalidate();
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            float t = (float)_clock.Elapsed.TotalSeconds;
            RenderSplash(e.Graphics, W, H, t, _progress, _statusText, _version, _emblem, _particles);
        }

        internal static void RenderPreviewPng(string outPath, string version)
        {
            using (var bmp = new Bitmap(W, H, PixelFormat.Format32bppArgb))
            using (var g = Graphics.FromImage(bmp))
            using (var emblem = LoadEmbeddedEmblem())
            {
                g.Clear(Color.Transparent);
                using (var clip = CreateRoundedRect(new RectangleF(0, 0, W, H), CORNER))
                {
                    g.SetClip(clip);
                    var rng = new Random(60602026);
                    var pts = new float[26, 4];
                    for (int i = 0; i < 26; i++)
                    {
                        pts[i, 0] = (float)(rng.NextDouble() * W);
                        pts[i, 1] = (float)(rng.NextDouble() * H);
                        pts[i, 2] = (float)(12.0 + rng.NextDouble() * 26.0);
                        pts[i, 3] = (float)(1.3 + rng.NextDouble() * 2.4);
                    }
                    RenderSplash(g, W, H, 1.45f, 0.74f, "STARTING LOCAL STUDIO SERVICE", version, emblem, pts);
                }
                bmp.Save(outPath, ImageFormat.Png);
            }
        }

        private static void RenderSplash(Graphics g, int w, int h, float t, float progress,
                                         string statusText, string version, Image emblem, float[,] particles)
        {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;

            // 1. Deep Leonida Midnight Obsidian canvas
            using (var bg = new LinearGradientBrush(
                new PointF(0, 0), new PointF(w, h),
                Color.FromArgb(6, 9, 18), Color.FromArgb(14, 12, 30)))
            {
                var blend = new ColorBlend(3)
                {
                    Colors = new[]
                    {
                        Color.FromArgb(6, 9, 18),
                        Color.FromArgb(12, 16, 32),
                        Color.FromArgb(19, 11, 30)
                    },
                    Positions = new[] { 0f, 0.55f, 1f }
                };
                bg.InterpolationColors = blend;
                g.FillRectangle(bg, 0, 0, w, h);
            }

            // 2. Breathing Leonida dual-tone neon atmospheric glows
            float drift = (float)Math.Sin(t * 1.4f) * 18f;
            float pulse = 0.85f + 0.15f * (float)Math.Sin(t * 2.3f);

            DrawRadialGlow(g, 118 + drift, 96, 260, Color.FromArgb((int)(62 * pulse), 255, 42, 133));
            DrawRadialGlow(g, w - 95 - drift, h - 78, 250, Color.FromArgb((int)(56 * pulse), 38, 230, 216));
            DrawRadialGlow(g, w * 0.52f, 44, 190, Color.FromArgb((int)(30 * pulse), 255, 168, 67));

            // 3. Animated scrolling Leonida neon highway perspective grid
            float horizonY = h - 108f;
            float gridDepth = h - horizonY;
            using (var gridPen = new Pen(Color.FromArgb(24, 38, 230, 216), 1f))
            {
                // Continuously scrolling horizontal perspective strips (quadratic depth projection)
                int stripCount = 6;
                float scroll = (t * 0.65f) % 1.0f;
                for (int s = 0; s < stripCount; s++)
                {
                    float u = (s + scroll) / stripCount;
                    float dy = u * u * gridDepth;
                    int alpha = (int)(10 + u * 34);
                    using (var rp = new Pen(Color.FromArgb(alpha, 255, 42, 133), 1f + u * 0.5f))
                        g.DrawLine(rp, 0, horizonY + dy, w, horizonY + dy);
                }
                // Perspective radiating lanes
                float cx = w * 0.5f;
                for (int i = -6; i <= 6; i++)
                {
                    float topX = cx + i * 38f;
                    float botX = cx + i * 110f;
                    g.DrawLine(gridPen, topX, horizonY, botX, h);
                }
            }

            // Soft horizon bloom line
            using (var hline = new LinearGradientBrush(new PointF(0, horizonY), new PointF(w, horizonY),
                Color.FromArgb(0, 255, 42, 133), Color.FromArgb(0, 38, 230, 216)))
            {
                hline.InterpolationColors = new ColorBlend(5)
                {
                    Colors = new[]
                    {
                        Color.FromArgb(0, 255, 42, 133),
                        Color.FromArgb(75, 255, 42, 133),
                        Color.FromArgb(90, 255, 180, 67),
                        Color.FromArgb(75, 38, 230, 216),
                        Color.FromArgb(0, 38, 230, 216)
                    },
                    Positions = new[] { 0f, 0.22f, 0.5f, 0.78f, 1f }
                };
                using (var hp = new Pen(hline, 1.5f))
                    g.DrawLine(hp, 0, horizonY, w, horizonY);
            }

            // 4. Floating neon dust particles
            for (int i = 0; i < particles.GetLength(0); i++)
            {
                float px = particles[i, 0];
                float py = (particles[i, 1] - t * particles[i, 2]) % h;
                if (py < 0) py += h;
                float sz = particles[i, 3];
                int pa = (int)(28 + 38 * Math.Abs(Math.Sin(t * 1.8f + i)));
                Color pc = (i % 3 == 0) ? Color.FromArgb(pa, 255, 42, 133)
                         : (i % 3 == 1) ? Color.FromArgb(pa, 38, 230, 216)
                                        : Color.FromArgb(pa, 255, 196, 102);
                using (var pb = new SolidBrush(pc))
                    g.FillEllipse(pb, px, py, sz, sz);
            }

            // 5. Subtle diagonal glass specular reflection
            using (var sheenPath = new GraphicsPath())
            {
                sheenPath.AddPolygon(new[]
                {
                    new PointF(0, 0),
                    new PointF(w * 0.54f, 0),
                    new PointF(w * 0.28f, h * 0.52f),
                    new PointF(0, h * 0.34f)
                });
                using (var sb = new LinearGradientBrush(new PointF(0, 0), new PointF(w * 0.4f, h * 0.4f),
                    Color.FromArgb(14, 255, 255, 255), Color.FromArgb(0, 255, 255, 255)))
                {
                    g.FillPath(sb, sheenPath);
                }
            }

            // 6. Top neon horizon accent bar
            using (var topBar = new LinearGradientBrush(new PointF(0, 0), new PointF(w, 0),
                Color.FromArgb(255, 42, 133), Color.FromArgb(38, 230, 216)))
            {
                topBar.InterpolationColors = new ColorBlend(4)
                {
                    Colors = new[]
                    {
                        Color.FromArgb(255, 42, 133),
                        Color.FromArgb(255, 94, 91),
                        Color.FromArgb(255, 180, 67),
                        Color.FromArgb(38, 230, 216)
                    },
                    Positions = new[] { 0f, 0.36f, 0.66f, 1f }
                };
                g.FillRectangle(topBar, 0, 0, w, 3.5f);
            }

            // 7. Emblem + pulsing neon ring (Left hero slot)
            float ex = 44f, ey = 54f, esz = 112f;
            float ecx = ex + esz * 0.5f, ecy = ey + esz * 0.5f;
            DrawRadialGlow(g, ecx, ecy, 88f, Color.FromArgb((int)(85 * pulse), 255, 42, 133));
            DrawRadialGlow(g, ecx + 10, ecy + 8, 78f, Color.FromArgb((int)(65 * pulse), 38, 230, 216));

            // Rotating dual-orbit neon arcs around icon tile
            float arcAngle = (t * 115f) % 360f;
            float counterAngle = 360f - ((t * 72f) % 360f);
            using (var ringPen = new Pen(Color.FromArgb(185, 38, 230, 216), 2.3f))
            {
                ringPen.StartCap = LineCap.Round;
                ringPen.EndCap = LineCap.Round;
                g.DrawArc(ringPen, ex - 7, ey - 7, esz + 14, esz + 14, arcAngle, 110f);
            }
            using (var ringPen2 = new Pen(Color.FromArgb(190, 255, 42, 133), 2.3f))
            {
                ringPen2.StartCap = LineCap.Round;
                ringPen2.EndCap = LineCap.Round;
                g.DrawArc(ringPen2, ex - 7, ey - 7, esz + 14, esz + 14, arcAngle + 180f, 110f);
            }
            using (var outerArc = new Pen(Color.FromArgb(85, 255, 180, 67), 1.3f))
            {
                outerArc.StartCap = LineCap.Round;
                outerArc.EndCap = LineCap.Round;
                g.DrawArc(outerArc, ex - 13, ey - 13, esz + 26, esz + 26, counterAngle, 75f);
                g.DrawArc(outerArc, ex - 13, ey - 13, esz + 26, esz + 26, counterAngle + 180f, 75f);
            }

            if (emblem != null)
            {
                g.DrawImage(emblem, ex, ey, esz, esz);
            }
            else
            {
                using (var tile = CreateRoundedRect(new RectangleF(ex, ey, esz, esz), 22))
                using (var tb = new LinearGradientBrush(new PointF(ex, ey), new PointF(ex + esz, ey + esz),
                    Color.FromArgb(255, 42, 133), Color.FromArgb(38, 230, 216)))
                {
                    g.FillPath(tb, tile);
                }
            }

            // 8. Brand typography (Right of emblem)
            float tx = 182f;
            // Live eyebrow with pulsing dot
            int dotAlpha = (int)(160 + 95 * Math.Sin(t * 5.0f));
            using (var dotB = new SolidBrush(Color.FromArgb(dotAlpha, 38, 230, 216)))
                g.FillEllipse(dotB, tx + 2, 62, 7, 7);

            using (var eyebrowFont = new Font("Segoe UI Semibold", 8.5f, FontStyle.Bold))
            using (var ebBrush = new SolidBrush(Color.FromArgb(225, 38, 230, 216)))
                g.DrawString("LEONIDA SAVE STUDIO", eyebrowFont, ebBrush, tx + 15, 58);

            // Main Hero Title: VICE (chrome white) + CUSTOM (sunset-to-cyan gradient)
            using (var titleFont = new Font("Segoe UI", 31f, FontStyle.Bold | FontStyle.Italic))
            {
                string part1 = "VICE";
                string part2 = "CUSTOM";
                SizeF s1 = g.MeasureString(part1, titleFont, PointF.Empty, StringFormat.GenericTypographic);

                // Subtle neon shadow
                using (var sh1 = new SolidBrush(Color.FromArgb(95, 255, 42, 133)))
                    g.DrawString(part1, titleFont, sh1, tx + 2, 81, StringFormat.GenericTypographic);
                using (var chrome = new LinearGradientBrush(new PointF(tx, 78), new PointF(tx, 126),
                    Color.FromArgb(255, 255, 255), Color.FromArgb(198, 210, 232)))
                    g.DrawString(part1, titleFont, chrome, tx, 79, StringFormat.GenericTypographic);

                float x2 = tx + s1.Width + 13f;
                using (var sh2 = new SolidBrush(Color.FromArgb(90, 38, 230, 216)))
                    g.DrawString(part2, titleFont, sh2, x2 + 2, 81, StringFormat.GenericTypographic);
                using (var neonTxt = new LinearGradientBrush(new PointF(x2, 78), new PointF(x2 + 220, 126),
                    Color.FromArgb(255, 62, 148), Color.FromArgb(38, 230, 216)))
                {
                    neonTxt.InterpolationColors = new ColorBlend(3)
                    {
                        Colors = new[]
                        {
                            Color.FromArgb(255, 68, 152),
                            Color.FromArgb(255, 176, 82),
                            Color.FromArgb(38, 230, 216)
                        },
                        Positions = new[] { 0f, 0.48f, 1f }
                    };
                    g.DrawString(part2, titleFont, neonTxt, x2, 79, StringFormat.GenericTypographic);
                }
            }

            using (var subFont = new Font("Segoe UI", 10.5f, FontStyle.Regular))
            using (var subBrush = new SolidBrush(Color.FromArgb(205, 192, 206, 230)))
                g.DrawString("GTA VI Story Save Editor  ·  PS5 & Xbox", subFont, subBrush, tx + 1, 132);

            // Sleek glass badges (Version + Engine mode)
            DrawBadge(g, tx + 1, 160, "v" + version, Color.FromArgb(46, 255, 42, 133),
                      Color.FromArgb(145, 255, 92, 160), Color.FromArgb(255, 224, 238));
            DrawBadge(g, tx + 76, 160, "WINDOWS x64", Color.FromArgb(32, 38, 230, 216),
                      Color.FromArgb(120, 38, 230, 216), Color.FromArgb(186, 248, 244));
            DrawBadge(g, tx + 186, 160, "LOCAL ENGINE", Color.FromArgb(28, 255, 180, 67),
                      Color.FromArgb(115, 255, 180, 67), Color.FromArgb(255, 232, 188));

            // Subtle close glyph top-right
            using (var closeFont = new Font("Segoe UI", 11f, FontStyle.Regular))
            using (var closeBrush = new SolidBrush(Color.FromArgb(115, 186, 200, 226)))
                g.DrawString("×", closeFont, closeBrush, w - 28, 10);

            // 9. Smoked-Glass Telemetry & Progress Dock
            var dockRect = new RectangleF(28, h - 114, w - 56, 72);
            using (var dockPath = CreateRoundedRect(dockRect, 14))
            using (var dockFill = new SolidBrush(Color.FromArgb(185, 9, 13, 25)))
            using (var dockBorder = new Pen(Color.FromArgb(52, 255, 255, 255), 1f))
            {
                g.FillPath(dockFill, dockPath);
                g.DrawPath(dockBorder, dockPath);
            }

            // Status label + animated dots + percent
            int pct = Math.Max(0, Math.Min(100, (int)Math.Round(progress * 100f)));
            int dots = ((int)(t * 3.0f)) % 4;
            string liveStatus = pct >= 100 ? statusText : statusText + new string('.', dots);

            using (var stFont = new Font("Segoe UI Semibold", 8.5f, FontStyle.Bold))
            using (var stBrush = new SolidBrush(Color.FromArgb(230, 226, 236, 250)))
                g.DrawString(liveStatus, stFont, stBrush, dockRect.X + 16, dockRect.Y + 14);

            using (var pctFont = new Font("Consolas", 9.5f, FontStyle.Bold))
            using (var pctBrush = new SolidBrush(Color.FromArgb(245, 38, 230, 216)))
            {
                string pctStr = pct + "%";
                SizeF ps = g.MeasureString(pctStr, pctFont);
                g.DrawString(pctStr, pctFont, pctBrush, dockRect.Right - ps.Width - 14, dockRect.Y + 13);
            }

            // Track + glowing neon gradient bar + moving specular highlight
            var trackRect = new RectangleF(dockRect.X + 16, dockRect.Y + 42, dockRect.Width - 32, 10);
            using (var trackPath = CreateRoundedRect(trackRect, 5))
            using (var trackFill = new SolidBrush(Color.FromArgb(220, 18, 24, 42)))
                g.FillPath(trackFill, trackPath);

            float fillW = Math.Max(14f, trackRect.Width * Math.Max(0.02f, Math.Min(1.0f, progress)));
            var fillRect = new RectangleF(trackRect.X, trackRect.Y, fillW, trackRect.Height);

            // Soft bloom underneath the bar
            using (var bloomPath = CreateRoundedRect(new RectangleF(fillRect.X - 2, fillRect.Y - 3, fillRect.Width + 4, fillRect.Height + 6), 7))
            using (var bloomBrush = new LinearGradientBrush(
                new PointF(trackRect.X, 0), new PointF(trackRect.Right, 0),
                Color.FromArgb(52, 255, 42, 133), Color.FromArgb(52, 38, 230, 216)))
            {
                g.FillPath(bloomBrush, bloomPath);
            }

            using (var fillPath = CreateRoundedRect(fillRect, 5))
            using (var barGrad = new LinearGradientBrush(
                new PointF(trackRect.X, trackRect.Y), new PointF(trackRect.Right, trackRect.Y),
                Color.FromArgb(255, 42, 133), Color.FromArgb(38, 230, 216)))
            {
                barGrad.InterpolationColors = new ColorBlend(4)
                {
                    Colors = new[]
                    {
                        Color.FromArgb(255, 42, 133),
                        Color.FromArgb(255, 94, 91),
                        Color.FromArgb(255, 180, 67),
                        Color.FromArgb(38, 230, 216)
                    },
                    Positions = new[] { 0f, 0.35f, 0.68f, 1f }
                };
                g.FillPath(barGrad, fillPath);

                // Sliding specular shimmer inside the active fill
                var oldClip = g.Clip;
                g.SetClip(fillPath, CombineMode.Intersect);
                float shimmerX = trackRect.X - 70f + ((t * 230f) % (trackRect.Width + 140f));
                using (var shimmer = new LinearGradientBrush(
                    new PointF(shimmerX, 0), new PointF(shimmerX + 70f, 0),
                    Color.FromArgb(0, 255, 255, 255), Color.FromArgb(0, 255, 255, 255)))
                {
                    shimmer.InterpolationColors = new ColorBlend(3)
                    {
                        Colors = new[]
                        {
                            Color.FromArgb(0, 255, 255, 255),
                            Color.FromArgb(130, 255, 255, 255),
                            Color.FromArgb(0, 255, 255, 255)
                        },
                        Positions = new[] { 0f, 0.5f, 1f }
                    };
                    g.FillRectangle(shimmer, shimmerX, fillRect.Y, 70f, fillRect.Height);
                }
                g.Clip = oldClip;
            }

            // Glowing animated energy flare riding the leading edge of the progress bar
            if (progress > 0.03f && progress < 0.999f)
            {
                float tipX = fillRect.Right;
                float tipY = fillRect.Y + fillRect.Height * 0.5f;
                DrawRadialGlow(g, tipX, tipY, 18f, Color.FromArgb((int)(145 * pulse), 255, 245, 235));
                using (var coreB = new SolidBrush(Color.FromArgb(235, 255, 255, 255)))
                    g.FillEllipse(coreB, tipX - 3.5f, tipY - 3.5f, 7f, 7f);
            }

            // 10. Subtle Attribution & Repo Footer
            using (var fFont = new Font("Segoe UI", 8f, FontStyle.Regular))
            using (var fBrush = new SolidBrush(Color.FromArgb(145, 146, 162, 192)))
            {
                g.DrawString("Based on Save Garage by NotHGM", fFont, fBrush, 30, h - 29);
                string repo = "github.com/NexusRisen/Vice-Custom";
                SizeF rs = g.MeasureString(repo, fFont);
                g.DrawString(repo, fFont, fBrush, w - rs.Width - 28, h - 29);
            }

            // 11. Crisp Outer Neon Bezel Rim
            using (var rimPath = CreateRoundedRect(new RectangleF(1f, 1f, w - 2.5f, h - 2.5f), CORNER - 1))
            using (var rimGrad = new LinearGradientBrush(new PointF(0, 0), new PointF(w, h),
                Color.FromArgb(155, 255, 42, 133), Color.FromArgb(155, 38, 230, 216)))
            using (var rimPen = new Pen(rimGrad, 1.6f))
            {
                g.DrawPath(rimPen, rimPath);
            }
        }

        private static void DrawRadialGlow(Graphics g, float cx, float cy, float radius, Color centerColor)
        {
            using (var gp = new GraphicsPath())
            {
                gp.AddEllipse(cx - radius, cy - radius, radius * 2f, radius * 2f);
                using (var pgb = new PathGradientBrush(gp))
                {
                    pgb.CenterColor = centerColor;
                    pgb.SurroundColors = new[] { Color.FromArgb(0, centerColor.R, centerColor.G, centerColor.B) };
                    g.FillPath(pgb, gp);
                }
            }
        }

        private static void DrawBadge(Graphics g, float x, float y, string text, Color fill, Color border, Color fg)
        {
            using (var font = new Font("Segoe UI Semibold", 7.8f, FontStyle.Bold))
            {
                SizeF sz = g.MeasureString(text, font);
                var rect = new RectangleF(x, y, sz.Width + 16, 22);
                using (var path = CreateRoundedRect(rect, 11))
                using (var fb = new SolidBrush(fill))
                using (var bp = new Pen(border, 1f))
                using (var tb = new SolidBrush(fg))
                {
                    g.FillPath(fb, path);
                    g.DrawPath(bp, path);
                    g.DrawString(text, font, tb, x + 8, y + 3.5f);
                }
            }
        }

        private static GraphicsPath CreateRoundedRect(RectangleF r, float radius)
        {
            float d = radius * 2f;
            var p = new GraphicsPath();
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }

        private static Image LoadEmbeddedEmblem()
        {
            try
            {
                var asm = Assembly.GetExecutingAssembly();
                using (var s = asm.GetManifestResourceStream("vc-icon.png"))
                {
                    if (s != null) return Image.FromStream(s);
                }
            }
            catch { }
            return null;
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                if (_animTimer != null) _animTimer.Dispose();
                if (_emblem != null) _emblem.Dispose();
            }
            base.Dispose(disposing);
        }
    }

    internal static class Program
    {
        private static string QuoteArg(string arg)
        {
            if (string.IsNullOrEmpty(arg)) return "\"\"";
            if (arg.IndexOfAny(new[] { ' ', '\t', '\n', '\v', '"' }) < 0) return arg;
            var sb = new StringBuilder();
            sb.Append('"');
            int backslashes = 0;
            foreach (char c in arg)
            {
                if (c == '\\')
                {
                    backslashes++;
                }
                else if (c == '"')
                {
                    sb.Append('\\', backslashes * 2 + 1);
                    sb.Append('"');
                    backslashes = 0;
                }
                else
                {
                    if (backslashes > 0)
                    {
                        sb.Append('\\', backslashes);
                        backslashes = 0;
                    }
                    sb.Append(c);
                }
            }
            if (backslashes > 0) sb.Append('\\', backslashes * 2);
            sb.Append('"');
            return sb.ToString();
        }

        private static string AppVersionString()
        {
            var v = Assembly.GetExecutingAssembly().GetName().Version;
            if (v == null) return "1.0.0";
            return v.Major + "." + v.Minor + "." + v.Build;
        }

        [STAThread]
        private static int Main(string[] args)
        {
            try
            {
                try { NativeWin.SetProcessDPIAware(); } catch { }
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);

                string version = AppVersionString();

                // Headless preview render helper for QA screenshot inspection
                if (args.Length >= 2 && args[0] == "--render-splash")
                {
                    SplashForm.RenderPreviewPng(args[1], version);
                    return 0;
                }

                string exePath = Assembly.GetExecutingAssembly().Location;
                string exeDir = Path.GetDirectoryName(exePath) ?? AppDomain.CurrentDomain.BaseDirectory;
                string appDir = Path.Combine(exeDir, "app");
                string engineDir = Path.Combine(appDir, "engine");
                string mainPy = Path.Combine(engineDir, "main.py");
                string backupEngine = Path.Combine(exeDir, ".update", "backup", "app", "engine");
                bool hasPendingUpdate = Directory.Exists(Path.Combine(exeDir, ".update", "staged"))
                                     || File.Exists(Path.Combine(exeDir, ".update", "pending.json"));

                // Recover from an interrupted update before starting Python
                if (!File.Exists(mainPy) && File.Exists(Path.Combine(backupEngine, "main.py")))
                {
                    try
                    {
                        if (!Directory.Exists(engineDir))
                            Directory.Move(backupEngine, engineDir);
                    }
                    catch { /* bootstrap.py handles full journal recovery */ }
                }

                string pythonExe = Path.Combine(appDir, "python", "python.exe");
                if (!File.Exists(pythonExe) || !File.Exists(mainPy))
                {
                    MessageBox.Show(
                        "Vice Custom could not find its app folder.\n\n" +
                        "Please extract the entire ViceCustom folder (or run the Vice Custom Installer) " +
                        "so ViceCustom.exe stays next to the app\\ folder.",
                        "Vice Custom",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error
                    );
                    return 1;
                }

                bool isHelp = false;
                bool userNoBrowser = false;
                bool noSplash = false;
                string port = Environment.GetEnvironmentVariable("SAVEGARAGE_PORT") ?? "7283";
                string host = Environment.GetEnvironmentVariable("SAVEGARAGE_HOST") ?? "127.0.0.1";
                var passArgs = new List<string>();

                for (int i = 0; i < args.Length; i++)
                {
                    string a = args[i];
                    if (a == "--help" || a == "-h") { isHelp = true; passArgs.Add(a); continue; }
                    if (a == "--no-splash") { noSplash = true; continue; }
                    if (a == "--no-browser") { userNoBrowser = true; passArgs.Add(a); continue; }
                    if (a == "--port" && i + 1 < args.Length) { port = args[i + 1]; passArgs.Add(a); passArgs.Add(args[++i]); continue; }
                    if (a == "--host" && i + 1 < args.Length) { host = args[i + 1]; passArgs.Add(a); passArgs.Add(args[++i]); continue; }
                    passArgs.Add(a);
                }

                string urlHost = (string.IsNullOrWhiteSpace(host) || host == "0.0.0.0") ? "127.0.0.1" : host;
                string targetUrl = "http://" + urlHost + ":" + port + "/";

                if (isHelp)
                {
                    var helpArgs = new List<string> { QuoteArg(mainPy) };
                    foreach (string a in passArgs) helpArgs.Add(QuoteArg(a));
                    var hpsi = new ProcessStartInfo
                    {
                        FileName = pythonExe,
                        Arguments = string.Join(" ", helpArgs),
                        WorkingDirectory = appDir,
                        UseShellExecute = false,
                        CreateNoWindow = true,
                        RedirectStandardError = true,
                        RedirectStandardOutput = true
                    };
                    using (var p = Process.Start(hpsi))
                    {
                        if (p == null) return 1;
                        string stdout = p.StandardOutput.ReadToEnd();
                        string stderr = p.StandardError.ReadToEnd();
                        p.WaitForExit(15000);
                        if (NativeWin.AttachConsole(NativeWin.ATTACH_PARENT_PROCESS))
                        {
                            if (!string.IsNullOrEmpty(stdout)) Console.Write(stdout);
                            if (!string.IsNullOrEmpty(stderr)) Console.Error.Write(stderr);
                        }
                        else if (!string.IsNullOrEmpty(stdout))
                        {
                            MessageBox.Show(stdout.Trim(), "Vice Custom", MessageBoxButtons.OK, MessageBoxIcon.Information);
                        }
                        return p.ExitCode;
                    }
                }

                bool showSplash = !noSplash && !userNoBrowser;

                // Check if Vice Custom is already serving on this port
                bool alreadyRunning = !hasPendingUpdate && SplashForm.ProbeHealth(targetUrl + "api/state", 300);

                var errBuf = new StringBuilder();
                Process proc = null;

                if (!alreadyRunning)
                {
                    var pyArgs = new List<string> { QuoteArg(mainPy) };
                    // When splash is shown, launcher opens browser cleanly after splash finishes;
                    // otherwise pass --open unless user asked for --no-browser.
                    if (showSplash)
                    {
                        pyArgs.Add("--no-browser");
                    }
                    else if (!userNoBrowser)
                    {
                        pyArgs.Add("--open");
                    }
                    foreach (string a in passArgs)
                    {
                        if (showSplash && a == "--open") continue;
                        pyArgs.Add(QuoteArg(a));
                    }

                    var psi = new ProcessStartInfo
                    {
                        FileName = pythonExe,
                        Arguments = string.Join(" ", pyArgs),
                        WorkingDirectory = appDir,
                        UseShellExecute = false,
                        CreateNoWindow = true,
                        RedirectStandardError = true
                    };
                    psi.EnvironmentVariables["SAVEGARAGE_DESKTOP"] = "1";
                    psi.EnvironmentVariables["VICECUSTOM_DESKTOP"] = "1";
                    if (!userNoBrowser)
                    {
                        psi.EnvironmentVariables.Remove("SAVEGARAGE_NO_BROWSER");
                    }

                    proc = new Process { StartInfo = psi };
                    proc.ErrorDataReceived += (s, e) =>
                    {
                        if (e.Data != null && errBuf.Length < 4000)
                            errBuf.AppendLine(e.Data);
                    };

                    if (!proc.Start())
                    {
                        MessageBox.Show("Failed to launch Vice Custom's Python engine.", "Vice Custom",
                            MessageBoxButtons.OK, MessageBoxIcon.Error);
                        return 1;
                    }
                    proc.BeginErrorReadLine();
                }

                if (showSplash)
                {
                    using (var splash = new SplashForm(version, targetUrl, true, hasPendingUpdate,
                                                       alreadyRunning, proc, errBuf))
                    {
                        Application.Run(splash);
                        if (splash.ResultCode != 0)
                        {
                            MessageBox.Show(
                                "Vice Custom exited unexpectedly (code " + splash.ResultCode + ").\n\n" +
                                (string.IsNullOrEmpty(splash.ErrorDetail)
                                    ? "Check your data folder logs for details."
                                    : splash.ErrorDetail),
                                "Vice Custom",
                                MessageBoxButtons.OK,
                                MessageBoxIcon.Error
                            );
                            return splash.ResultCode;
                        }
                    }
                    // Splash finished & browser launched: exit immediately so ViceCustom.exe is unlocked for self-updates.
                    return 0;
                }

                // Headless / --no-browser / --no-splash mode
                if (proc != null && proc.WaitForExit(2500))
                {
                    int code = proc.ExitCode;
                    if (code != 0)
                    {
                        string detail = errBuf.ToString().Trim();
                        MessageBox.Show(
                            "Vice Custom exited unexpectedly (code " + code + ").\n\n" +
                            (string.IsNullOrEmpty(detail) ? "Check your data folder logs for details." : detail),
                            "Vice Custom",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Error
                        );
                        return code;
                    }
                }
                return 0;
            }
            catch (Exception ex)
            {
                MessageBox.Show("Vice Custom failed to start:\n\n" + ex.Message, "Vice Custom",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }
        }
    }
}
