"""Build a private Hermes client from the installed Freefall release, never edit stock."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

STOCK = Path("/Applications/Freefall.app")
CACHE = Path.home() / ".hermes/voice/freefall"
NAME = "Freefall for Hermes.app"
QWEN = Path(__file__).with_name("freefall_qwen.py")
CLIENT_ID = "ai.freefall.hermes"
PACKAGE = """// swift-tools-version: 6.0
import PackageDescription
let lang: [SwiftSetting] = [.swiftLanguageMode(.v5)]
let package = Package(name:"Freefall", platforms:[.macOS(.v14)], targets:[
    .target(name:"FreefallCore", swiftSettings:lang),
    .target(name:"FreefallClient", dependencies:["FreefallCore"], swiftSettings:lang),
    .executableTarget(name:"FreefallApp", dependencies:["FreefallCore","FreefallClient"],
                      swiftSettings:lang)
])
"""


def release_url(version):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Expected a Freefall release")
    return "https://codeload.github.com/walidboulanouar/freefall/tar.gz/refs/tags/v" + version


def once(src, before, after):
    if src.count(before) != 1:
        raise ValueError(f"Freefall changed near {before[:56]}")
    return src.replace(before, after, 1)


def section(src, start, end, replacement):
    if src.count(start) != 1 or src.count(end) != 1:
        raise ValueError(f"Freefall changed near {start}")
    a = src.index(start)
    b = src.index(end, a)
    return src[:a] + replacement + "\n\n    " + src[b:]


def adapt(root):
    """Patch only the managed target. Keep the upstream session and its owner proof."""
    app = root / "FreefallApp"
    # The 15.2 SDK lacks the 15.4 localization overload. Keep Freefall's
    # own per-language bundle lookup on older Command Line Tools.
    names = root / "FreefallClient/ApplicationNames.swift"
    if names.exists() and "localizations: [Locale.Language" in names.read_text():
        text = names.read_text()
        start = text.index('if #available(macOS 15.4, *), tag != "Base" {')
        names.write_text(text[:start] + 'do {' + text[text.index('} else {', start) + 8:])
    path = root / "FreefallClient/BrainProcess.swift"
    s = once(path.read_text(), """p.executableURL = URL(fileURLWithPath: cmd.executable)
        p.arguments = cmd.arguments""", f"""guard cmd.bundled, let resources = Bundle.main.resourceURL else {{
            return .failed("Rebuild Freefall from Hermes.")
        }}
        p.executableURL = URL(fileURLWithPath: {json.dumps(sys.executable)})
        p.arguments = ["-IB", resources.appendingPathComponent("HermesQwen.py").path, host, String(port)]""")
    path.write_text(s)

    path = root / 'FreefallCore/BrainLaunch.swift'
    path.write_text(once(path.read_text(), 'Provider(name: "Local", vendor: "ollama",',
        '''Provider(name: "Hermes Hub", vendor: "openai-compatible", keyAccount: nil,
                 defaultModel: "Qwen/Qwen4-35B-A3B", keyHint: "Managed in Hermes"),
        Provider(name: "Local", vendor: "ollama",'''))
    path = root / 'FreefallCore/Disclosure.swift'
    s = once(path.read_text(), 'guard let company = company(vendor: BrainLaunch.provider',
             '''if provider == "Hermes Hub" { return "Hermes Hub · Qwen 4 (EEEI)" }
        guard let company = company(vendor: BrainLaunch.provider''')
    path.write_text(once(s, 'if raw == unknownSpeechSpec',
        '''if raw == "openai-compatible:Qwen/Qwen4-35B-A3B" { return "Hermes Hub · Qwen 4 (EEEI)" }
        if raw == unknownSpeechSpec'''))

    # The Freefall client receives no raw audio. The Hermes call has its
    # own disclosure and selectable recognition provider.
    text = once(path.read_text(), 'Your voice stays on this Mac.',
                'Hermes handles voice separately.')
    path.write_text(once(text, 'let stays = voiceLocal ? voiceStays : ""', 'let stays = ""'))

    path = app / "AppState.swift"
    s = once(path.read_text(), 'companion.memoryEnabled ? memory.context() : ""', 'linkedMemory')
    s = once(s, '@Published var live = false', r'''@Published var live = false
    @Published var hermesLive = false
    var hermesScope = 0
    var hermesContext = ""
    var hermesApps = [String:[String]]()
    var hermesRequest = 0

    func reportHermes(_ fields: [String:Any]) {
        guard hermesScope != 0 else { return }
        var data = fields
        data["scope"] = hermesScope
        guard var payload = try? JSONSerialization.data(withJSONObject:data) else { return }
        payload.append(10)
        FileHandle.standardOutput.write(payload)
    }

    func workspaceForHermes() -> [String:[String]] {
        guard status == .connected, disclosureAccepted, companion.memoryEnabled else { return [:] }
        if captureMode == .app {
            return ["shared":sharedApp.map { [$0] } ?? []]
        }
        let workspace = NSWorkspace.shared
        let front = workspace.frontmostApplication?.processIdentifier
        let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements],
                                                 kCGNullWindowID) as? [[String:Any]] ?? []
        let visible = Set(windows.compactMap { row -> Int32? in
            guard (row[kCGWindowLayer as String] as? Int) == 0 else { return nil }
            return row[kCGWindowOwnerPID as String] as? Int32
        })
        var result = [String:[String]]()
        for app in workspace.runningApplications where app.activationPolicy == .regular {
            guard let name = app.localizedName, !name.isEmpty, name.count <= 40,
                  app.processIdentifier != ProcessInfo.processInfo.processIdentifier else { continue }
            let id = app.processIdentifier
            let category = id == front ? "front" : visible.contains(id) ? "visible" : "open"
            if result[category, default:[]].count < 8 { result[category, default:[]].append(name) }
        }
        return result
    }

    func refreshHermes(force: Bool = false) {
        guard hermesScope != 0 else { return }
        let apps = workspaceForHermes()
        guard force || apps != hermesApps else { return }
        hermesApps = apps
        sendMemory()
        reportHermes(["event":"workspace", "apps":apps])
    }

    var linkedMemory: String {
        guard companion.memoryEnabled else { return "" }
        let rows = ["front","shared","visible","open"].compactMap { category -> String? in
            guard let names = hermesApps[category], !names.isEmpty,
                  captureMode == .screen || category == "shared" else { return nil }
            return category + ": " + names.joined(separator:", ")
        }
        return [rows.joined(separator:"; "), hermesContext, memory.context()]
            .filter { !$0.isEmpty }.joined(separator:"\n")
    }

    func receiveHermes(_ line: String) {
        if line == "on" || line == "off" { hermesLive = line == "on"; return }
        guard let packet = try? JSONSerialization.jsonObject(with:Data(line.utf8)) as? [String:Any],
              let op = packet["op"] as? String, let scope = packet["scope"] as? Int else { return }
        if op == "focus" {
            if scope != hermesScope {
                if hermesScope != 0 { session?.setMemory("") }
                hermesScope = scope
                hermesContext = ""
                hermesApps = [:]
                hermesRequest = 0
            }
            if scope == 0 { sendMemory() } else { refreshHermes(force:true) }
            return
        }
        guard scope != 0, scope == hermesScope else { return }
        if op == "context", let value = packet["text"] as? String {
            hermesContext = String(value.prefix(720))
            sendMemory()
        }
        guard op == "navigate", let key = packet["id"] as? Int, key > hermesRequest,
              let request = packet["text"] as? String, !request.isEmpty, request.count <= 400 else { return }
        hermesRequest = key
        var result = "offline"
        defer { reportHermes(["event":"receipt","request":key,"status":result]) }
        guard hermesLive, disclosureAccepted, status == .connected, session != nil else { return }
        guard overlay.model.confirm == nil else { result = "review"; return }
        guard checkReadiness(for:.typed) == nil else { result = "permissions"; return }
        refreshHermes()
        let existing = draft
        ask(request)
        draft = existing
        result = "sent"
    }

    func followHermes() {
        Timer.scheduledTimer(withTimeInterval: 2, repeats:true) { [weak self] _ in
            self?.refreshHermes()
        }
        DispatchQueue.global().async { [weak self] in
            while let line = readLine() {
                DispatchQueue.main.async { self?.receiveHermes(line) }
            }
            DispatchQueue.main.async { NSApp.terminate(nil) }
        }
    }''')
    s = once(s, 'if !self.firstLook { self.sendMemory() }',
             'if !self.firstLook { if self.hermesScope == 0 { self.sendMemory() } else { self.refreshHermes(force:true) } }')
    s = section(s, 'func setLive(_ on: Bool)', 'func endLive(notify:', r'''func setLive(_ on: Bool) {
        guard on != hermesLive else { return }
        FileHandle.standardOutput.write(Data((on ? "hermes.on\n" : "hermes.off\n").utf8))
    }''')
    s = section(s, 'func startListening() {', 'func stopListening() {',
                'func startListening() { setLive(true) }')
    # Keep all stock disclosures, including newly reported recipients.
    s = once(s, 'liveProvider: includeLive ? LiveProviders.forApp(liveProvider) : nil,',
             'liveProvider: nil,')
    s = once(s, 'openAIKey: KeychainStore.has(account: "OPENAI_API_KEY"), localBaseURL:',
             'openAIKey: false, localBaseURL:')
    s = once(s, 'voiceLocal: voiceStaysLocal, decider: deciderSpec,',
             'voiceLocal: true, decider: "local",')
    s = section(s, 'let accounts = self.brainAccounts', '/// No session can open',
                '''self.brain.ensure(brainURL: url, providerSpec: "openai-compatible:Qwen/Qwen4-35B-A3B",
                          keys: { [:] }, done: done)
    }''')
    s = section(s, 'brainURL = d.string(forKey: "brainURL")', 'driveConsent = d.bool(forKey: "driveConsent")',
                '''brainURL = "ws://127.0.0.1:8766/v1/session"
        allowedLANBrainHost = nil
        provider = "Hermes Hub"
        model = "Qwen/Qwen4-35B-A3B"''')
    s = once(s, 'autoStartBrain = d.object(forKey: "autoStartBrain") as? Bool ?? true', 'autoStartBrain = true')
    s = once(s, 'var voiceStaysOnThisMac: Bool { voiceStaysLocal && remoteBrain == nil }',
             'var voiceStaysOnThisMac: Bool { true }')
    s = once(s, 'cfg.speakLive = liveVoice', 'cfg.sendsMicrophone = false\n        cfg.speakLive = false')
    s = section(s, 'if Freefall.voiceOutput {\n            cfg.speech = speechSettings',
                'if quietSessions || firstLook {', 'cfg.speech = nil\n        cfg.onDeviceSpeech = nil')
    s = section(s, '// A reconnect keeps Live on,', 's.events.disconnected =', '}')
    if 'mic.start()' in s or '.startLive(' in s:
        raise ValueError("New audio capture path requires review")
    path.write_text(s)

    path = app / 'main.swift'
    s = once(path.read_text(), 'u.start()', '''updateItem.isHidden = true
        state.followHermes()''')
    s = section(s, '// Look for a signed-in Codex CLI up front,',
                '/// Settings > General > Run onboarding again:', '''state.connect()
    }''')
    # Opening an application bundle by hand cannot authorize a managed session.
    s = section(s, 'if let i = argv.firstIndex(of: "--render-onboarding")', 'let delegate = AppDelegate()',
                '''if ProcessInfo.processInfo.environment["HERMES_FREEFALL_LINK"] != "1" {
    exit(1)
} else {''')
    s = once(s, r'b.toolTip = "Freefall: hold \(state.companion.talk.display) to talk. Not sending anything."',
             'b.toolTip = "Freefall for Hermes"')
    s = once(s, 'if !state.onboarded { show("onboarding") } else { openCommandBox() }', 'openCommandBox()')
    path.write_text(s)

    path = app / 'PopoverView.swift'
    s = section(path.read_text(), 'Button { state.listening ? state.stopListening()',
                'TextField("Ask Freefall to do something"', 'Spacer().frame(width: 2)')
    s = once(s, 'talkHint.padding(.horizontal, 14).padding(.top, 6)', '')
    s = section(s, 'var liveToggle: some View {', 'var mode: some View {', '''var liveToggle: some View {
        HStack(spacing: 8) {
            Circle().fill(state.hermesLive ? P.canopy : P.ink3).frame(width: 6, height: 6)
            VStack(alignment: .leading, spacing: 1) {
                Text("Live").font(T.label).foregroundStyle(P.ink)
                Text(state.hermesLive ? "Talk to Hermes · Qwen 4" : "Start Talk to Hermes")
                    .font(T.caption).foregroundStyle(P.ink2)
            }
            Spacer()
            Toggle("", isOn: Binding(get: { state.hermesLive }, set: { state.setLive($0) }))
                .toggleStyle(.switch).controlSize(.small).labelsHidden().accessibilityLabel("Live mode")
        }
    }''')
    path.write_text(s)
    path = app / 'SettingsView.swift'
    s = section(path.read_text(), 'var brainSection: some View {', 'var statusDot: some View {',
                '''var brainSection: some View {
        Section(header: FormHeader("Brain")) {
            LabeledContent("Planner", value: "Qwen 4 · Hermes Hub")
            Text("Update Freefall in Applications. Hermes checks for a new version each time you link.")
        }
    }''')
    s = section(s, 'var models: some View {', 'var safety: some View',
                'var models: some View { Form { brainSection } }')
    s = section(s, 'var voice: some View {', '@ViewBuilder var spokenReplies:',
                '''var voice: some View {
        Form { Text("Choose your microphone, voice and conversation model in Hermes → Settings → Voice.") }
    }''')
    s = section(s, 'startupSection\n            safetySection', 'var safetySection: some View',
                '''safetySection
            brainSection
        }
    }''')
    path.write_text(s)


def run(*args, **kwargs):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, **kwargs)


def verify(bundle):
    run('/usr/bin/codesign', '--verify', '--strict', '--deep', bundle, timeout=25)


def identity(stock):
    contents = stock / 'Contents'
    meta = plistlib.loads((contents/'Info.plist').read_bytes())
    if meta['CFBundleIdentifier'] != 'ai.freefall.app' or meta['CFBundleExecutable'] != 'Freefall':
        raise ValueError('Unexpected Freefall bundle')
    version = meta['CFBundleShortVersionString']
    release_url(version)
    digest = hashlib.sha256(sys.executable.encode())
    for path in (contents/'Info.plist', contents/'MacOS/Freefall', QWEN, Path(__file__)):
        digest.update(path.read_bytes())
    return version, digest.hexdigest()


def unpack(archive, destination):
    total = 0
    with tarfile.open(archive, "r:gz") as source:
        for member in source:
            parts = member.name.split('/')
            if (len(parts) < 5 or parts[1:3] != ["app","Sources"]
                    or parts[3] not in ("FreefallApp","FreefallCore","FreefallClient")
                    or not member.name.endswith('.swift')):
                continue
            total += member.size
            if (not member.isfile() or total > 32 << 20 or '..' in parts
                    or any(not p for p in parts)):
                raise ValueError('Unexpected source file')
            path = destination.joinpath(*parts[3:])
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as f:
                shutil.copyfileobj(source.extractfile(member), f)


def compile_copy(stock, dest, tag):
    verify(stock)
    work = dest.parent
    with urllib.request.urlopen(release_url(tag), timeout=30) as response:
        archive = work/'source.tar.gz'
        with archive.open('wb') as f:
            for chunk in iter(lambda: response.read(65536), b''):
                if f.tell() + len(chunk) > 64 << 20:
                    raise ValueError('Unexpected source size')
                f.write(chunk)
    unpack(archive, work/'Sources')
    adapt(work/'Sources')
    (work/'Package.swift').write_text(PACKAGE)
    run('/usr/bin/swift','build','-c','release','--product','FreefallApp','-j','3',
        cwd=work, timeout=600)
    if identity(stock)[0] != tag:
        raise ValueError("Freefall updated during build")
    run('/usr/bin/ditto', stock, dest, timeout=120)
    contents = dest/'Contents'
    info = contents/'Info.plist'
    meta = plistlib.loads(info.read_bytes())
    meta.update(CFBundleIdentifier=CLIENT_ID, CFBundleDisplayName='Freefall for Hermes',
                CFBundleName='Freefall for Hermes')
    info.write_bytes(plistlib.dumps(meta))
    binary = contents/'MacOS/Freefall'
    binary.unlink()
    shutil.copy2(work/'.build/release/FreefallApp', binary)
    shutil.copy2(QWEN, contents/'Resources/HermesQwen.py')
    (contents/'Resources/Hermes.toml').write_text(
        'provider = "openai-compatible:Qwen/Qwen4-35B-A3B"\n'
        'decider = "local"\nstt = "off"\nreasoning_effort = "none"\n')
    run('/usr/bin/codesign', '--force', '--options', 'runtime', '--sign', '-', dest, timeout=90)


def ensure(stock=STOCK, cache=CACHE):
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (cache/'build.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _ensure(stock, cache)


def _ensure(stock, cache):
    tag, key = identity(stock)
    target, stamp = cache/NAME, cache/'current'
    if target.is_dir() and stamp.is_file() and stamp.read_text() == key:
        try:
            verify(target)
        except subprocess.CalledProcessError:
            pass  # A missing or broken managed bundle needs a fresh build.
        else:
            return target
    with tempfile.TemporaryDirectory(dir=cache) as directory:
        dest = Path(directory)/NAME
        compile_copy(stock, dest, tag)
        verify(dest)
        if identity(stock) != (tag, key):
            raise ValueError("Installed Freefall changed")
        previous = Path(directory)/'previous.app'
        if target.exists():
            target.rename(previous)
        try:
            dest.rename(target)
        except BaseException:
            if previous.exists():
                previous.rename(target)
            raise
        stamp.write_text(key)
    return target
