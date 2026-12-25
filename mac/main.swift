// Lecture Miner for Mac: a small window that sets up the engine once, runs the app on this Mac only and opens it in the browser.
// The program itself is the Python code in Resources/app, the same code as the Windows version.
import AppKit
import CryptoKit

let port = 8765
let home = FileManager.default.homeDirectoryForCurrentUser
let base = home.appendingPathComponent("Library/Application Support/LectureMiner")
let logFile = home.appendingPathComponent("Library/Logs/Lecture Miner.log")
let appDir = Bundle.main.resourceURL!.appendingPathComponent("app")
let site = URL(string: "http://127.0.0.1:\(port)/")!
// Python for Apple silicon from the python-build-standalone project, checked against this fingerprint before use.
let pyName = "cpython-3.12.16+20261215-aarch64-apple-darwin-install_only_stripped.tar.gz"
let pyURL = URL(string: "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/" + pyName.replacingOccurrences(of: "+", with: "%2B"))!
let pySHA = "608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255"
let pyDir = base.appendingPathComponent("python-3.12.16-20261215")

struct Problem: Error { let text: String }

final class Downloader: NSObject, URLSessionDownloadDelegate {
    private let done = DispatchSemaphore(value: 0)
    private var problem: String?
    private let target: URL
    private let progress: (Double) -> Void
    init(_ target: URL, _ progress: @escaping (Double) -> Void) { self.target = target; self.progress = progress }
    func run(_ url: URL) throws {
        let s = URLSession(configuration: .ephemeral, delegate: self, delegateQueue: nil)
        s.downloadTask(with: url).resume(); done.wait(); s.invalidateAndCancel()
        if let p = problem { throw Problem(text: p) }
    }
    func urlSession(_ s: URLSession, downloadTask: URLSessionDownloadTask, didWriteData: Int64, totalBytesWritten n: Int64, totalBytesExpectedToWrite t: Int64) { if t > 0 { progress(Double(n) / Double(t)) } }
    func urlSession(_ s: URLSession, downloadTask: URLSessionDownloadTask, didFinishDownloadingTo f: URL) {
        let code = (downloadTask.response as? HTTPURLResponse)?.statusCode ?? 0
        if code != 200 { problem = "The download page answered with error \(code)."; return }
        do { try? FileManager.default.removeItem(at: target); try FileManager.default.moveItem(at: f, to: target) } catch { problem = error.localizedDescription }
    }
    func urlSession(_ s: URLSession, task: URLSessionTask, didCompleteWithError e: Error?) { if let e = e { problem = e.localizedDescription }; done.signal() }
}

final class App: NSObject, NSApplicationDelegate, NSWindowDelegate {
    var window: NSWindow!
    let status = NSTextField(wrappingLabelWithString: "Starting…"), detail = NSTextField(wrappingLabelWithString: "")
    let bar = NSProgressIndicator()
    let open = NSButton(title: "Open Lecture Miner", target: nil, action: nil), retry = NSButton(title: "Try again", target: nil, action: nil), log = NSButton(title: "Show log", target: nil, action: nil)
    let work = DispatchQueue(label: "work")
    let lock = NSLock()
    var server: Process?, helper: Process?
    var ready = false, quitting = false

    func applicationDidFinishLaunching(_ n: Notification) {
        menu(); build(); NSApp.activate(ignoringOtherApps: true); start()
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ a: NSApplication) -> Bool { false }
    func applicationShouldHandleReopen(_ a: NSApplication, hasVisibleWindows: Bool) -> Bool { window.makeKeyAndOrderFront(nil); if ready { openSite() }; return true }

