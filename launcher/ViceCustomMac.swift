// Vice Custom - Native macOS Desktop Application (Cocoa + WKWebView Shell)
// Copyright (C) 2026 NexusRisen - Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)
// Free software under the GNU GPL v3 with the additional terms in NOTICE; see LICENSE.

import Cocoa
import WebKit
import Security
import Darwin

// MARK: - Helpers

private func appVersion() -> String {
    if let v = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String, !v.isEmpty {
        return v
    }
    return "1.0.0"
}

private func generateSessionToken() -> String {
    let alphabet = Array("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
    var bytes = [UInt8](repeating: 0, count: 48)
    let status = SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes)
    if status == errSecSuccess {
        return String(bytes.map { alphabet[Int($0) % alphabet.count] })
    }
    return UUID().uuidString.replacingOccurrences(of: "-", with: "") +
           UUID().uuidString.replacingOccurrences(of: "-", with: "")
}

private func findFreeLoopbackPort() -> UInt16 {
    let fd = socket(AF_INET, SOCK_STREAM, 0)
    if fd < 0 { return 7283 }
    defer { close(fd) }

    var addr = sockaddr_in()
    addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
    addr.sin_family = sa_family_t(AF_INET)
    addr.sin_port = 0
    addr.sin_addr = in_addr(s_addr: inet_addr("127.0.0.1"))

    let bindRes = withUnsafePointer(to: &addr) {
        $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
            bind(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size))
        }
    }
    guard bindRes == 0 else { return 7283 }

    var bound = sockaddr_in()
    var len = socklen_t(MemoryLayout<sockaddr_in>.size)
    let nameRes = withUnsafeMutablePointer(to: &bound) {
        $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
            getsockname(fd, $0, &len)
        }
    }
    guard nameRes == 0 else { return 7283 }
    return UInt16(bigEndian: bound.sin_port)
}

private func engineBinaryURL() -> URL {
    let execDir = URL(fileURLWithPath: CommandLine.arguments[0]).resolvingSymlinksInPath().deletingLastPathComponent()
    return execDir.appendingPathComponent("vice-custom-engine")
}

// Forward CLI-only invocations (--help, --mod, --no-browser, --host, --allow) directly to the Python engine
private func maybeForwardCLIToEngine() {
    let args = Array(CommandLine.arguments.dropFirst())
    let cliFlags: Set<String> = ["-h", "--help", "--mod", "--no-browser", "--host", "--allow"]
    if args.contains(where: { cliFlags.contains($0) }) {
        let engine = engineBinaryURL().path
        var cArgs: [UnsafeMutablePointer<CChar>?] = [strdup(engine)]
        for a in args {
            cArgs.append(strdup(a))
        }
        cArgs.append(nil)
        execv(engine, cArgs)
        fputs("Vice Custom: failed to execute engine at \(engine)\n", stderr)
        exit(127)
    }
}

// MARK: - App Delegate & WKWebView Window

final class ViceCustomAppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate {
    private var window: NSWindow!
    private var webView: WKWebView!
    private var engineProcess: Process?
    private var lifelinePipe: Pipe?
    private var stderrPipe: Pipe?
    private var stderrTail = ""
    private let stderrLock = NSLock()

    private let port: UInt16 = findFreeLoopbackPort()
    private let token: String = generateSessionToken()
    private var shuttingDown = false
    private var engineReady = false

    private var baseURL: URL {
        URL(string: "http://127.0.0.1:\(port)")!
    }

    private var tokenizedEntryURL: URL {
        URL(string: "http://127.0.0.1:\(port)/?sg_token=\(token)")!
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.appearance = NSAppearance(named: .darkAqua)
        setupMenuBar()
        setupWindow()
        showSplashHTML()
        startEngine()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        return true
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag {
            window?.makeKeyAndOrderFront(nil)
        }
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        shuttingDown = true
        stopEngine()
    }

    // MARK: - Menu Bar (enables Cmd+C/V/X/A/Z, Reload, Open in Browser, Quit)

