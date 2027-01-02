import AppKit

// No audio client, model credentials or input injection. All events return on
// this process's pipe. Freefall owns its capture, modes and command executor.
final class Board: NSVisualEffectView {
    override var isFlipped: Bool { true }
}

final class FloatingWindow: NSPanel {
    override var canBecomeKey: Bool { true }
}

func label(_ value: String, _ size: CGFloat, _ weight: NSFont.Weight = .regular,
           _ secondary: Bool = false) -> NSTextField {
    let field = NSTextField(labelWithString: value)
    field.font = .systemFont(ofSize: size, weight: weight)
    field.textColor = secondary ? .secondaryLabelColor : .labelColor
    field.lineBreakMode = .byTruncatingTail
    return field
}

func tool(_ image: String, _ help: String, _ action: Selector) -> NSButton {
    let button = NSButton(image: NSImage(systemSymbolName: image, accessibilityDescription: help)!,
                          target: nil, action: action)
    button.isBordered = false
    button.imagePosition = .imageOnly
    button.contentTintColor = .secondaryLabelColor
    button.toolTip = help
    button.setAccessibilityLabel(help)
    return button
}

func button(_ name: String, _ action: Selector) -> NSButton {
    let button = NSButton(title: name, target: nil, action: action)
    button.bezelStyle = .rounded
    button.controlSize = .regular
    return button
}

func post(_ body: [String:Any]) {
    guard let json = try? JSONSerialization.data(withJSONObject: body) else { return }
    FileHandle.standardOutput.write(json + Data([10]))
}

