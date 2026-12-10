// Vice Custom - Native Windows Desktop Application (Animated GTA VI Splash + Embedded WebView2)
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
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("Vice Custom")]
[assembly: AssemblyDescription("Vice Custom - GTA VI Story Save Editor (PS5 & Xbox)")]
[assembly: AssemblyProduct("Vice Custom")]
[assembly: AssemblyCompany("Vice Custom (NexusRisen)")]
[assembly: AssemblyCopyright("Copyright (C) 2026 NexusRisen - Based on Save Garage by NotHGM (GPL-3.0)")]
[assembly: AssemblyVersion("1.1.12.0")]
[assembly: AssemblyFileVersion("1.1.12.0")]

namespace ViceCustomLauncher
{
    internal static class NativeWin
    {
        [DllImport("kernel32.dll")]
        internal static extern bool AttachConsole(int dwProcessId);
        internal const int ATTACH_PARENT_PROCESS = -1;

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        internal static extern bool SetDllDirectory(string lpPathName);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr CreateJobObject(IntPtr lpJobAttributes, string lpName);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool SetInformationJobObject(IntPtr hJob, int infoType, IntPtr lpJobObjectInfo, uint cbJobObjectInfoLength);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);

        [DllImport("kernel32.dll", SetLastError = true)]
        internal static extern bool CloseHandle(IntPtr hObject);

        [StructLayout(LayoutKind.Sequential)]
        private struct JOBOBJECT_BASIC_LIMIT_INFORMATION
        {
            public long PerProcessUserTimeLimit;
            public long PerJobUserTimeLimit;
            public uint LimitFlags;
            public UIntPtr MinimumWorkingSetSize;
            public UIntPtr MaximumWorkingSetSize;
            public uint ActiveProcessLimit;
            public UIntPtr Affinity;
            public uint PriorityClass;
            public uint SchedulingClass;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct IO_COUNTERS
        {
            public ulong ReadOperationCount;
            public ulong WriteOperationCount;
            public ulong OtherOperationCount;
            public ulong ReadTransferCount;
            public ulong WriteTransferCount;
            public ulong OtherTransferCount;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        {
            public JOBOBJECT_BASIC_LIMIT_INFORMATION BasicLimitInformation;
            public IO_COUNTERS IoInfo;
            public UIntPtr ProcessMemoryLimit;
            public UIntPtr JobMemoryLimit;
            public UIntPtr PeakProcessMemoryUsed;
            public UIntPtr PeakJobMemoryUsed;
        }

        private const int JobObjectExtendedLimitInformation = 9;
        private const uint JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000;

        // Assign the Python engine to a Kill-On-Close Job Object so closing or force-killing
        // ViceCustom.exe cleans up the engine tree cleanly without redirecting stdin (which causes
        // a Windows synchronous-pipe deadlock on child subprocesses like poc.dt_discovery).
        internal static IntPtr CreateKillOnCloseJob(Process proc)
        {
            try
            {
                IntPtr job = CreateJobObject(IntPtr.Zero, null);
                if (job == IntPtr.Zero) return IntPtr.Zero;
                var info = new JOBOBJECT_EXTENDED_LIMIT_INFORMATION();
                info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                int size = Marshal.SizeOf(typeof(JOBOBJECT_EXTENDED_LIMIT_INFORMATION));
                IntPtr ptr = Marshal.AllocHGlobal(size);
                try
                {
                    Marshal.StructureToPtr(info, ptr, false);
                    if (!SetInformationJobObject(job, JobObjectExtendedLimitInformation, ptr, (uint)size))
                    {
                        CloseHandle(job);
                        return IntPtr.Zero;
                    }
                }
                finally
                {
                    Marshal.FreeHGlobal(ptr);
                }
                if (!AssignProcessToJobObject(job, proc.Handle))
                {
                    CloseHandle(job);
                    return IntPtr.Zero;
                }
                return job;
            }
            catch
            {
                return IntPtr.Zero;
            }
        }

        [DllImport("user32.dll")]
        internal static extern bool SetProcessDPIAware();

        [DllImport("user32.dll")]
        internal static extern bool ReleaseCapture();

        [DllImport("user32.dll")]
        internal static extern IntPtr SendMessage(IntPtr hWnd, int msg, int wParam, int lParam);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        internal static extern IntPtr FindWindow(string lpClassName, string lpWindowName);

        [DllImport("user32.dll")]
        internal static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

        [DllImport("user32.dll")]
        internal static extern bool SetForegroundWindow(IntPtr hWnd);

        [DllImport("dwmapi.dll")]
        internal static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

        internal const int WM_NCLBUTTONDOWN = 0xA1;
        internal const int HTCAPTION = 0x2;
        internal const int SW_RESTORE = 9;
        internal const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20;
        internal const int DWMWA_USE_IMMERSIVE_DARK_MODE_OLD = 19;
        internal const int DWMWA_CAPTION_COLOR = 35;
        internal const int DWMWA_TEXT_COLOR = 36;

        internal static void ApplyDarkTitleBar(IntPtr handle)
        {
            try
            {
                int dark = 1;
                if (DwmSetWindowAttribute(handle, DWMWA_USE_IMMERSIVE_DARK_MODE, ref dark, sizeof(int)) != 0)
                    DwmSetWindowAttribute(handle, DWMWA_USE_IMMERSIVE_DARK_MODE_OLD, ref dark, sizeof(int));
                // Leonida midnight obsidian caption color (#060912 in COLORREF 0x00BBGGRR)
                int caption = 0x00120906;
                DwmSetWindowAttribute(handle, DWMWA_CAPTION_COLOR, ref caption, sizeof(int));
                int textCol = 0x00F6F2EE;
                DwmSetWindowAttribute(handle, DWMWA_TEXT_COLOR, ref textCol, sizeof(int));
            }
            catch { }
        }
    }

