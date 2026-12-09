// Vice Custom - Custom GTA VI Leonida Windows Setup Installer & Uninstaller
// Copyright (C) 2026 NexusRisen - Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)
// Free software under the GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Vice Custom Setup")]
[assembly: AssemblyDescription("Vice Custom Installer for Windows 10 & 11")]
[assembly: AssemblyProduct("Vice Custom")]
[assembly: AssemblyCompany("Vice Custom (NexusRisen)")]
[assembly: AssemblyCopyright("Copyright (C) 2026 NexusRisen - Based on Save Garage by NotHGM (GPL-3.0)")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

namespace ViceCustomSetup
{
    internal static class NativeWin
    {
        [DllImport("user32.dll")]
        internal static extern bool SetProcessDPIAware();

        [DllImport("user32.dll")]
        internal static extern bool ReleaseCapture();

        [DllImport("user32.dll")]
        internal static extern IntPtr SendMessage(IntPtr hWnd, int msg, int wParam, int lParam);

        internal const int WM_NCLBUTTONDOWN = 0xA1;
        internal const int HTCAPTION = 0x2;
    }

    internal static class InstallEngine
    {
        internal const string UNINSTALL_REG_KEY = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\ViceCustom";
        internal const string UNINSTALLER_NAME = "Uninstall Vice Custom.exe";

        internal static string DefaultInstallDir()
        {
            string localApp = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            return Path.Combine(localApp, "Programs", "Vice Custom");
        }

        internal static string DesktopShortcutPath()
        {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Vice Custom.lnk");
        }

        internal static string StartMenuShortcutDir()
        {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Vice Custom");
        }

        internal static string AppVersionString()
        {
            var v = Assembly.GetExecutingAssembly().GetName().Version;
            return v == null ? "1.0.0" : (v.Major + "." + v.Minor + "." + v.Build);
        }

        internal static void StopInstalledEngine(string installDir)
        {
            string targetPy = Path.GetFullPath(Path.Combine(installDir, "app", "python", "python.exe"));
            foreach (var p in Process.GetProcessesByName("python"))
            {
                try
                {
                    string mod = p.MainModule != null ? Path.GetFullPath(p.MainModule.FileName) : "";
                    if (string.Equals(mod, targetPy, StringComparison.OrdinalIgnoreCase))
                    {
                        p.Kill();
                        p.WaitForExit(4000);
                    }
                }
                catch { }
                finally
                {
                    try { p.Dispose(); } catch { }
                }
            }
        }

        internal static void CreateShortcut(string lnkPath, string targetExe, string workDir, string description)
        {
            string parent = Path.GetDirectoryName(lnkPath);
            if (!string.IsNullOrEmpty(parent)) Directory.CreateDirectory(parent);
            Type shellType = Type.GetTypeFromProgID("WScript.Shell");
            if (shellType == null) return;
            object shell = Activator.CreateInstance(shellType);
            object sc = shellType.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { lnkPath });
            Type scType = sc.GetType();
            scType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, sc, new object[] { targetExe });
            scType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, sc, new object[] { workDir });
            scType.InvokeMember("Description", BindingFlags.SetProperty, null, sc, new object[] { description });
            scType.InvokeMember("IconLocation", BindingFlags.SetProperty, null, sc, new object[] { targetExe + ",0" });
            scType.InvokeMember("Save", BindingFlags.InvokeMethod, null, sc, null);
        }

        internal static void Install(string installDir, bool desktopShortcut, bool startMenuShortcut,
                                     bool allowFirewall, Action<float, string> onProgress)
        {
            string version = AppVersionString();
            string destRoot = Path.GetFullPath(installDir);
            onProgress(0.03f, "Preparing install directory...");
            Directory.CreateDirectory(destRoot);
            StopInstalledEngine(destRoot);

            var asm = Assembly.GetExecutingAssembly();
            using (var resStream = asm.GetManifestResourceStream("ViceCustom.zip"))
            {
                if (resStream == null)
                    throw new InvalidOperationException("Embedded ViceCustom.zip payload is missing.");

                using (var zip = new ZipArchive(resStream, ZipArchiveMode.Read))
                {
                    int total = Math.Max(1, zip.Entries.Count);
                    int done = 0;
                    long totalBytes = 0;
                    string rootPrefix = destRoot.EndsWith(Path.DirectorySeparatorChar.ToString())
                        ? destRoot : destRoot + Path.DirectorySeparatorChar;

                    foreach (var entry in zip.Entries)
                    {
                        done++;
                        string raw = entry.FullName.Replace('\\', '/');
                        if (raw.StartsWith("ViceCustom/", StringComparison.OrdinalIgnoreCase))
                            raw = raw.Substring("ViceCustom/".Length);
                        if (string.IsNullOrEmpty(raw)) continue;

                        string rel = raw.Replace('/', Path.DirectorySeparatorChar);
                        string outPath = Path.GetFullPath(Path.Combine(destRoot, rel));
                        if (!outPath.StartsWith(rootPrefix, StringComparison.OrdinalIgnoreCase))
                            throw new InvalidOperationException("Blocked unsafe archive entry: " + entry.FullName);

                        if (raw.EndsWith("/"))
                        {
                            Directory.CreateDirectory(outPath);
                        }
                        else
                        {
                            string dir = Path.GetDirectoryName(outPath);
                            if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
                            using (var inS = entry.Open())
                            using (var outS = new FileStream(outPath, FileMode.Create, FileAccess.Write, FileShare.None))
                            {
                                inS.CopyTo(outS);
                            }
                            totalBytes += entry.Length;
                        }

                        if (done == 1 || done == total || done % 8 == 0)
                        {
                            float frac = 0.05f + 0.80f * ((float)done / total);
                            string label = raw.Length > 48 ? "..." + raw.Substring(raw.Length - 45) : raw;
                            onProgress(frac, "Extracting " + label);
                        }
                    }

                    // Copy self as uninstaller inside install folder
                    onProgress(0.88f, "Installing Windows uninstaller...");
                    string uninstPath = Path.Combine(destRoot, UNINSTALLER_NAME);
                    string selfPath = Path.GetFullPath(asm.Location);
                    if (!string.Equals(selfPath, Path.GetFullPath(uninstPath), StringComparison.OrdinalIgnoreCase))
                    {
                        File.Copy(selfPath, uninstPath, true);
                    }

                    string exePath = Path.Combine(destRoot, "ViceCustom.exe");

                    if (desktopShortcut)
                    {
                        onProgress(0.92f, "Creating Desktop shortcut...");
                        CreateShortcut(DesktopShortcutPath(), exePath, destRoot, "Vice Custom - GTA VI Story Save Editor");
                    }

                    if (startMenuShortcut)
                    {
                        onProgress(0.95f, "Adding Start Menu entries...");
                        string smDir = StartMenuShortcutDir();
                        Directory.CreateDirectory(smDir);
                        CreateShortcut(Path.Combine(smDir, "Vice Custom.lnk"), exePath, destRoot, "Vice Custom - GTA VI Story Save Editor");
                        CreateShortcut(Path.Combine(smDir, "Uninstall Vice Custom.lnk"), uninstPath, destRoot, "Uninstall Vice Custom");
                        // Ensure Start Menu uninstall shortcut passes --uninstall
                        SetShortcutArgs(Path.Combine(smDir, "Uninstall Vice Custom.lnk"), "--uninstall");
                    }

                    if (allowFirewall)
                    {
                        onProgress(0.96f, "Configuring Windows Firewall for PS5 transfer...");
                        AllowFirewallRules(destRoot);
                    }

                    onProgress(0.98f, "Registering Vice Custom with Windows...");
                    using (var key = Registry.CurrentUser.CreateSubKey(UNINSTALL_REG_KEY))
                    {
                        if (key != null)
                        {
                            key.SetValue("DisplayName", "Vice Custom", RegistryValueKind.String);
                            key.SetValue("DisplayVersion", version, RegistryValueKind.String);
                            key.SetValue("Publisher", "NexusRisen (Vice Custom)", RegistryValueKind.String);
                            key.SetValue("InstallLocation", destRoot, RegistryValueKind.String);
                            key.SetValue("DisplayIcon", exePath + ",0", RegistryValueKind.String);
                            key.SetValue("UninstallString", "\"" + uninstPath + "\" --uninstall", RegistryValueKind.String);
                            key.SetValue("QuietUninstallString", "\"" + uninstPath + "\" --uninstall --silent", RegistryValueKind.String);
                            key.SetValue("URLInfoAbout", "https://github.com/NexusRisen/Vice-Custom", RegistryValueKind.String);
                            key.SetValue("NoModify", 1, RegistryValueKind.DWord);
                            key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                            key.SetValue("EstimatedSize", (int)Math.Max(1024, totalBytes / 1024), RegistryValueKind.DWord);
                        }
                    }

                    onProgress(1.0f, "Installation complete!");
                }
            }
        }

        private static void AllowFirewallRules(string destRoot)
        {
            try
            {
                string pyExe = Path.Combine(destRoot, "app", "python", "python.exe");
                if (!File.Exists(pyExe) || pyExe.IndexOf('"') >= 0) return;
                string tmpScript = Path.Combine(Path.GetTempPath(), "vicecustom_fw_" + Process.GetCurrentProcess().Id + ".txt");
                string commonPriv = "dir=in action=allow program=\"" + pyExe + "\" profile=private remoteip=localsubnet enable=yes";
                string commonPub = "dir=in action=allow program=\"" + pyExe + "\" profile=public remoteip=localsubnet enable=yes";
                string script =
                    "advfirewall firewall delete rule name=\"Vice Custom PS5 TCP 1004-1005\"\r\n" +
                    "advfirewall firewall delete rule name=\"Vice Custom PS5 UDP 1006\"\r\n" +
                    "advfirewall firewall delete rule name=\"Vice Custom PS5 TCP 1004-1005 Public\"\r\n" +
                    "advfirewall firewall delete rule name=\"Vice Custom PS5 UDP 1006 Public\"\r\n" +
                    "advfirewall firewall add rule name=\"Vice Custom PS5 TCP 1004-1005\" " + commonPriv + " protocol=TCP localport=1004-1005\r\n" +
                    "advfirewall firewall add rule name=\"Vice Custom PS5 UDP 1006\" " + commonPriv + " protocol=UDP localport=1006\r\n" +
                    "advfirewall firewall add rule name=\"Vice Custom PS5 TCP 1004-1005 Public\" " + commonPub + " protocol=TCP localport=1004-1005\r\n" +
                    "advfirewall firewall add rule name=\"Vice Custom PS5 UDP 1006 Public\" " + commonPub + " protocol=UDP localport=1006\r\n";
                File.WriteAllText(tmpScript, script, new System.Text.UTF8Encoding(false));
                try
                {
                    var psi = new ProcessStartInfo
                    {
                        FileName = "netsh.exe",
                        Arguments = "-f \"" + tmpScript + "\"",
                        Verb = "runas",
                        UseShellExecute = true,
                        WindowStyle = ProcessWindowStyle.Hidden
                    };
                    using (var p = Process.Start(psi))
                    {
                        if (p != null) p.WaitForExit(45000);
                    }
                }
                finally
                {
                    try { if (File.Exists(tmpScript)) File.Delete(tmpScript); } catch { }
                }
            }
            catch { }
        }

        private static void SetShortcutArgs(string lnkPath, string args)
        {
            Type shellType = Type.GetTypeFromProgID("WScript.Shell");
            if (shellType == null) return;
            object shell = Activator.CreateInstance(shellType);
            object sc = shellType.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { lnkPath });
            Type scType = sc.GetType();
            scType.InvokeMember("Arguments", BindingFlags.SetProperty, null, sc, new object[] { args });
            scType.InvokeMember("Save", BindingFlags.InvokeMethod, null, sc, null);
        }

        internal static void Uninstall(string installDir)
        {
            string destRoot = Path.GetFullPath(installDir);
            StopInstalledEngine(destRoot);

            try { if (File.Exists(DesktopShortcutPath())) File.Delete(DesktopShortcutPath()); } catch { }
            try { if (Directory.Exists(StartMenuShortcutDir())) Directory.Delete(StartMenuShortcutDir(), true); } catch { }
            try { Registry.CurrentUser.DeleteSubKeyTree(UNINSTALL_REG_KEY, false); } catch { }

            // Delete everything inside installDir except currently running uninstaller
            string selfPath = Path.GetFullPath(Assembly.GetExecutingAssembly().Location);
            if (Directory.Exists(destRoot))
            {
                foreach (string d in Directory.GetDirectories(destRoot))
                {
                    try { Directory.Delete(d, true); } catch { }
                }
                foreach (string f in Directory.GetFiles(destRoot))
                {
                    if (string.Equals(Path.GetFullPath(f), selfPath, StringComparison.OrdinalIgnoreCase)) continue;
                    try { File.Delete(f); } catch { }
                }
            }

            // Schedule clean removal of the uninstaller exe + empty folder after exit
            if (selfPath.StartsWith(destRoot, StringComparison.OrdinalIgnoreCase))
            {
                try
                {
                    string cmd = "/C ping 127.0.0.1 -n 3 > nul & del /f /q \"" + selfPath + "\" & rmdir /s /q \"" + destRoot + "\"";
                    Process.Start(new ProcessStartInfo
                    {
                        FileName = "cmd.exe",
                        Arguments = cmd,
                        WindowStyle = ProcessWindowStyle.Hidden,
                        CreateNoWindow = true,
                        UseShellExecute = false
                    });
                }
                catch { }
            }
        }
    }

    internal sealed class NeonButton : Control
    {
        internal bool Primary { get; set; }
        private bool _hover;
        private bool _pressed;

        internal NeonButton(string text, bool primary)
        {
            Text = text;
            Primary = primary;
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer |
                     ControlStyles.UserPaint | ControlStyles.ResizeRedraw | ControlStyles.SupportsTransparentBackColor, true);
            BackColor = Color.Transparent;
            Cursor = Cursors.Hand;
            Font = new Font("Segoe UI Semibold", 9.8f, FontStyle.Bold);
        }

        protected override void OnMouseEnter(EventArgs e) { _hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { _hover = false; _pressed = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { if (e.Button == MouseButtons.Left) { _pressed = true; Invalidate(); } base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { _pressed = false; Invalidate(); base.OnMouseUp(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;

            var r = new RectangleF(1, 1, Width - 3, Height - 3);
            using (var path = SetupForm.RoundedRect(r, 11))
            {
                if (!Enabled)
                {
                    using (var b = new SolidBrush(Color.FromArgb(40, 120, 130, 160)))
                        g.FillPath(b, path);
                }
                else if (Primary)
                {
                    Color c1 = _pressed ? Color.FromArgb(215, 28, 108) : (_hover ? Color.FromArgb(255, 62, 148) : Color.FromArgb(255, 42, 133));
                    Color c2 = _pressed ? Color.FromArgb(220, 74, 72) : (_hover ? Color.FromArgb(255, 118, 92) : Color.FromArgb(255, 94, 91));
                    using (var grad = new LinearGradientBrush(new PointF(0, 0), new PointF(Width, Height), c1, c2))
                        g.FillPath(grad, path);
                    using (var rim = new Pen(Color.FromArgb(140, 255, 210, 230), 1f))
                        g.DrawPath(rim, path);
                }
                else
                {
                    Color fill = _pressed ? Color.FromArgb(42, 54, 86) : (_hover ? Color.FromArgb(30, 40, 68) : Color.FromArgb(20, 26, 46));
                    using (var b = new SolidBrush(fill))
                        g.FillPath(b, path);
                    using (var rim = new Pen(Color.FromArgb(_hover ? 140 : 75, 160, 185, 230), 1f))
                        g.DrawPath(rim, path);
                }

                using (var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                using (var tb = new SolidBrush(Enabled ? Color.White : Color.FromArgb(120, 190, 200, 220)))
                    g.DrawString(Text, Font, tb, r, sf);
            }
        }
    }

    internal sealed class NeonCheckBox : Control
    {
        private bool _checked = true;
        private bool _hover;
        internal bool Checked
        {
            get { return _checked; }
            set { _checked = value; Invalidate(); }
        }

        internal NeonCheckBox(string text, bool initial)
        {
            Text = text;
            _checked = initial;
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer |
                     ControlStyles.UserPaint | ControlStyles.ResizeRedraw | ControlStyles.SupportsTransparentBackColor, true);
            BackColor = Color.Transparent;
            Cursor = Cursors.Hand;
            Font = new Font("Segoe UI", 9.6f, FontStyle.Regular);
            Height = 28;
        }

        protected override void OnMouseEnter(EventArgs e) { _hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { _hover = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnClick(EventArgs e) { Checked = !Checked; base.OnClick(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;

            var box = new RectangleF(1, (Height - 18) / 2f, 18, 18);
            using (var bp = SetupForm.RoundedRect(box, 5))
            {
                if (_checked)
                {
                    using (var fill = new LinearGradientBrush(new PointF(box.X, box.Y), new PointF(box.Right, box.Bottom),
                        Color.FromArgb(255, 42, 133), Color.FromArgb(38, 230, 216)))
                        g.FillPath(fill, bp);
                    using (var ck = new Pen(Color.White, 2.1f) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
                    {
                        g.DrawLines(ck, new[]
                        {
                            new PointF(box.X + 4.3f, box.Y + 9.2f),
                            new PointF(box.X + 7.6f, box.Y + 12.6f),
                            new PointF(box.X + 13.8f, box.Y + 5.8f)
                        });
                    }
                }
                else
                {
                    using (var fill = new SolidBrush(Color.FromArgb(20, 26, 46)))
                        g.FillPath(fill, bp);
                    using (var rim = new Pen(Color.FromArgb(_hover ? 180 : 100, 150, 175, 220), 1.2f))
                        g.DrawPath(rim, bp);
                }
            }

            using (var tb = new SolidBrush(Color.FromArgb(232, 226, 234, 248)))
                g.DrawString(Text, Font, tb, 28, (Height - 18) / 2f - 1f);
        }
    }

    internal sealed class SetupForm : Form
    {
        private const int W = 680;
        private const int H = 516;
        private const int CORNER = 22;

        private readonly string _version;
        private readonly Image _emblem;

        private TextBox _pathBox;
        private NeonButton _browseBtn;
        private NeonCheckBox _chkDesktop;
        private NeonCheckBox _chkStartMenu;
        private NeonCheckBox _chkFirewall;
        private NeonCheckBox _chkLaunch;
        private NeonButton _installBtn;
        private NeonButton _cancelBtn;

        private int _stage; // 0 = options, 1 = installing, 2 = done, 3 = error
        private float _progress;
        private string _statusText = "Ready to install Vice Custom";
        private string _errorText = "";
        private string _installedDir = "";

        internal SetupForm()
        {
            _version = InstallEngine.AppVersionString();
            _emblem = LoadEmblem();

            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(W, H);
            BackColor = Color.FromArgb(7, 10, 20);
            Text = "Vice Custom Setup";
            DoubleBuffered = true;

            try
            {
                using (var ico = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location))
                {
                    if (ico != null) Icon = (Icon)ico.Clone();
                }
            }
            catch { }

            using (var rp = RoundedRect(new RectangleF(0, 0, W, H), CORNER))
                Region = new Region(rp);

            MouseDown += OnWindowMouseDown;
            BuildControls();
        }

        private void BuildControls()
        {
            // Install path input inside glass panel
            _pathBox = new TextBox
            {
                Location = new Point(44, 204),
                Size = new Size(478, 28),
                Text = InstallEngine.DefaultInstallDir(),
                BackColor = Color.FromArgb(14, 19, 36),
                ForeColor = Color.FromArgb(238, 243, 255),
                BorderStyle = BorderStyle.FixedSingle,
                Font = new Font("Segoe UI", 10f, FontStyle.Regular)
            };

            _browseBtn = new NeonButton("Browse...", false)
            {
                Location = new Point(534, 199),
                Size = new Size(102, 34)
            };
            _browseBtn.Click += OnBrowse;

            _chkDesktop = new NeonCheckBox("Create Desktop shortcut (Vice Custom)", true)
            {
                Location = new Point(44, 290),
                Size = new Size(560, 28)
            };
            _chkStartMenu = new NeonCheckBox("Add Vice Custom to Start Menu & Installed Apps", true)
            {
                Location = new Point(44, 320),
                Size = new Size(560, 28)
            };
            _chkFirewall = new NeonCheckBox("Allow Vice Custom through Windows Firewall (PS5 TCP 1004-1005, UDP 1006)", true)
            {
                Location = new Point(44, 350),
                Size = new Size(592, 28)
            };
            _chkLaunch = new NeonCheckBox("Launch Vice Custom when setup completes", true)
            {
                Location = new Point(44, 380),
                Size = new Size(560, 28)
            };

            _cancelBtn = new NeonButton("Cancel", false)
            {
                Location = new Point(352, 442),
                Size = new Size(112, 42)
            };
            _cancelBtn.Click += (s, e) => Close();

            _installBtn = new NeonButton("Install Vice Custom", true)
            {
                Location = new Point(476, 442),
                Size = new Size(172, 42)
            };
            _installBtn.Click += OnPrimaryAction;

            Controls.AddRange(new Control[]
            {
                _pathBox, _browseBtn, _chkDesktop, _chkStartMenu, _chkFirewall, _chkLaunch, _cancelBtn, _installBtn
            });
        }

        private void OnWindowMouseDown(object sender, MouseEventArgs e)
        {
            if (e.Button != MouseButtons.Left) return;
            if (e.X >= W - 44 && e.Y <= 44)
            {
                if (_stage != 1) Close();
                return;
            }
            if (e.X >= W - 82 && e.X < W - 44 && e.Y <= 44)
            {
                WindowState = FormWindowState.Minimized;
                return;
            }
            NativeWin.ReleaseCapture();
            NativeWin.SendMessage(Handle, NativeWin.WM_NCLBUTTONDOWN, NativeWin.HTCAPTION, 0);
        }

        private void OnBrowse(object sender, EventArgs e)
        {
            using (var dlg = new FolderBrowserDialog())
            {
                dlg.Description = "Choose where to install Vice Custom";
                dlg.SelectedPath = Directory.Exists(_pathBox.Text) ? _pathBox.Text : InstallEngine.DefaultInstallDir();
                if (dlg.ShowDialog(this) == DialogResult.OK && !string.IsNullOrWhiteSpace(dlg.SelectedPath))
                {
                    string picked = dlg.SelectedPath;
                    if (!picked.EndsWith("Vice Custom", StringComparison.OrdinalIgnoreCase) &&
                        !picked.EndsWith("ViceCustom", StringComparison.OrdinalIgnoreCase))
                    {
                        picked = Path.Combine(picked, "Vice Custom");
                    }
                    _pathBox.Text = picked;
                }
            }
        }

        private void OnPrimaryAction(object sender, EventArgs e)
        {
            if (_stage == 2)
            {
                if (_chkLaunch.Checked)
                {
                    string exe = Path.Combine(_installedDir, "ViceCustom.exe");
                    if (File.Exists(exe))
                    {
                        try { Process.Start(new ProcessStartInfo { FileName = exe, WorkingDirectory = _installedDir, UseShellExecute = true }); }
                        catch { }
                    }
                }
                Close();
                return;
            }

            if (_stage == 3)
            {
                Close();
                return;
            }

            string target = (_pathBox.Text ?? "").Trim();
            if (string.IsNullOrEmpty(target))
            {
                MessageBox.Show(this, "Please choose an install folder.", "Vice Custom Setup", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            _installedDir = target;
            bool desk = _chkDesktop.Checked;
            bool sm = _chkStartMenu.Checked;
            bool fw = _chkFirewall.Checked;

            _stage = 1;
            _progress = 0.03f;
            _statusText = "Starting installation...";
            _pathBox.Visible = false;
            _browseBtn.Visible = false;
            _chkDesktop.Visible = false;
            _chkStartMenu.Visible = false;
            _chkFirewall.Visible = false;
            _chkLaunch.Visible = false;
            _installBtn.Enabled = false;
            _cancelBtn.Enabled = false;
            _installBtn.Text = "Installing...";
            Invalidate();

            var worker = new Thread(() =>
            {
                try
                {
                    InstallEngine.Install(target, desk, sm, fw, (frac, msg) =>
                    {
                        if (IsHandleCreated)
                        {
                            BeginInvoke((Action)(() =>
                            {
                                _progress = frac;
                                _statusText = msg;
                                Invalidate();
                            }));
                        }
                    });
                    if (IsHandleCreated)
                    {
                        BeginInvoke((Action)(() =>
                        {
                            _stage = 2;
                            _progress = 1.0f;
                            _statusText = "Vice Custom " + _version + " is installed and ready!";
                            _chkLaunch.Location = new Point(44, 356);
                            _chkLaunch.Visible = true;
                            _cancelBtn.Visible = false;
                            _installBtn.Enabled = true;
                            _installBtn.Text = _chkLaunch.Checked ? "Launch & Finish" : "Finish";
                            _installBtn.Location = new Point(468, 442);
                            _installBtn.Size = new Size(180, 42);
                            Invalidate();
                        }));
                    }
                }
                catch (Exception ex)
                {
                    if (IsHandleCreated)
                    {
                        BeginInvoke((Action)(() =>
                        {
                            _stage = 3;
                            _errorText = ex.Message;
                            _statusText = "Installation failed";
                            _cancelBtn.Visible = false;
                            _installBtn.Enabled = true;
                            _installBtn.Text = "Close";
                            Invalidate();
                        }));
                    }
                }
            }) { IsBackground = true };
            worker.Start();
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            PaintWizard(e.Graphics, W, H, _version, _emblem, _stage, _progress, _statusText, _installedDir, _errorText);
        }

        internal static void RenderPreviewPng(string outPath)
        {
            using (var form = new SetupForm())
            {
                form.StartPosition = FormStartPosition.Manual;
                form.Location = new Point(-32000, -32000);
                form.ShowInTaskbar = false;
                form.Show();
                Application.DoEvents();
                using (var bmp = new Bitmap(W, H, PixelFormat.Format32bppArgb))
                {
                    form.DrawToBitmap(bmp, new Rectangle(0, 0, W, H));
                    bmp.Save(outPath, ImageFormat.Png);
                }
                form.Close();
            }
        }

        private static void PaintWizard(Graphics g, int w, int h, string version, Image emblem,
                                        int stage, float progress, string statusText, string installedDir, string errorText)
        {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;

            // 1. Leonida dark obsidian backdrop
            using (var bg = new LinearGradientBrush(new PointF(0, 0), new PointF(w, h),
                Color.FromArgb(6, 9, 18), Color.FromArgb(14, 11, 28)))
            {
                g.FillRectangle(bg, 0, 0, w, h);
            }

            DrawGlow(g, 90, 70, 260, Color.FromArgb(62, 255, 42, 133));
            DrawGlow(g, w - 80, h - 60, 260, Color.FromArgb(48, 38, 230, 216));

            // Top neon accent line
            using (var topGrad = new LinearGradientBrush(new PointF(0, 0), new PointF(w, 0),
                Color.FromArgb(255, 42, 133), Color.FromArgb(38, 230, 216)))
            {
                topGrad.InterpolationColors = new ColorBlend(4)
                {
                    Colors = new[]
                    {
                        Color.FromArgb(255, 42, 133),
                        Color.FromArgb(255, 94, 91),
                        Color.FromArgb(255, 180, 67),
                        Color.FromArgb(38, 230, 216)
                    },
                    Positions = new[] { 0f, 0.35f, 0.65f, 1f }
                };
                g.FillRectangle(topGrad, 0, 0, w, 4f);
            }

            // Window controls top-right
            using (var wf = new Font("Segoe UI", 11f, FontStyle.Regular))
            using (var wb = new SolidBrush(Color.FromArgb(150, 195, 210, 235)))
            {
                g.DrawString("–", wf, wb, w - 66, 12);
                g.DrawString("×", wf, wb, w - 34, 12);
            }

            // Hero Header Card
            if (emblem != null)
                g.DrawImage(emblem, 32, 34, 82, 82);

            using (var ef = new Font("Segoe UI Semibold", 8.5f, FontStyle.Bold))
            using (var eb = new SolidBrush(Color.FromArgb(230, 38, 230, 216)))
                g.DrawString("WINDOWS INSTALLER  ·  v" + version, ef, eb, 132, 38);

            using (var tf = new Font("Segoe UI", 24f, FontStyle.Bold | FontStyle.Italic))
            {
                SizeF s1 = g.MeasureString("VICE", tf, PointF.Empty, StringFormat.GenericTypographic);
                using (var b1 = new SolidBrush(Color.White))
                    g.DrawString("VICE", tf, b1, 130, 56, StringFormat.GenericTypographic);
                float x2 = 130 + s1.Width + 11f;
                using (var b2 = new LinearGradientBrush(new PointF(x2, 56), new PointF(x2 + 190, 100),
                    Color.FromArgb(255, 62, 148), Color.FromArgb(38, 230, 216)))
                    g.DrawString("CUSTOM", tf, b2, x2, 56, StringFormat.GenericTypographic);
            }

            using (var sf = new Font("Segoe UI", 9.6f, FontStyle.Regular))
            using (var sb = new SolidBrush(Color.FromArgb(190, 192, 206, 230)))
                g.DrawString("GTA VI Story Save Editor (PS5 & Xbox)  ·  Native launcher & signed updates", sf, sb, 132, 101);

            // Subtle divider line
            using (var div = new Pen(Color.FromArgb(40, 255, 255, 255), 1f))
                g.DrawLine(div, 32, 136, w - 32, 136);

            // Main Content Card
            var cardRect = new RectangleF(28, 152, w - 56, 274);
            using (var cardPath = RoundedRect(cardRect, 16))
            using (var cardFill = new SolidBrush(Color.FromArgb(175, 11, 16, 30)))
            using (var cardRim = new Pen(Color.FromArgb(45, 255, 255, 255), 1f))
            {
                g.FillPath(cardFill, cardPath);
                g.DrawPath(cardRim, cardPath);
            }

            if (stage == 0)
            {
                using (var lf = new Font("Segoe UI Semibold", 9.2f, FontStyle.Bold))
                using (var lb = new SolidBrush(Color.FromArgb(230, 224, 234, 250)))
                    g.DrawString("INSTALL LOCATION", lf, lb, 44, 174);

                // Safe migration notice pill inside card
                var pill = new RectangleF(44, 244, w - 88, 36);
                using (var pp = RoundedRect(pill, 9))
                using (var pf = new SolidBrush(Color.FromArgb(26, 38, 230, 216)))
                using (var pr = new Pen(Color.FromArgb(80, 38, 230, 216), 1f))
                {
                    g.FillPath(pf, pp);
                    g.DrawPath(pr, pp);
                }
                using (var nf = new Font("Segoe UI", 8.6f, FontStyle.Regular))
                using (var nb = new SolidBrush(Color.FromArgb(225, 196, 246, 242)))
                    g.DrawString("Existing Save Garage saves & pairing are safely kept and auto-migrated to %LOCALAPPDATA%\\ViceCustom.", nf, nb, 56, 254);
            }
            else if (stage == 1)
            {
                using (var hf = new Font("Segoe UI Semibold", 12.5f, FontStyle.Bold))
                using (var hb = new SolidBrush(Color.White))
                    g.DrawString("Installing Vice Custom...", hf, hb, 48, 186);

                using (var df = new Font("Segoe UI", 9.2f, FontStyle.Regular))
                using (var db = new SolidBrush(Color.FromArgb(190, 192, 206, 230)))
                    g.DrawString("Target: " + installedDir, df, db, 48, 218);

                // Progress bar
                int pct = Math.Max(0, Math.Min(100, (int)Math.Round(progress * 100f)));
                using (var stf = new Font("Segoe UI Semibold", 9f, FontStyle.Bold))
                using (var stb = new SolidBrush(Color.FromArgb(235, 38, 230, 216)))
                    g.DrawString(statusText, stf, stb, 48, 266);

                using (var pf = new Font("Consolas", 10f, FontStyle.Bold))
                using (var pb = new SolidBrush(Color.White))
                {
                    string ps = pct + "%";
                    SizeF psz = g.MeasureString(ps, pf);
                    g.DrawString(ps, pf, pb, w - 48 - psz.Width, 265);
                }

                var track = new RectangleF(48, 296, w - 96, 12);
                using (var tp = RoundedRect(track, 6))
                using (var tf = new SolidBrush(Color.FromArgb(220, 20, 28, 50)))
                    g.FillPath(tf, tp);

                float fw = Math.Max(16f, track.Width * Math.Max(0.02f, Math.Min(1f, progress)));
                var fill = new RectangleF(track.X, track.Y, fw, track.Height);
                using (var fp = RoundedRect(fill, 6))
                using (var fg = new LinearGradientBrush(new PointF(track.X, 0), new PointF(track.Right, 0),
                    Color.FromArgb(255, 42, 133), Color.FromArgb(38, 230, 216)))
                    g.FillPath(fg, fp);

                using (var sf = new Font("Segoe UI", 8.6f, FontStyle.Regular))
                using (var sb = new SolidBrush(Color.FromArgb(165, 175, 190, 216)))
                    g.DrawString("Setting up native ViceCustom.exe launcher, Python runtime, and Start Menu / Desktop shortcuts.", sf, sb, 48, 326);
            }
            else if (stage == 2)
            {
                // Completed state
                using (var checkFill = new SolidBrush(Color.FromArgb(40, 62, 232, 139)))
                using (var checkRim = new Pen(Color.FromArgb(200, 62, 232, 139), 2f))
                {
                    g.FillEllipse(checkFill, 48, 180, 44, 44);
                    g.DrawEllipse(checkRim, 48, 180, 44, 44);
                }
                using (var ck = new Pen(Color.FromArgb(62, 232, 139), 3f) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
                {
                    g.DrawLines(ck, new[] { new PointF(60, 203), new PointF(67, 211), new PointF(81, 193) });
                }

                using (var hf = new Font("Segoe UI Semibold", 15f, FontStyle.Bold))
                using (var hb = new SolidBrush(Color.White))
                    g.DrawString("Vice Custom is ready!", hf, hb, 108, 183);

                using (var sf = new Font("Segoe UI", 9.6f, FontStyle.Regular))
                using (var sb = new SolidBrush(Color.FromArgb(200, 196, 210, 234)))
                    g.DrawString("Installed cleanly to:\n" + installedDir + "\n\nSigned in-app auto-updates from github.com/NexusRisen/Vice-Custom are enabled.", sf, sb, 48, 240);
            }
            else
            {
                using (var hf = new Font("Segoe UI Semibold", 14f, FontStyle.Bold))
                using (var hb = new SolidBrush(Color.FromArgb(255, 110, 120)))
                    g.DrawString("Installation could not complete", hf, hb, 48, 186);

                using (var ef = new Font("Segoe UI", 9.5f, FontStyle.Regular))
                using (var eb = new SolidBrush(Color.FromArgb(225, 230, 236, 248)))
                    g.DrawString(errorText, ef, eb, new RectangleF(48, 224, w - 96, 150));
            }

            // Bottom attribution text (left of buttons)
            using (var ff = new Font("Segoe UI", 8.2f, FontStyle.Regular))
            using (var fb = new SolidBrush(Color.FromArgb(145, 152, 168, 196)))
                g.DrawString("Based on Save Garage by NotHGM (GPL-3.0 + NOTICE)\ngithub.com/NexusRisen/Vice-Custom", ff, fb, 32, 448);

            // Outer neon glass rim
            using (var rim = RoundedRect(new RectangleF(1f, 1f, w - 2.5f, h - 2.5f), CORNER - 1))
            using (var rg = new LinearGradientBrush(new PointF(0, 0), new PointF(w, h),
                Color.FromArgb(145, 255, 42, 133), Color.FromArgb(145, 38, 230, 216)))
            using (var rp = new Pen(rg, 1.6f))
                g.DrawPath(rp, rim);
        }

        private static void DrawGlow(Graphics g, float cx, float cy, float r, Color c)
        {
            using (var gp = new GraphicsPath())
            {
                gp.AddEllipse(cx - r, cy - r, r * 2f, r * 2f);
                using (var pgb = new PathGradientBrush(gp))
                {
                    pgb.CenterColor = c;
                    pgb.SurroundColors = new[] { Color.FromArgb(0, c.R, c.G, c.B) };
                    g.FillPath(pgb, gp);
                }
            }
        }

        internal static GraphicsPath RoundedRect(RectangleF r, float radius)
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

        private static Image LoadEmblem()
        {
            try
            {
                using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("vc-icon.png"))
                {
                    if (s != null) return Image.FromStream(s);
                }
            }
            catch { }
            return null;
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing && _emblem != null) _emblem.Dispose();
            base.Dispose(disposing);
        }
    }

    internal static class Program
    {
        [STAThread]
        private static int Main(string[] args)
        {
            try
            {
                try { NativeWin.SetProcessDPIAware(); } catch { }
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);

                bool silent = false;
                bool uninstall = false;
                bool noShortcuts = false;
                bool noLaunch = false;
                string customDir = null;
                string previewPng = null;

                for (int i = 0; i < args.Length; i++)
                {
                    string a = args[i];
                    if (a == "--silent" || a == "/S") silent = true;
                    else if (a == "--uninstall") uninstall = true;
                    else if (a == "--no-shortcuts") noShortcuts = true;
                    else if (a == "--no-launch") noLaunch = true;
                    else if (a == "--dir" && i + 1 < args.Length) customDir = args[++i];
                    else if (a == "--render-preview" && i + 1 < args.Length) previewPng = args[++i];
                }

                if (!string.IsNullOrEmpty(previewPng))
                {
                    SetupForm.RenderPreviewPng(previewPng);
                    return 0;
                }

                if (uninstall)
                {
                    string dir = customDir;
                    if (string.IsNullOrEmpty(dir))
                    {
                        try
                        {
                            using (var k = Registry.CurrentUser.OpenSubKey(InstallEngine.UNINSTALL_REG_KEY))
                                dir = k != null ? (k.GetValue("InstallLocation") as string) : null;
                        }
                        catch { }
                    }
                    if (string.IsNullOrEmpty(dir))
                        dir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location) ?? InstallEngine.DefaultInstallDir();

                    if (!silent)
                    {
                        var res = MessageBox.Show(
                            "Uninstall Vice Custom from:\n" + dir + "\n\n" +
                            "Your saves, backups, and console pairing in %LOCALAPPDATA%\\ViceCustom will be kept safe.",
                            "Uninstall Vice Custom",
                            MessageBoxButtons.YesNo,
                            MessageBoxIcon.Question
                        );
                        if (res != DialogResult.Yes) return 0;
                    }

                    InstallEngine.Uninstall(dir);
                    if (!silent)
                    {
                        MessageBox.Show(
                            "Vice Custom has been uninstalled.\n\nYour saves and backups in %LOCALAPPDATA%\\ViceCustom were preserved.",
                            "Vice Custom Uninstalled",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Information
                        );
                    }
                    return 0;
                }

                if (silent)
                {
                    string dir = string.IsNullOrEmpty(customDir) ? InstallEngine.DefaultInstallDir() : customDir;
                    InstallEngine.Install(dir, !noShortcuts, !noShortcuts, false, (f, m) => { });
                    if (!noLaunch)
                    {
                        string exe = Path.Combine(dir, "ViceCustom.exe");
                        if (File.Exists(exe))
                            Process.Start(new ProcessStartInfo { FileName = exe, WorkingDirectory = dir, UseShellExecute = true });
                    }
                    return 0;
                }

                Application.Run(new SetupForm());
                return 0;
            }
            catch (Exception ex)
            {
                MessageBox.Show("Vice Custom Setup error:\n\n" + ex.Message, "Vice Custom Setup",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }
        }
    }
}