    func menu() {
        let m = NSMenu(), i = NSMenuItem(), s = NSMenu(); m.addItem(i); i.submenu = s
        s.addItem(withTitle: "About Lecture Miner", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        s.addItem(.separator())
        s.addItem(withTitle: "Open in browser", action: #selector(openSite), keyEquivalent: "o").target = self
        s.addItem(withTitle: "Check this copy…", action: #selector(selfTest), keyEquivalent: "").target = self
        s.addItem(withTitle: "Show log", action: #selector(showLog), keyEquivalent: "").target = self
        s.addItem(.separator())
        s.addItem(withTitle: "Hide Lecture Miner", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        s.addItem(withTitle: "Quit Lecture Miner", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let wi = NSMenuItem(), w = NSMenu(title: "Window"); m.addItem(wi); wi.submenu = w
        w.addItem(withTitle: "Close", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        w.addItem(withTitle: "Minimise", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        NSApp.mainMenu = m
    }
    func build() {
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 480, height: 230), styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
        window.title = "Lecture Miner"; window.isReleasedWhenClosed = false
        status.font = .systemFont(ofSize: 17, weight: .semibold); detail.font = .systemFont(ofSize: 13); detail.textColor = .secondaryLabelColor
        bar.isIndeterminate = true; bar.style = .bar; bar.startAnimation(nil)
        for (b, a) in [(open, #selector(openSite)), (retry, #selector(again)), (log, #selector(showLog))] { b.target = self; b.action = a; b.bezelStyle = .rounded; b.isHidden = true }
        open.keyEquivalent = "\r"
        let row = NSStackView(views: [open, retry, log]); row.spacing = 10
        let v = NSStackView(views: [status, detail, bar, row]); v.orientation = .vertical; v.alignment = .leading; v.spacing = 14; v.edgeInsets = NSEdgeInsets(top: 24, left: 26, bottom: 24, right: 26)
        for l in [status, detail] { l.preferredMaxLayoutWidth = 428 }
        window.contentView = v; bar.widthAnchor.constraint(equalToConstant: 428).isActive = true
        window.setContentSize(NSSize(width: 480, height: 230)); window.center(); window.makeKeyAndOrderFront(nil)
    }
    func show(_ s: String, _ d: String, _ part: Double? = nil) {
        DispatchQueue.main.async { [self] in
            status.stringValue = s; detail.stringValue = d
            if let p = part { bar.isIndeterminate = false; bar.maxValue = 1; bar.doubleValue = p } else { bar.isIndeterminate = true; bar.startAnimation(nil) }
        }
    }
    func buttons(open o: Bool, retry r: Bool, log l: Bool, bar b: Bool) { DispatchQueue.main.async { [self] in open.isHidden = !o; retry.isHidden = !r; log.isHidden = !l; bar.isHidden = !b } }
    func fail(_ why: String) { if quitting { return }; ready = false; note("STOPPED: " + why); show("Lecture Miner could not start", why); buttons(open: false, retry: true, log: true, bar: false); DispatchQueue.main.async { self.window.makeKeyAndOrderFront(nil); NSApp.requestUserAttention(.criticalRequest) } }

    func note(_ s: String) {
        if !FileManager.default.fileExists(atPath: logFile.path) { try? FileManager.default.createDirectory(at: logFile.deletingLastPathComponent(), withIntermediateDirectories: true); FileManager.default.createFile(atPath: logFile.path, contents: nil) }
        if let h = try? FileHandle(forWritingTo: logFile) { h.seekToEndOfFile(); h.write((s + "\n").data(using: .utf8)!); try? h.close() }
    }
    func environment() -> [String: String] {
        var e = ProcessInfo.processInfo.environment
        for k in ["PYTHONPATH", "PYTHONHOME"] { e[k] = nil }
        e["PYTHONDONTWRITEBYTECODE"] = "1"; e["PYTHONUTF8"] = "1"; e["PYTHONUNBUFFERED"] = "1"; e["PYTHONNOUSERSITE"] = "1"; e["LM_NOBROWSER"] = "1"; e["LM_PORT"] = String(port)
        return e
    }
    func process(_ exe: URL, _ args: [String], line: ((String) -> Void)?) throws -> Process {
        let p = Process(), pipe = Pipe(); p.executableURL = exe; p.arguments = args; p.currentDirectoryURL = appDir; p.environment = environment(); p.standardOutput = pipe; p.standardError = pipe; p.standardInput = FileHandle.nullDevice
        var rest = Data()
        pipe.fileHandleForReading.readabilityHandler = { h in
            let d = h.availableData; if d.isEmpty { h.readabilityHandler = nil; return }
            rest.append(d)
            while let i = rest.firstIndex(of: 10) { let s = String(decoding: rest[rest.startIndex..<i], as: UTF8.self); rest = Data(rest[rest.index(after: i)...]); self.note(s); line?(s) }
        }
        try p.run(); return p
    }
    /// Runs a helper to its end and returns its exit code.
    func finish(_ exe: URL, _ args: [String], line: ((String) -> Void)? = nil) throws -> Int32 {
        let p = try process(exe, args, line: line); lock.lock(); helper = p; lock.unlock(); p.waitUntilExit(); lock.lock(); helper = nil; lock.unlock(); return p.terminationStatus
    }

    @objc func again() { start() }
    func start() {
        buttons(open: false, retry: false, log: false, bar: true)
        work.async { [self] in
            do {
                if state() { up(); return }  // already running, for example after this window was forced to quit
                let size = (try? FileManager.default.attributesOfItem(atPath: logFile.path)[.size] as? Int) ?? 0
                if (size ?? 0) > 5_000_000 { try? FileManager.default.removeItem(at: logFile) }
                note("---- \(Date()) Lecture Miner on macOS \(ProcessInfo.processInfo.operatingSystemVersionString)")
                try python(); try engine(); try serve()
            } catch let p as Problem { fail(p.text) } catch { fail(error.localizedDescription) }
        }
    }
    func python() throws {
        let fm = FileManager.default, exe = pyDir.appendingPathComponent("bin/python3.12")
        if fm.isExecutableFile(atPath: exe.path) { return }
        try fm.createDirectory(at: base, withIntermediateDirectories: true)
        let free = (try? base.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey]).volumeAvailableCapacityForImportantUsage) ?? nil
        if let f = free, f < 3_000_000_000 { throw Problem(text: "Lecture Miner needs about 3 GB of free disk space. Make some room, then try again.") }
        let tmp = base.appendingPathComponent("download.tar.gz"), part = base.appendingPathComponent("python.part")
        show("Setting up, step 1 of 2", "Downloading Python. This happens once.", 0)
        do { try Downloader(tmp) { self.show("Setting up, step 1 of 2", "Downloading Python. This happens once.", $0) }.run(pyURL) }
        catch let p as Problem { throw Problem(text: "Python could not be downloaded. Check the internet connection, then try again.\n" + p.text) }
        let sum = SHA256.hash(data: try Data(contentsOf: tmp)).map { String(format: "%02x", $0) }.joined()
        if sum != pySHA { try? fm.removeItem(at: tmp); throw Problem(text: "The Python download did not match its fingerprint, so it was thrown away. Try again.") }
        try? fm.removeItem(at: part); try fm.createDirectory(at: part, withIntermediateDirectories: true)
        if try finish(URL(fileURLWithPath: "/usr/bin/tar"), ["-xzf", tmp.path, "-C", part.path]) != 0 { throw Problem(text: "Python could not be unpacked.") }
        try? fm.removeItem(at: pyDir); try fm.moveItem(at: part.appendingPathComponent("python"), to: pyDir)
        try? fm.removeItem(at: part); try? fm.removeItem(at: tmp)
    }
    func engine() throws {
        show("Getting ready", "")
        let code = try finish(pyDir.appendingPathComponent("bin/python3.12"), ["-B", "setup_and_run.py", "--install-only"]) { l in
            let s = l.trimmingCharacters(in: .whitespaces)
            if s.hasPrefix("First start") { self.show("Setting up, step 2 of 2", "Installing the speech engine, about 300 MB. This happens once and can take a few minutes.") }
            else if s.hasPrefix("Collecting ") { self.show("Setting up, step 2 of 2", "Installing the speech engine, about 300 MB. This happens once and can take a few minutes.\nNow: " + (s.split(separator: " ").dropFirst().first.map { String($0.prefix { $0.isLetter || $0.isNumber || $0 == "-" || $0 == "_" }) } ?? "")) }
            else if s.hasPrefix("Installing collected") { self.show("Setting up, step 2 of 2", "Almost done: putting the parts in place.") }
        }
        if quitting { return }
        if code != 0 { throw Problem(text: "The speech engine could not be installed. Check the internet connection, then try again.") }
    }
    func serve() throws {
        if quitting { return }
        show("Starting", "The page will open in your browser.")
        let p = try process(base.appendingPathComponent("env/bin/python"), ["-B", "-m", "miner.app"], line: nil)
        lock.lock(); server = p; lock.unlock()
        for _ in 0..<240 {
            if state() { _ = ask("api/setup", wait: 60); up(); p.waitUntilExit(); if !quitting { fail("The program stopped (code \(p.terminationStatus)). Your library is safe and unfinished lectures carry on where they left off.") }; return }
            if !p.isRunning { throw Problem(text: "The program closed while starting. Another program may be using its address (port \(port)). The log has the details.") }
            usleep(250_000)
        }
        p.terminate(); throw Problem(text: "The program did not answer in time.")
    }
    func up() { ready = true; show("Lecture Miner is running", "It is open in your browser. Keep this app open while it works. Quit it here when you are done; unfinished lectures carry on next time."); buttons(open: true, retry: false, log: false, bar: false); DispatchQueue.main.async { self.openSite() } }

    /// One short request to the program on this Mac. True if it is Lecture Miner that answered.
    func state(quit: Bool = false) -> Bool { ask(quit ? "api/quit" : "api/state", quit: quit) }
    /// "api/setup" makes the engine look for its chips. That is slow the first time, so it is done before the browser opens on an empty page.
    func ask(_ path: String, quit: Bool = false, wait: Double = 2) -> Bool {
        var r = URLRequest(url: site.appendingPathComponent(path), cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: wait)
        if quit { r.httpMethod = "POST"; r.httpBody = Data("{}".utf8); r.setValue("1", forHTTPHeaderField: "X-Lecture-Miner") }
        let c = URLSessionConfiguration.ephemeral; c.connectionProxyDictionary = [:]
        let s = URLSession(configuration: c), w = DispatchSemaphore(value: 0); var ok = false
        s.dataTask(with: r) { d, x, _ in ok = (x as? HTTPURLResponse)?.statusCode == 200 && (quit || String(decoding: d ?? Data(), as: UTF8.self).contains("\"lecture-miner\"")); w.signal() }.resume()
        _ = w.wait(timeout: .now() + wait + 1); s.invalidateAndCancel(); return ok
    }
    @objc func openSite() { if ready { NSWorkspace.shared.open(site) } }
    @objc func showLog() { note(""); NSWorkspace.shared.open(logFile) }
    @objc func selfTest() {
        let py = base.appendingPathComponent("env/bin/python")
        guard ready, FileManager.default.isExecutableFile(atPath: py.path) else { return }
        detail.stringValue = "Checking this copy. This takes about a minute. Your library is not opened or changed."
        DispatchQueue.global().async { [self] in
            let ok = (try? process(py, ["-B", "selftest.py"], line: nil)).map { p -> Bool in p.waitUntilExit(); return p.terminationStatus == 0 } ?? false
            DispatchQueue.main.async { [self] in
                if ready { detail.stringValue = ok ? "This copy passed its checks." : "This copy failed a check. The result file has the details." }
                NSWorkspace.shared.open(home.appendingPathComponent("Library/Logs/Self-test result.txt"))
            }
        }
    }
    func applicationWillTerminate(_ n: Notification) {
        quitting = true; lock.lock(); let s = server, h = helper; lock.unlock(); h?.terminate()
        if ready { _ = state(quit: true) }
        if let s = s { for _ in 0..<30 where s.isRunning { usleep(100_000) }; if s.isRunning { s.terminate() } }
    }
}

let app = NSApplication.shared
let me = App()
app.delegate = me
app.setActivationPolicy(.regular)
app.run()