    internal sealed class SplashForm : Form
    {
        private const int W = 620;
        private const int H = 350;
        private const int CORNER = 24;

        private readonly string _version;
        private readonly string _targetUrl;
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
        private bool _fadingOut;
        private float _fadeOutStartSec;
        private bool _cancelled;

        internal int ResultCode { get; private set; }
        internal string ErrorDetail { get; private set; }
        internal bool Cancelled { get { return _cancelled; } }

        internal SplashForm(string version, string targetUrl, bool hasPendingUpdate,
                            bool alreadyRunning, Process engineProc, StringBuilder errBuf)
        {
            _version = version;
            _targetUrl = targetUrl;
            _hasPendingUpdate = hasPendingUpdate;
            _alreadyRunning = alreadyRunning;
            _engineProc = engineProc;
            _errBuf = errBuf;
            _emblem = LoadEmbeddedEmblem();

            var rng = new Random(60602026);
            _particles = new float[26, 4];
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
            Text = "Vice Custom - Starting";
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
                Region = new Region(rpath);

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
                _statusText = "STUDIO ALREADY ACTIVE · OPENING WINDOW";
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
                    _serverReady = true;
                    return;
                }

                if (ProbeHealth(healthUrl, 600))
                {
                    _serverReady = true;
                    return;
                }

                Thread.Sleep(140);
            }

            if (!_cancelled) _serverReady = true;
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
                    return (int)resp.StatusCode >= 200 && (int)resp.StatusCode < 500;
            }
            catch { return false; }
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

            if (!_fadingOut)
            {
                double targetOp = Math.Min(1.0, t / 0.22);
                if (Math.Abs(Opacity - targetOp) > 0.01) Opacity = targetOp;
            }

            float minShowSec = _alreadyRunning ? 0.55f : 1.30f;

            if (_serverReady)
            {
                _targetProgress = 1.0f;
                if (t >= minShowSec * 0.65f)
                    _statusText = "STUDIO READY · LAUNCHING DESKTOP APP";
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
                _fadingOut = true;
                _fadeOutStartSec = t;
            }