    private func setupMenuBar() {
        let mainMenu = NSMenu()

        // App Menu
        let appMenuItem = NSMenuItem()
        let appMenu = NSMenu(title: "Vice Custom")
        appMenu.addItem(withTitle: "About Vice Custom", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "Hide Vice Custom", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        let hideOthers = appMenu.addItem(withTitle: "Hide Others", action: #selector(NSApplication.hideOtherApplications(_:)), keyEquivalent: "h")
        hideOthers.keyEquivalentModifierMask = [.command, .option]
        appMenu.addItem(withTitle: "Show All", action: #selector(NSApplication.unhideAllApplications(_:)), keyEquivalent: "")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "Quit Vice Custom", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appMenuItem.submenu = appMenu
        mainMenu.addItem(appMenuItem)

        // Edit Menu (essential for copy/paste of Priority keys, share codes, etc.)
        let editMenuItem = NSMenuItem()
        let editMenu = NSMenu(title: "Edit")
        editMenu.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        editMenu.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "Z")
        editMenu.addItem(NSMenuItem.separator())
        editMenu.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editMenuItem.submenu = editMenu
        mainMenu.addItem(editMenuItem)

        // View Menu
        let viewMenuItem = NSMenuItem()
        let viewMenu = NSMenu(title: "View")
        viewMenu.addItem(withTitle: "Reload", action: #selector(reloadPage), keyEquivalent: "r")
        viewMenu.addItem(withTitle: "Open in Default Browser", action: #selector(openInBrowser), keyEquivalent: "b")
        viewMenu.addItem(NSMenuItem.separator())
        let fullScreen = viewMenu.addItem(withTitle: "Enter Full Screen", action: #selector(NSWindow.toggleFullScreen(_:)), keyEquivalent: "f")
        fullScreen.keyEquivalentModifierMask = [.command, .control]
        viewMenuItem.submenu = viewMenu
        mainMenu.addItem(viewMenuItem)

        // Window Menu
        let winMenuItem = NSMenuItem()
        let winMenu = NSMenu(title: "Window")
        winMenu.addItem(withTitle: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        winMenu.addItem(withTitle: "Zoom", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        winMenu.addItem(withTitle: "Close Window", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        winMenuItem.submenu = winMenu
        mainMenu.addItem(winMenuItem)

        NSApp.mainMenu = mainMenu
        NSApp.windowsMenu = winMenu
    }

    @objc private func reloadPage() {
        if engineReady {
            webView.reload()
        }
    }

    @objc private func openInBrowser() {
        if engineReady {
            NSWorkspace.shared.open(tokenizedEntryURL)
        }
    }

    // MARK: - Window & WKWebView Setup

    private func setupWindow() {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.preferences.javaScriptCanOpenWindowsAutomatically = true
        if ProcessInfo.processInfo.environment["VICECUSTOM_DEVTOOLS"] == "1" {
            config.preferences.setValue(true, forKey: "developerExtrasEnabled")
        }

        let rect = NSRect(x: 0, y: 0, width: 1360, height: 880)
        window = NSWindow(
            contentRect: rect,
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = "Vice Custom"
        window.minSize = NSSize(width: 960, height: 640)
        window.backgroundColor = NSColor(calibratedRed: 0.024, green: 0.035, blue: 0.071, alpha: 1.0)
        window.isOpaque = true
        window.titlebarAppearsTransparent = true
        window.delegate = self
        window.center()
        window.setFrameAutosaveName("ViceCustomMainWindow")

        webView = WKWebView(frame: window.contentView!.bounds, configuration: config)
        webView.autoresizingMask = [.width, .height]
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.setValue(false, forKey: "drawsBackground")

        window.contentView?.addSubview(webView)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func showSplashHTML() {
        let ver = appVersion()
        let html = """
        <!doctype html>
        <html lang="en">
        <head>
        <meta charset="utf-8">
        <meta name="color-scheme" content="dark">
        <style>
          html, body {
            margin: 0; height: 100%; background: #060912; color: #f6f2ee;
            font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", system-ui, sans-serif;
            display: flex; align-items: center; justify-content: center;
            user-select: none; -webkit-user-select: none;
          }
          .wrap { text-align: center; max-width: 420px; padding: 32px; }
          .title {
            font-size: 32px; font-weight: 800; letter-spacing: 0.06em;
            background: linear-gradient(90deg, #ff5ea8, #ff9966, #5ce1e6);
            -webkit-background-clip: text; -webkit-text-fill-color: transparent;
            margin: 0 0 8px;
          }
          .ver { font-size: 13px; color: #8c96b2; margin-bottom: 24px; }
          .bar {
            width: 240px; height: 4px; border-radius: 99px;
            background: rgba(255,255,255,0.1); overflow: hidden; margin: 0 auto 14px;
          }
          .bar > span {
            display: block; width: 45%; height: 100%; border-radius: 99px;
            background: linear-gradient(90deg, #ff5ea8, #5ce1e6);
            animation: slide 1.1s ease-in-out infinite;
          }
          @keyframes slide {
            0% { transform: translateX(-100%); }
            100% { transform: translateX(320%); }
          }
          .status { font-size: 13px; color: #b7c0d8; }
        </style>
        </head>
        <body>
          <div class="wrap">
            <div class="title">VICE CUSTOM</div>
            <div class="ver">v\(ver) · macOS</div>
            <div class="bar"><span></span></div>
            <div class="status">Starting Leonida Save Engine…</div>
          </div>
        </body>
        </html>
        """
        webView.loadHTMLString(html, baseURL: nil)
    }

    // MARK: - Engine Process Lifecycle

    private func startEngine() {
        let engine = engineBinaryURL()
        guard FileManager.default.isExecutableFile(atPath: engine.path) else {
            showFatalError("Vice Custom engine binary is missing:\n\(engine.path)")
            return
        }

        let proc = Process()
        proc.executableURL = engine

        var env = ProcessInfo.processInfo.environment
        env["SAVEGARAGE_DESKTOP"] = "1"
        env["VICECUSTOM_DESKTOP"] = "1"
        env["SAVEGARAGE_NO_BROWSER"] = "1"
        env["SAVEGARAGE_PORT"] = String(port)
        env["SAVEGARAGE_TOKEN"] = token
        env["SAVEGARAGE_SHELL"] = "macos/\(appVersion())"
        env["SAVEGARAGE_LIFELINE"] = "stdin"
        proc.environment = env

        // Lifeline pipe: kept open until this app terminates; closing it tells engine/app.py to exit cleanly.
        let life = Pipe()
        proc.standardInput = life.fileHandleForReading
        self.lifelinePipe = life

        let err = Pipe()
        proc.standardError = err
        proc.standardOutput = FileHandle.nullDevice
        self.stderrPipe = err

        err.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty { return }
            if let text = String(data: data, encoding: .utf8), let self = self {
                self.stderrLock.lock()
                self.stderrTail = String((self.stderrTail + text).suffix(2000))
                self.stderrLock.unlock()
            }
        }

        proc.terminationHandler = { [weak self] finished in
            DispatchQueue.main.async {
                guard let self = self else { return }
                if self.shuttingDown { return }
                if self.engineReady && finished.terminationStatus == 0 {
                    // User clicked Quit inside the web UI
                    self.shuttingDown = true
                    NSApp.terminate(nil)
                    return
                }
                self.stderrLock.lock()
                let tail = self.stderrTail.trimmingCharacters(in: .whitespacesAndNewlines)
                self.stderrLock.unlock()
                let detail = tail.isEmpty ? "Exit code \(finished.terminationStatus)." : tail
                self.showFatalError("The Vice Custom engine stopped unexpectedly.\n\n\(detail)")
            }
        }

        do {
            try proc.run()
            self.engineProcess = proc
            waitForEngineReady()
        } catch {
            showFatalError("Could not launch Vice Custom engine:\n\(error.localizedDescription)")
        }
    }

    private func waitForEngineReady() {
        let stateURL = URL(string: "http://127.0.0.1:\(port)/api/state")!
        let deadline = Date().addingTimeInterval(35.0)

        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let cfg = URLSessionConfiguration.ephemeral
            cfg.timeoutIntervalForRequest = 1.5
            cfg.requestCachePolicy = .reloadIgnoringLocalCacheData
            let session = URLSession(configuration: cfg)

            while Date() < deadline {
                guard let self = self, !self.shuttingDown else { return }
                if let proc = self.engineProcess, !proc.isRunning { return }

                var req = URLRequest(url: stateURL)
                req.setValue(self.token, forHTTPHeaderField: "X-SaveGarage-Token")

                let sem = DispatchSemaphore(value: 0)
                var ok = false
                session.dataTask(with: req) { _, resp, _ in
                    if let http = resp as? HTTPURLResponse, http.statusCode == 200 {
                        ok = true
                    }
                    sem.signal()
                }.resume()
                _ = sem.wait(timeout: .now() + 2.0)

                if ok {
                    DispatchQueue.main.async {
                        guard !self.shuttingDown else { return }
                        self.engineReady = true
                        self.webView.load(URLRequest(url: self.tokenizedEntryURL))
                    }
                    return
                }
                Thread.sleep(forTimeInterval: 0.15)
            }

            DispatchQueue.main.async {
                guard let self = self, !self.shuttingDown else { return }
                self.stderrLock.lock()
                let tail = self.stderrTail.trimmingCharacters(in: .whitespacesAndNewlines)
                self.stderrLock.unlock()
                let extra = tail.isEmpty ? "" : "\n\n\(tail)"
                self.showFatalError("Vice Custom engine did not respond in time.\(extra)")
            }
        }
    }

    private func stopEngine() {
        stderrPipe?.fileHandleForReading.readabilityHandler = nil
        // Close write end of lifeline pipe first so lifeline_watch() exits cleanly
        try? lifelinePipe?.fileHandleForWriting.close()
        lifelinePipe = nil
        if let proc = engineProcess, proc.isRunning {
            proc.terminate()
        }
        engineProcess = nil
    }

    private func showFatalError(_ message: String) {
        let alert = NSAlert()
        alert.alertStyle = .critical
        alert.messageText = "Vice Custom could not start"
        alert.informativeText = message
        alert.addButton(withTitle: "Quit")
        alert.runModal()
        shuttingDown = true
        NSApp.terminate(nil)
    }

    // MARK: - WKNavigationDelegate

    private func isLocalAppURL(_ url: URL) -> Bool {
        guard let host = url.host?.lowercased() else { return false }
        let isLoopback = (host == "127.0.0.1" || host == "localhost")
        let matchesPort = (url.port == Int(port))
        return isLoopback && matchesPort
    }

    func webView(_ webView: WKWebView,
                 decidePolicyFor navigationAction: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = navigationAction.request.url else {
            decisionHandler(.allow)
            return
        }
        if url.scheme == "about" || url.scheme == "blob" || url.scheme == "data" || isLocalAppURL(url) {
            decisionHandler(.allow)
            return
        }
        // External links (GarlicSaves device sign-in, Discord, GitHub, etc.) open in the user's default browser
        if url.scheme == "http" || url.scheme == "https" {
            NSWorkspace.shared.open(url)
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView,
                 decidePolicyFor navigationResponse: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        if let http = navigationResponse.response as? HTTPURLResponse,
           let disp = http.value(forHTTPHeaderField: "Content-Disposition"),
           disp.lowercased().contains("attachment") {
            if #available(macOS 11.3, *) {
                decisionHandler(.download)
                return
            }
        }
        if !navigationResponse.canShowMIMEType {
            if #available(macOS 11.3, *) {
                decisionHandler(.download)
                return
            }
        }
        decisionHandler(.allow)
    }

    @available(macOS 11.3, *)
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }

    @available(macOS 11.3, *)
    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    // MARK: - WKUIDelegate (target="_blank", alert/confirm/prompt, file picker)

    func webView(_ webView: WKWebView,
                 createWebViewWith configuration: WKWebViewConfiguration,
                 for navigationAction: WKNavigationAction,
                 windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = navigationAction.request.url {
            if isLocalAppURL(url) {
                webView.load(navigationAction.request)
            } else if url.scheme == "http" || url.scheme == "https" {
                NSWorkspace.shared.open(url)
            }
        }
        return nil
    }

    func webView(_ webView: WKWebView,
                 runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping () -> Void) {
        let alert = NSAlert()
        alert.messageText = "Vice Custom"
        alert.informativeText = message
        alert.addButton(withTitle: "OK")
        alert.beginSheetModal(for: window) { _ in completionHandler() }
    }

    func webView(_ webView: WKWebView,
                 runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = "Vice Custom"
        alert.informativeText = message
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Cancel")
        alert.beginSheetModal(for: window) { resp in
            completionHandler(resp == .alertFirstButtonReturn)
        }
    }

    func webView(_ webView: WKWebView,
                 runJavaScriptTextInputPanelWithPrompt prompt: String,
                 defaultText: String?,
                 initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (String?) -> Void) {
        let alert = NSAlert()
        alert.messageText = "Vice Custom"
        alert.informativeText = prompt
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 320, height: 24))
        field.stringValue = defaultText ?? ""
        alert.accessoryView = field
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Cancel")
        alert.beginSheetModal(for: window) { resp in
            completionHandler(resp == .alertFirstButtonReturn ? field.stringValue : nil)
        }
    }

    func webView(_ webView: WKWebView,
                 runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.beginSheetModal(for: window) { resp in
            completionHandler(resp == .OK ? panel.urls : nil)
        }
    }
}

@available(macOS 11.3, *)
extension ViceCustomAppDelegate: WKDownloadDelegate {
    func download(_ download: WKDownload,
                  decideDestinationUsing response: URLResponse,
                  suggestedFilename: String,
                  completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = suggestedFilename
        panel.directoryURL = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask).first
        panel.beginSheetModal(for: window) { resp in
            completionHandler(resp == .OK ? panel.url : nil)
        }
    }
}

// MARK: - Entry Point

maybeForwardCLIToEngine()

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let delegate = ViceCustomAppDelegate()
app.delegate = delegate
app.run()