final class Companion: NSObject, NSWindowDelegate {
    let window = FloatingWindow(contentRect: NSRect(x: 0, y: 0, width: 360, height: 210),
                                styleMask: [.titled, .nonactivatingPanel, .fullSizeContentView],
                                backing: .buffered, defer: false)
    let board = Board()
    let symbol = NSImageView()
    let title = label("Freefall", 14, .semibold)
    let project = label("", 12, .regular, true)
    let speech = label("", 12, .medium)
    let caption = label("", 13)
    let cut = button("Interrupt", #selector(interrupt))
    let end = tool("phone.down.fill", "End voice only", #selector(endVoice))
    let emergency = button("Stop", #selector(stop))
    let picture = NSImageView()
    let marker = NSImageView()
    let permission = label("", 14, .semibold)
    let detail = label("", 12, .regular, true)
    let cancel = button("Cancel", #selector(reject))
    let grant = button("Allow once", #selector(approve))

    var scope = 0
    var emit: ([String:Any]) -> Void = post
    private var serial = 0
    private var captionID = 0
    private var busy = false
    private(set) var enabled = false
    private var voice = false
    var visible: Bool { review != nil || voice || busy }
    private var ended = false
    private var owned: Process?
    private var control: FileHandle?
    private var lastLive: Bool?
    private var options: [String:Any]?
    private var layout = [String]()
    private var anchor: String?
    private var expires: TimeInterval = 0
    private var approved = false
    private(set) var review: String?

    var displays: [String] {
        NSScreen.screens.map {
            let f = $0.frame
            let screen = $0.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] ?? 0
            return "\($0.localizedName) · \(Int(f.width)) × \(Int(f.height)) · \(screen) · \(f.origin)"
        }
    }

    func build() {
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.isFloatingPanel = true
        window.isMovableByWindowBackground = true
        window.isReleasedWhenClosed = false
        window.hidesOnDeactivate = false
        window.sharingType = .none
        window.delegate = self
        window.title = "Freefall and Hermes"
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        window.contentView = board
        board.blendingMode = .behindWindow
        board.material = .popover
        board.state = .active
        symbol.image = NSImage(systemSymbolName: "display", accessibilityDescription: nil)
        symbol.contentTintColor = .controlAccentColor
        caption.cell?.wraps = true
        caption.cell?.isScrollable = false
        caption.maximumNumberOfLines = 3
        detail.cell?.wraps = true
        detail.maximumNumberOfLines = 2
        grant.bezelColor = .controlAccentColor
        grant.toolTip = "Allow one scroll at the marked point"
        emergency.contentTintColor = .systemRed
        emergency.toolTip = "Stop this step and turn off scroll previews"
        end.contentTintColor = .systemRed
        cancel.keyEquivalent = "\u{1b}"
        picture.imageScaling = .scaleProportionallyUpOrDown
        picture.wantsLayer = true
        picture.layer?.cornerRadius = 8
        picture.layer?.masksToBounds = true
        marker.image = NSImage(systemSymbolName: "scope", accessibilityDescription: "Scroll target")
        marker.contentTintColor = .systemRed
        let views: [NSView] = [symbol, title, project, speech, caption, cut, end,
            emergency, picture, marker, permission, detail, cancel, grant]
        for view in views {
            board.addSubview(view)
            (view as? NSButton)?.target = self
        }
        let visible = NSScreen.main?.visibleFrame ?? window.frame
        window.setFrameTopLeftPoint(NSPoint(x: visible.maxX-378, y: visible.maxY-24))
        draw()
    }


    func draw() {
        guard visible else { window.orderOut(nil); return }
        var shown = Set<ObjectIdentifier>()
        func at(_ view: NSView, _ x: CGFloat, _ y: CGFloat, _ width: CGFloat, _ height: CGFloat) {
            shown.insert(ObjectIdentifier(view))
            view.isHidden = false
            view.frame = NSRect(x: x, y: y, width: width, height: height)
        }
        let height: CGFloat
        at(symbol, 15, 13, 18, 18)
        if review != nil {
            height = 332
            at(permission, 39, 13, 300, 19)
            at(detail, 15, 40, 332, 34)
            at(picture, 15, 78, 330, 195)
            at(marker, 167, 162, 26, 26)
            at(cancel, 125, 287, 100, 32)
            at(grant, 224, 287, 125, 32)
        } else if busy {
            height = 46
            title.stringValue = "Checking Freefall…"
            at(title, 40, 13, 200, 20)
            at(emergency, 250, 7, 101, 32)
        } else {
            let hasCaption = !caption.stringValue.isEmpty
            let speaking = speech.stringValue == "Speaking"
            let fit = caption.cell!.cellSize(forBounds: NSRect(x: 0, y: 0, width: 332, height: 300))
            height = hasCaption ? min(107, 58 + ceil(fit.height)) : 46
            symbol.image = NSImage(systemSymbolName: speaking ? "waveform" : "mic", accessibilityDescription: nil)
            at(speech, 40, 14, 100, 18)
            at(project, 143, 14, speaking ? 66 : 160, 18)
            if speaking { at(cut, 213, 7, 96, 31) }
            at(end, 315, 9, 30, 28)
            if hasCaption { at(caption, 14, 41, 332, height-51) }
        }
        if busy || review != nil {
            symbol.image = NSImage(systemSymbolName: "display", accessibilityDescription: nil)
        }
        for view in board.subviews where !shown.contains(ObjectIdentifier(view)) { view.isHidden = true }
        let old = window.frame
        var rect = NSRect(x: old.minX, y: old.maxY-height, width: 360, height: height)
        if let screen = window.screen ?? NSScreen.main {
            let edge = screen.visibleFrame.insetBy(dx: 6, dy: 6)
            rect.origin.x = max(edge.minX, min(rect.minX, edge.maxX-rect.width))
            rect.origin.y = max(edge.minY, min(rect.minY, edge.maxY-rect.height))
        }
        if rect != old { window.setFrame(rect, display: true) }
        if !window.isVisible && owned != nil { window.orderFrontRegardless() }
    }

    private func send(_ event: String, _ fields: [String:Any] = [:], id: Int? = nil) {
        guard !ended else { return }
        serial += 1
        var body = fields
        body["scope"] = scope
        body["id"] = id ?? serial
        body["event"] = event
        emit(body)
    }

    @objc func interrupt() {
        guard speech.stringValue == "Speaking", captionID > 0 else { return }
        send("interrupt", id: captionID)
        cut.isEnabled = false
    }
    @objc func endVoice() {
        guard voice, captionID > 0 else { return }
        send("endVoice", id: captionID)
    }
    @objc func stop() {
        clearReview()
        enabled = false
        send("emergency")
        draw()
    }

    // No screen capture. Compare session, display map, foreground PID and window
    // identity. Freefall and the helper check the frame again after approval.
    private func target() -> String? {
        guard layout == displays, owned?.isRunning != false,
              let login = CGSessionCopyCurrentDictionary() as? [String:Any],
              login["CGSSessionScreenIsLocked"] as? Bool != true,
              login["kCGSSessionOnConsoleKey"] as? Bool == true,
              let pid = NSWorkspace.shared.frontmostApplication?.processIdentifier,
              pid != ProcessInfo.processInfo.processIdentifier,
              let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly,.excludeDesktopElements],
                                                         kCGNullWindowID) as? [[String:Any]],
              let front = windows.first(where: { row in
                  row[kCGWindowOwnerPID as String] as? Int32 == pid &&
                  row[kCGWindowLayer as String] as? Int == 0
              }),
              let number = front[kCGWindowNumber as String] as? Int,
              let bounds = front[kCGWindowBounds as String] as? [String:NSNumber] else { return nil }
        return "\(pid):\(number):\(bounds.sorted(by: { $0.key < $1.key }))"
    }

    private func clearReview() {
        picture.image = nil
        review = nil
        approved = false
        anchor = nil
    }

    @objc func reject() {
        guard let token = review else { return }
        clearReview()
        send("decision", ["nonce":token, "approved":false])
        draw()
    }

    private var stillHere: Bool {
        anchor != nil && anchor == target() && ProcessInfo.processInfo.systemUptime < expires
    }

    @objc func approve() {
        guard let token = review else { return }
        guard enabled, busy, stillHere else { reject(); return }
        picture.image = nil
        review = nil
        approved = true
        draw()
        send("decision", ["nonce":token, "approved":true])
    }

    private func reset() {
        clearReview()
        scope = 0
        project.stringValue = ""
        speech.stringValue = ""
        caption.stringValue = ""
        captionID = 0
        busy = false
        voice = false
    }

    private func forward(_ packet: [String:Any]) {
        guard let control, var bytes = try? JSONSerialization.data(withJSONObject:packet) else { return }
        bytes.append(10)
        do { try control.write(contentsOf:bytes) } catch { finish("lost") }
    }

    func apply(_ message: [String:Any]) {
        guard !ended else { return }
        if message["op"] as? String == "launch" {
            launch()
            return
        }
        if let live = message["live"] as? Bool, live != lastLive, let control {
            do {
                try control.write(contentsOf: Data((live ? "on\n" : "off\n").utf8))
                lastLive = live
            } catch { finish("lost"); return }
        }
        let text = message["text"] as? String ?? ""
        if let state = message["state"] as? String, let id = message["id"] as? Int {
            voice = state != "Hidden"
            speech.stringValue = voice ? state : ""
            caption.stringValue = state == "Hidden" ? "" : text
            captionID = id
            cut.isEnabled = true
            draw()
            return
        }
        guard let op = message["op"] as? String else { return }
        if op == "reset" { reset(); forward(["op":"focus","scope":0]); draw(); return }
        guard let key = message["scope"] as? Int, key > 0 else { return }
        if op == "focus" {
            reset()
            scope = key
            forward(["op":"focus","scope":key])
            project.stringValue = message["label"] as? String ?? "Hermes"
            project.toolTip = project.stringValue
            draw()
            return
        }
        guard scope == key else { return }
        switch op {
        case "navigate", "context":
            guard !busy || op == "context" else {
                send("receipt", ["request":message["id"] as? Int ?? 0,"status":"review"])
                return
            }
            forward(message)
        case "step":
            let status = message["status"] as? String ?? "off"
            enabled = message["enabled"] as? Bool == true
            busy = status == "pending"
            clearReview()
            if busy { anchor = target() }
        case "review":
            guard let nonce = message["nonce"] as? String else { return }
            guard busy, enabled, let direction = message["direction"] as? String,
                  ["up","down"].contains(direction), let mode = message["mode"] as? String,
                  let preview = message["preview"] as? String,
                  let data = Data(base64Encoded: preview), let image = NSImage(data: data) else {
                send("decision", ["nonce":nonce, "approved":false])
                return
            }
            review = nonce
            expires = ProcessInfo.processInfo.systemUptime + 30
            permission.stringValue = "Scroll \(direction) once?"
            detail.stringValue = mode == "dry-run" ? "Practice only. No input will be sent." :
                "\(mode.capitalized) mode · Scroll at the marked point."
            picture.image = image
            grant.isEnabled = stillHere
            if !grant.isEnabled { detail.stringValue = "The target changed. Cancel and request a fresh preview." }
        case "recheck":
            guard let nonce = message["nonce"] as? String else { return }
            let valid = approved && busy && enabled && stillHere
            clearReview()
            send("decision", ["nonce":nonce, "approved":valid])
        default: return
        }
        draw()
    }


    static let managedApp = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent(".hermes/voice/freefall/Freefall for Hermes.app")

    // The last report can explain setup, never authorize a session or an action.
    static func accessibilityHelp(_ data: Data) -> String {
        struct Report: Decodable {
            let version: Int
            let app_path: String
            let accessibility: Bool
        }
        guard let last = try? JSONDecoder().decode(Report.self, from: data),
              last.version == 1, last.app_path == managedApp.path, !last.accessibility else { return "" }
        return "Freefall for Hermes couldn’t verify Accessibility last time. After Start, open its Settings → Privacy → Permissions and click Open beside Accessibility."
    }

    func run() {
        layout = displays
        guard !anotherClient else { finish("error"); return }
        let alert = NSAlert()
        let auto = NSButton(checkboxWithTitle: "Suggest a next step when a task needs input",
                            target: nil, action: nil)
        let actions = NSButton(checkboxWithTitle: "Allow local previews for individual scrolls",
                               target: nil, action: nil)
        let stack = NSStackView(views: [auto, actions])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 8
        stack.frame.size = stack.fittingSize
        alert.accessoryView = stack
        alert.messageText = "Start Freefall with Talk to Hermes?"
        let screens = NSScreen.screens.map { $0.localizedName }.joined(separator: ", ")
        alert.informativeText = """
        Hermes uses your mic. Spoken desktop requests go to Freefall in its selected mode. Freefall can share your desktop (\(screens)) with Qwen 4 through Hermes Hub. With memory on, it uses open app names and recent messages from this chat. Your talker can see the app names.

        Each scroll needs a separate approval. Disconnecting quits Freefall and keeps your call open.
        """
        let report = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/Freefall/readiness.json")
        if let data = try? Data(contentsOf: report) {
            let help = Self.accessibilityHelp(data)
            if !help.isEmpty { alert.informativeText += "\n\n" + help }
        }
        alert.addButton(withTitle: "Cancel")
        alert.addButton(withTitle: "Start")
        NSApp.activate(ignoringOtherApps: true)
        guard alert.runModal() == .alertSecondButtonReturn, !ended, layout == displays else {
            finish("cancel")
            return
        }
        options = ["auto":auto.state == .on, "previews":actions.state == .on]
        send("prepare")
    }

    private var anotherClient: Bool {
        NSWorkspace.shared.runningApplications.contains {
            $0.bundleIdentifier == "ai.freefall.app" || $0.bundleIdentifier == "ai.freefall.hermes"
        }
    }

    private func launch() {
        guard var fields = options, owned == nil, !anotherClient, layout == displays else {
            finish("error")
            return
        }
        options = nil
        let child = Process()
        child.executableURL = Self.managedApp.appendingPathComponent("Contents/MacOS/Freefall")
        let commands = Pipe(), events = Pipe()
        child.environment = ProcessInfo.processInfo.environment.merging(["HERMES_FREEFALL_LINK":"1"]) { _, new in new }
        child.standardInput = commands
        child.standardOutput = events
        child.standardError = FileHandle.nullDevice
        do { try child.run() } catch { finish("error"); return }
        owned = child
        control = commands.fileHandleForWriting
        Task { @MainActor [weak self] in
            do {
                for try await line in events.fileHandleForReading.bytes.lines {
                    if line == "hermes.on" || line == "hermes.off" {
                        self?.send("live", ["on":line == "hermes.on"])
                    } else if let packet = try? JSONSerialization.jsonObject(with:Data(line.utf8)) as? [String:Any],
                              let self, let key = packet["scope"] as? Int, key == self.scope,
                              let kind = packet["event"] as? String, ["workspace","receipt"].contains(kind) {
                        self.send(kind,packet)
                    }
                }
            } catch { self?.finish("lost") }
        }
        build()
        fields["pid"] = child.processIdentifier
        send("launched", fields)
        Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { [self] _ in
            if displays != layout || owned?.isRunning == false {
                finish("lost")
            } else if review != nil && !stillHere {
                grant.isEnabled = false
                detail.stringValue = "The target changed. Cancel and request a fresh preview."
            }
        }
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        if review != nil { reject() }
        else if busy { stop() }
        else { endVoice() }
        return false
    }

    func finish(_ event: String? = nil) {
        guard !ended else { return }
        if let event { send(event) }
        ended = true
        window.orderOut(nil)
        if NSApp.modalWindow != nil { NSApp.abortModal() }
        try? control?.close()
        if let child = owned, child.isRunning {
            NSRunningApplication(processIdentifier: child.processIdentifier)?.terminate()
        }
        NSApp.terminate(nil)
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let companion = Companion()
DispatchQueue.global().async {
    while let line = readLine() {
        guard let data = try? JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String:Any] else { break }
        DispatchQueue.main.async { companion.apply(data) }
    }
    DispatchQueue.main.async { companion.finish() }
}
DispatchQueue.main.async { companion.run() }
app.run()