            if (_fadingOut)
            {
                float dt = t - _fadeOutStartSec;
                double op = Math.Max(0.0, 1.0 - dt / 0.24);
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

            using (var bg = new LinearGradientBrush(
                new PointF(0, 0), new PointF(w, h),
                Color.FromArgb(6, 9, 18), Color.FromArgb(14, 12, 30)))
            {
                bg.InterpolationColors = new ColorBlend(3)
                {
                    Colors = new[] { Color.FromArgb(6, 9, 18), Color.FromArgb(12, 16, 32), Color.FromArgb(19, 11, 30) },
                    Positions = new[] { 0f, 0.55f, 1f }
                };
                g.FillRectangle(bg, 0, 0, w, h);
            }

            float drift = (float)Math.Sin(t * 1.4f) * 18f;
            float pulse = 0.85f + 0.15f * (float)Math.Sin(t * 2.3f);

            DrawRadialGlow(g, 118 + drift, 96, 260, Color.FromArgb((int)(62 * pulse), 255, 42, 133));
            DrawRadialGlow(g, w - 95 - drift, h - 78, 250, Color.FromArgb((int)(56 * pulse), 38, 230, 216));
            DrawRadialGlow(g, w * 0.52f, 44, 190, Color.FromArgb((int)(30 * pulse), 255, 168, 67));

            // Animated scrolling Leonida neon highway perspective grid
            float horizonY = h - 108f;
            float gridDepth = h - horizonY;
            using (var gridPen = new Pen(Color.FromArgb(24, 38, 230, 216), 1f))
            {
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
                float cx = w * 0.5f;
                for (int i = -6; i <= 6; i++)
                    g.DrawLine(gridPen, cx + i * 38f, horizonY, cx + i * 110f, h);
            }

            using (var hline = new LinearGradientBrush(new PointF(0, horizonY), new PointF(w, horizonY),
                Color.FromArgb(0, 255, 42, 133), Color.FromArgb(0, 38, 230, 216)))
            {
                hline.InterpolationColors = new ColorBlend(5)
                {
                    Colors = new[]
                    {
                        Color.FromArgb(0, 255, 42, 133), Color.FromArgb(75, 255, 42, 133),
                        Color.FromArgb(90, 255, 180, 67), Color.FromArgb(75, 38, 230, 216),
                        Color.FromArgb(0, 38, 230, 216)
                    },
                    Positions = new[] { 0f, 0.22f, 0.5f, 0.78f, 1f }
                };
                using (var hp = new Pen(hline, 1.5f))
                    g.DrawLine(hp, 0, horizonY, w, horizonY);
            }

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

            using (var sheenPath = new GraphicsPath())
            {
                sheenPath.AddPolygon(new[] { new PointF(0, 0), new PointF(w * 0.54f, 0), new PointF(w * 0.28f, h * 0.52f), new PointF(0, h * 0.34f) });
                using (var sb = new LinearGradientBrush(new PointF(0, 0), new PointF(w * 0.4f, h * 0.4f),
                    Color.FromArgb(14, 255, 255, 255), Color.FromArgb(0, 255, 255, 255)))
                    g.FillPath(sb, sheenPath);
            }

            using (var topBar = new LinearGradientBrush(new PointF(0, 0), new PointF(w, 0),
                Color.FromArgb(255, 42, 133), Color.FromArgb(38, 230, 216)))
            {
                topBar.InterpolationColors = new ColorBlend(4)
                {
                    Colors = new[] { Color.FromArgb(255, 42, 133), Color.FromArgb(255, 94, 91), Color.FromArgb(255, 180, 67), Color.FromArgb(38, 230, 216) },
                    Positions = new[] { 0f, 0.36f, 0.66f, 1f }
                };
                g.FillRectangle(topBar, 0, 0, w, 3.5f);
            }

            float ex = 44f, ey = 54f, esz = 112f;
            float ecx = ex + esz * 0.5f, ecy = ey + esz * 0.5f;
            DrawRadialGlow(g, ecx, ecy, 88f, Color.FromArgb((int)(85 * pulse), 255, 42, 133));
            DrawRadialGlow(g, ecx + 10, ecy + 8, 78f, Color.FromArgb((int)(65 * pulse), 38, 230, 216));

            float arcAngle = (t * 115f) % 360f;
            float counterAngle = 360f - ((t * 72f) % 360f);
            using (var ringPen = new Pen(Color.FromArgb(185, 38, 230, 216), 2.3f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                g.DrawArc(ringPen, ex - 7, ey - 7, esz + 14, esz + 14, arcAngle, 110f);
            using (var ringPen2 = new Pen(Color.FromArgb(190, 255, 42, 133), 2.3f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                g.DrawArc(ringPen2, ex - 7, ey - 7, esz + 14, esz + 14, arcAngle + 180f, 110f);
            using (var outerArc = new Pen(Color.FromArgb(85, 255, 180, 67), 1.3f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
            {
                g.DrawArc(outerArc, ex - 13, ey - 13, esz + 26, esz + 26, counterAngle, 75f);
                g.DrawArc(outerArc, ex - 13, ey - 13, esz + 26, esz + 26, counterAngle + 180f, 75f);
            }

            if (emblem != null) g.DrawImage(emblem, ex, ey, esz, esz);

            float tx = 182f;
            int dotAlpha = (int)(160 + 95 * Math.Sin(t * 5.0f));
            using (var dotB = new SolidBrush(Color.FromArgb(dotAlpha, 38, 230, 216)))
                g.FillEllipse(dotB, tx + 2, 62, 7, 7);

            using (var eyebrowFont = new Font("Segoe UI Semibold", 8.5f, FontStyle.Bold))
            using (var ebBrush = new SolidBrush(Color.FromArgb(225, 38, 230, 216)))
                g.DrawString("LEONIDA SAVE STUDIO", eyebrowFont, ebBrush, tx + 15, 58);

            using (var titleFont = new Font("Segoe UI", 31f, FontStyle.Bold | FontStyle.Italic))
            {
                string part1 = "VICE";
                string part2 = "CUSTOM";
                SizeF s1 = g.MeasureString(part1, titleFont, PointF.Empty, StringFormat.GenericTypographic);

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
                        Colors = new[] { Color.FromArgb(255, 68, 152), Color.FromArgb(255, 176, 82), Color.FromArgb(38, 230, 216) },
                        Positions = new[] { 0f, 0.48f, 1f }
                    };
                    g.DrawString(part2, titleFont, neonTxt, x2, 79, StringFormat.GenericTypographic);
                }
            }

            using (var subFont = new Font("Segoe UI", 10.5f, FontStyle.Regular))
            using (var subBrush = new SolidBrush(Color.FromArgb(205, 192, 206, 230)))
                g.DrawString("GTA VI Story Save Editor  ·  PS5 & Xbox", subFont, subBrush, tx + 1, 132);

            DrawBadge(g, tx + 1, 160, "v" + version, Color.FromArgb(46, 255, 42, 133),
                      Color.FromArgb(145, 255, 92, 160), Color.FromArgb(255, 224, 238));
            DrawBadge(g, tx + 76, 160, "DESKTOP APP", Color.FromArgb(32, 38, 230, 216),
                      Color.FromArgb(120, 38, 230, 216), Color.FromArgb(186, 248, 244));
            DrawBadge(g, tx + 186, 160, "LOCAL ENGINE", Color.FromArgb(28, 255, 180, 67),
                      Color.FromArgb(115, 255, 180, 67), Color.FromArgb(255, 232, 188));

            using (var closeFont = new Font("Segoe UI", 11f, FontStyle.Regular))
            using (var closeBrush = new SolidBrush(Color.FromArgb(115, 186, 200, 226)))
                g.DrawString("×", closeFont, closeBrush, w - 28, 10);

            var dockRect = new RectangleF(28, h - 114, w - 56, 72);
            using (var dockPath = CreateRoundedRect(dockRect, 14))
            using (var dockFill = new SolidBrush(Color.FromArgb(185, 9, 13, 25)))
            using (var dockBorder = new Pen(Color.FromArgb(52, 255, 255, 255), 1f))
            {
                g.FillPath(dockFill, dockPath);
                g.DrawPath(dockBorder, dockPath);
            }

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

            var trackRect = new RectangleF(dockRect.X + 16, dockRect.Y + 42, dockRect.Width - 32, 10);
            using (var trackPath = CreateRoundedRect(trackRect, 5))
            using (var trackFill = new SolidBrush(Color.FromArgb(220, 18, 24, 42)))
                g.FillPath(trackFill, trackPath);

            float fillW = Math.Max(14f, trackRect.Width * Math.Max(0.02f, Math.Min(1.0f, progress)));
            var fillRect = new RectangleF(trackRect.X, trackRect.Y, fillW, trackRect.Height);

            using (var bloomPath = CreateRoundedRect(new RectangleF(fillRect.X - 2, fillRect.Y - 3, fillRect.Width + 4, fillRect.Height + 6), 7))
            using (var bloomBrush = new LinearGradientBrush(
                new PointF(trackRect.X, 0), new PointF(trackRect.Right, 0),
                Color.FromArgb(52, 255, 42, 133), Color.FromArgb(52, 38, 230, 216)))
                g.FillPath(bloomBrush, bloomPath);

            using (var fillPath = CreateRoundedRect(fillRect, 5))
            using (var barGrad = new LinearGradientBrush(
                new PointF(trackRect.X, trackRect.Y), new PointF(trackRect.Right, trackRect.Y),
                Color.FromArgb(255, 42, 133), Color.FromArgb(38, 230, 216)))
            {
                barGrad.InterpolationColors = new ColorBlend(4)
                {
                    Colors = new[] { Color.FromArgb(255, 42, 133), Color.FromArgb(255, 94, 91), Color.FromArgb(255, 180, 67), Color.FromArgb(38, 230, 216) },
                    Positions = new[] { 0f, 0.35f, 0.68f, 1f }
                };
                g.FillPath(barGrad, fillPath);

                var oldClip = g.Clip;
                g.SetClip(fillPath, CombineMode.Intersect);
                float shimmerX = trackRect.X - 70f + ((t * 230f) % (trackRect.Width + 140f));
                using (var shimmer = new LinearGradientBrush(
                    new PointF(shimmerX, 0), new PointF(shimmerX + 70f, 0),
                    Color.FromArgb(0, 255, 255, 255), Color.FromArgb(0, 255, 255, 255)))
                {
                    shimmer.InterpolationColors = new ColorBlend(3)
                    {
                        Colors = new[] { Color.FromArgb(0, 255, 255, 255), Color.FromArgb(130, 255, 255, 255), Color.FromArgb(0, 255, 255, 255) },
                        Positions = new[] { 0f, 0.5f, 1f }
                    };
                    g.FillRectangle(shimmer, shimmerX, fillRect.Y, 70f, fillRect.Height);
                }
                g.Clip = oldClip;
            }

            if (progress > 0.03f && progress < 0.999f)
            {
                float tipX = fillRect.Right;
                float tipY = fillRect.Y + fillRect.Height * 0.5f;
                DrawRadialGlow(g, tipX, tipY, 18f, Color.FromArgb((int)(145 * pulse), 255, 245, 235));
                using (var coreB = new SolidBrush(Color.FromArgb(235, 255, 255, 255)))
                    g.FillEllipse(coreB, tipX - 3.5f, tipY - 3.5f, 7f, 7f);
            }

            using (var fFont = new Font("Segoe UI", 8f, FontStyle.Regular))
            using (var fBrush = new SolidBrush(Color.FromArgb(145, 146, 162, 192)))
            {
                g.DrawString("Based on Save Garage by NotHGM", fFont, fBrush, 30, h - 29);
                string repo = "discord.gg/vicecustom";
                SizeF rs = g.MeasureString(repo, fFont);
                g.DrawString(repo, fFont, fBrush, w - rs.Width - 28, h - 29);
            }

            using (var rimPath = CreateRoundedRect(new RectangleF(1f, 1f, w - 2.5f, h - 2.5f), CORNER - 1))
            using (var rimGrad = new LinearGradientBrush(new PointF(0, 0), new PointF(w, h),
                Color.FromArgb(155, 255, 42, 133), Color.FromArgb(155, 38, 230, 216)))
            using (var rimPen = new Pen(rimGrad, 1.6f))
                g.DrawPath(rimPen, rimPath);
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
                using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("vc-icon.png"))
                    if (s != null) return Image.FromStream(s);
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

    // Separate class so Microsoft.Web.WebView2 types are only JIT-loaded AFTER AssemblyResolve + SetDllDirectory run.
    internal sealed class StudioWindow : Form
    {
        private readonly string _url;
        private readonly string _originPrefix;
        private readonly WebView2 _web;
        private bool _isFullScreen;
        private FormWindowState _prevState;

        internal StudioWindow(string url, string version)
        {
            _url = url;
            _originPrefix = url.TrimEnd('/') + "/";

            Text = "Vice Custom";
            BackColor = Color.FromArgb(6, 9, 18);
            StartPosition = FormStartPosition.CenterScreen;
            MinimumSize = new Size(920, 620);

            var area = Screen.PrimaryScreen.WorkingArea;
            int winW = Math.Min(1460, Math.Max(1040, area.Width - 60));
            int winH = Math.Min(940, Math.Max(680, area.Height - 50));
            ClientSize = new Size(winW, winH);
            KeyPreview = true;

            try
            {
                using (var ico = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location))
                {
                    if (ico != null) Icon = (Icon)ico.Clone();
                }
            }
            catch { }

            _web = new WebView2
            {
                Dock = DockStyle.Fill,
                DefaultBackgroundColor = Color.FromArgb(6, 9, 18)
            };
            Controls.Add(_web);

            HandleCreated += (s, e) => NativeWin.ApplyDarkTitleBar(Handle);
            Load += OnWindowLoad;
            KeyDown += OnKeyDown;
        }

        private void OnKeyDown(object sender, KeyEventArgs e)
        {
            if (e.KeyCode == Keys.F11)
            {
                _isFullScreen = !_isFullScreen;
                if (_isFullScreen)
                {
                    _prevState = WindowState;
                    FormBorderStyle = FormBorderStyle.None;
                    WindowState = FormWindowState.Maximized;
                }
                else
                {
                    FormBorderStyle = FormBorderStyle.Sizable;
                    WindowState = _prevState;
                    NativeWin.ApplyDarkTitleBar(Handle);
                }
                e.Handled = true;
            }
        }

        private int _rendererRecoveries = 0;
        private DateTime _lastRecovery = DateTime.MinValue;

        private async void OnWindowLoad(object sender, EventArgs e)
        {
            try
            {
                string userData = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "ViceCustom", "webview2");
                Directory.CreateDirectory(userData);

                // Keep JS timers and the renderer awake while minimized or behind other apps (Discord, GTA VI, browser)
                // so the local save-editing session never sleeps or disconnects mid-edit.
                var envOpts = new CoreWebView2EnvironmentOptions(
                    "--disable-background-timer-throttling --disable-renderer-backgrounding --disable-backgrounding-occluded-windows");
                var env = await CoreWebView2Environment.CreateAsync(null, userData, envOpts);
                await _web.EnsureCoreWebView2Async(env);

                var core = _web.CoreWebView2;
                core.Settings.IsStatusBarEnabled = false;
                core.Settings.AreDefaultContextMenusEnabled = true;
                core.Settings.AreBrowserAcceleratorKeysEnabled = true;
                core.Settings.IsZoomControlEnabled = true;

                // Keep Vice Custom inside this native desktop window; open external links (PayPal, Stripe, Discord, GitHub, GarlicSaves) in system browser.
                core.NewWindowRequested += (s, args) =>
                {
                    string uri = args.Uri ?? "";
                    if (!string.IsNullOrEmpty(uri) && !IsLocalAppUrl(uri))
                    {
                        args.Handled = true;
                        OpenExternal(uri);
                    }
                    else if (!string.IsNullOrEmpty(uri))
                    {
                        args.Handled = true;
                        core.Navigate(uri);
                    }
                };

                core.NavigationStarting += (s, args) =>
                {
                    string uri = args.Uri ?? "";
                    if (!string.IsNullOrEmpty(uri) &&
                        (uri.StartsWith("http://", StringComparison.OrdinalIgnoreCase) ||
                         uri.StartsWith("https://", StringComparison.OrdinalIgnoreCase)) &&
                        !IsLocalAppUrl(uri))
                    {
                        args.Cancel = true;
                        OpenExternal(uri);
                    }
                };

                // Recover cleanly if a heavy 3D preview or renderer spike causes a WebView2 process hiccup instead of freezing or exiting.
                core.ProcessFailed += (s, args) =>
                {
                    if (args.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited ||
                        args.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited)
                    {
                        var now = DateTime.UtcNow;
                        if ((now - _lastRecovery).TotalSeconds > 60) _rendererRecoveries = 0;
                        if (_rendererRecoveries < 3)
                        {
                            _rendererRecoveries++;
                            _lastRecovery = now;
                            try { BeginInvoke((Action)(() => { try { if (_web.CoreWebView2 != null) _web.CoreWebView2.Navigate(_url); } catch { } })); }
                            catch { }
                        }
                    }
                };

                core.Navigate(_url);
            }
            catch
            {
                // Fallback if WebView2 Runtime is unavailable on an older PC
                FallbackShell.LaunchAppWindow(_url);
                Close();
            }
        }

        private bool IsLocalAppUrl(string uri)
        {
            return uri.StartsWith(_originPrefix, StringComparison.OrdinalIgnoreCase)
                || string.Equals(uri.TrimEnd('/'), _url.TrimEnd('/'), StringComparison.OrdinalIgnoreCase);
        }

        private static void OpenExternal(string uri)
        {
            try
            {
                Process.Start(new ProcessStartInfo { FileName = uri, UseShellExecute = true });
            }
            catch { }
        }
    }

    internal static class FallbackShell
    {
        internal static void LaunchAppWindow(string url)
        {
            string[] candidates =
            {
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), @"Microsoft\Edge\Application\msedge.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), @"Microsoft\Edge\Application\msedge.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), @"Google\Chrome\Application\chrome.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), @"Google\Chrome\Application\chrome.exe"),
            };
            string profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ViceCustom", "app-shell");
            foreach (string exe in candidates)
            {
                if (File.Exists(exe))
                {
                    try
                    {
                        Process.Start(new ProcessStartInfo
                        {
                            FileName = exe,
                            Arguments = "--app=\"" + url + "\" --user-data-dir=\"" + profile + "\" --window-size=1440,920",
                            UseShellExecute = false
                        });
                        return;
                    }
                    catch { }
                }
            }
            try { Process.Start(new ProcessStartInfo { FileName = url, UseShellExecute = true }); } catch { }
        }
    }

    internal static class Program
    {
        private static string _webviewDir;

        private static string QuoteArg(string arg)
        {
            if (string.IsNullOrEmpty(arg)) return "\"\"";
            if (arg.IndexOfAny(new[] { ' ', '\t', '\n', '\v', '"' }) < 0) return arg;
            var sb = new StringBuilder();
            sb.Append('"');
            int backslashes = 0;
            foreach (char c in arg)
            {
                if (c == '\\') backslashes++;
                else if (c == '"') { sb.Append('\\', backslashes * 2 + 1); sb.Append('"'); backslashes = 0; }
                else { if (backslashes > 0) { sb.Append('\\', backslashes); backslashes = 0; } sb.Append(c); }
            }
            if (backslashes > 0) sb.Append('\\', backslashes * 2);
            sb.Append('"');
            return sb.ToString();
        }

        private static string AppVersionString()
        {
            var v = Assembly.GetExecutingAssembly().GetName().Version;
            return v == null ? "1.1.0" : (v.Major + "." + v.Minor + "." + v.Build);
        }

        private static void WireWebViewLoader(string appDir)
        {
            _webviewDir = Path.Combine(appDir, "webview2");
            if (Directory.Exists(_webviewDir))
            {
                try { NativeWin.SetDllDirectory(_webviewDir); } catch { }
                AppDomain.CurrentDomain.AssemblyResolve += (s, args) =>
                {
                    string name = new AssemblyName(args.Name).Name + ".dll";
                    string path = Path.Combine(_webviewDir, name);
                    return File.Exists(path) ? Assembly.LoadFrom(path) : null;
                };
            }
        }

        private static bool RunNativeDesktopWindow(string url, string version)
        {
            try
            {
                using (var win = new StudioWindow(url, version))
                {
                    Application.Run(win);
                }
                return true;
            }
            catch
            {
                return false;
            }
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

                if (!File.Exists(mainPy) && File.Exists(Path.Combine(backupEngine, "main.py")))
                {
                    try { if (!Directory.Exists(engineDir)) Directory.Move(backupEngine, engineDir); }
                    catch { }
                }

                string pythonExe = Path.Combine(appDir, "python", "python.exe");
                if (!File.Exists(pythonExe) || !File.Exists(mainPy))
                {
                    MessageBox.Show(
                        "Vice Custom could not find its app folder.\n\n" +
                        "Please extract the entire ViceCustom folder (or run ViceCustom Setup) " +
                        "so ViceCustom.exe stays next to the app\\ folder.",
                        "Vice Custom", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    return 1;
                }

                bool isHelp = false;
                bool userNoBrowser = false;
                bool noSplash = false;
                bool forceBrowser = false;
                string port = Environment.GetEnvironmentVariable("SAVEGARAGE_PORT") ?? "7283";
                string host = Environment.GetEnvironmentVariable("SAVEGARAGE_HOST") ?? "127.0.0.1";
                var passArgs = new List<string>();

                for (int i = 0; i < args.Length; i++)
                {
                    string a = args[i];
                    if (a == "--help" || a == "-h") { isHelp = true; passArgs.Add(a); continue; }
                    if (a == "--no-splash") { noSplash = true; continue; }
                    if (a == "--browser") { forceBrowser = true; continue; }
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

                // If native Vice Custom desktop window is already open, focus it instead of opening a second copy
                bool useNativeWindow = !userNoBrowser && !forceBrowser;
                if (useNativeWindow && !hasPendingUpdate)
                {
                    IntPtr existing = NativeWin.FindWindow(null, "Vice Custom");
                    if (existing != IntPtr.Zero)
                    {
                        NativeWin.ShowWindow(existing, NativeWin.SW_RESTORE);
                        NativeWin.SetForegroundWindow(existing);
                        return 0;
                    }
                }

                WireWebViewLoader(appDir);

                bool showSplash = !noSplash && !userNoBrowser;
                bool alreadyRunning = !hasPendingUpdate && SplashForm.ProbeHealth(targetUrl + "api/state", 300);

                var errBuf = new StringBuilder();
                Process proc = null;
                IntPtr jobHandle = IntPtr.Zero;

                if (!alreadyRunning)
                {
                    var pyArgs = new List<string> { QuoteArg(mainPy), "--no-browser" };
                    foreach (string a in passArgs)
                    {
                        if (a == "--open" || a == "--no-browser") continue;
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
                    if (useNativeWindow)
                    {
                        // Owned desktop window: Job Object cleans up the engine tree on exit & skips locked exe on update
                        psi.EnvironmentVariables["SAVEGARAGE_SHELL"] = "windows/" + version;
                    }
                    else if (!userNoBrowser)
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
                    if (useNativeWindow)
                        jobHandle = NativeWin.CreateKillOnCloseJob(proc);
                }

                try
                {
                    if (showSplash)
                    {
                        using (var splash = new SplashForm(version, targetUrl, hasPendingUpdate,
                                                           alreadyRunning, proc, errBuf))
                        {
                            Application.Run(splash);
                            if (splash.Cancelled) return 0;
                            if (splash.ResultCode != 0)
                            {
                                MessageBox.Show(
                                    "Vice Custom exited unexpectedly (code " + splash.ResultCode + ").\n\n" +
                                    (string.IsNullOrEmpty(splash.ErrorDetail)
                                        ? "Check your data folder logs for details."
                                        : splash.ErrorDetail),
                                    "Vice Custom", MessageBoxButtons.OK, MessageBoxIcon.Error);
                                return splash.ResultCode;
                            }
                        }
                    }

                    if (userNoBrowser)
                    {
                        if (proc != null && proc.WaitForExit(2500) && proc.ExitCode != 0)
                        {
                            string detail = errBuf.ToString().Trim();
                            MessageBox.Show(
                                "Vice Custom exited unexpectedly (code " + proc.ExitCode + ").\n\n" +
                                (string.IsNullOrEmpty(detail) ? "Check your data folder logs for details." : detail),
                                "Vice Custom", MessageBoxButtons.OK, MessageBoxIcon.Error);
                            return proc.ExitCode;
                        }
                        return 0;
                    }

                    if (forceBrowser)
                    {
                        Process.Start(new ProcessStartInfo { FileName = targetUrl, UseShellExecute = true });
                        return 0;
                    }

                    // Open Vice Custom inside its own native dark-obsidian WebView2 Desktop Application window!
                    bool ranNative = File.Exists(Path.Combine(appDir, "webview2", "Microsoft.Web.WebView2.WinForms.dll"))
                                  && RunNativeDesktopWindow(targetUrl, version);
                    if (!ranNative)
                    {
                        FallbackShell.LaunchAppWindow(targetUrl);
                    }
                    return 0;
                }
                finally
                {
                    // Closing the native desktop window terminates the engine tree cleanly via the Job Object
                    if (useNativeWindow)
                    {
                        if (jobHandle != IntPtr.Zero)
                        {
                            try { NativeWin.CloseHandle(jobHandle); } catch { }
                            jobHandle = IntPtr.Zero;
                        }
                        if (proc != null)
                        {
                            try
                            {
                                if (!proc.HasExited) proc.Kill();
                            }
                            catch { }
                            try { proc.Dispose(); } catch { }
                        }
                    }
                }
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
