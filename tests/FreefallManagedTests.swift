// Compiled only in a disposable copy of the managed client. No capture, task or drive.
let scratch = URL(fileURLWithPath: CommandLine.arguments[1])
let probeURL = CommandLine.arguments[2]
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let store = UserDefaults(suiteName: "local.hermes.tests." + UUID().uuidString)!
HistoryStore.enabled = false
let state = AppState(store:store, memory:MemoryStore(directory:scratch))
state.quietSessions = true
state.mode = .dryRun
state.brain.logURL = scratch.appendingPathComponent("brain.log")
state.hermesApps = ["front":["Example"],"open":["Other"]]
state.hermesContext = "Current work"
precondition(state.memoryContext.contains("Current work") && state.memoryContext.contains("Example"))
state.captureMode = .app
precondition(!state.memoryContext.contains("Other"))
state.captureMode = .screen
state.companion.memoryEnabled = false
precondition(state.memoryContext.isEmpty)
state.companion.memoryEnabled = true
state.receiveHermes(#"{"op":"context","scope":2,"text":"stale"}"#)
precondition(state.hermesContext == "Current work")
state.hermesApps = [:]
state.hermesContext = ""
state.followHermes()
var keep: ClientSession?
var held: NSWindow?
func finishCheck(_ code: Int32) {
    keep?.close()
    state.brain.stop()
    exit(code)
}
DispatchQueue.main.asyncAfter(deadline:.now()+45) { finishCheck(10) }
DispatchQueue.main.async {
    precondition(!state.disclosureAccepted)
    precondition(state.shownRecipients.contains("Hermes Hub · Qwen 4 (EEEI)"))
    state.ensureBrain(probeURL) { outcome in
        guard outcome == .started, let url=URL(string:probeURL),
              let own=state.brain.ownerConnection(for:url) else { finishCheck(11);return }
        var config=AppState.withoutCapture(SessionConfig(),drawOnScreen:false)
        config.brainURL=own.url
        config.ownerToken=own.token
        config.sendsMicrophone=false
        config.mode = .dryRun
        let session=ClientSession(config:config)
        keep=session
        session.events.connected = { info in
            guard info.provider == "openai-compatible:Qwen/Qwen4-35B-A3B", info.decider == "local",
                  info.stt == "off", !state.live, state.hermesLive else { finishCheck(12);return }
            state.status = .connected
            let w=SelfTest.window(PopoverView(state:state))
            held=w
            DispatchQueue.main.asyncAfter(deadline:.now()+0.5) {
                SelfTest.png(w,to:scratch.appendingPathComponent("connected.png"))
                state.setLive(false)
                DispatchQueue.main.asyncAfter(deadline:.now()+1.5) {
                    guard !state.hermesLive && !state.live && !state.listening else { finishCheck(13);return }
                    state.setLive(true)
                    DispatchQueue.main.asyncAfter(deadline:.now()+1.0) {
                        finishCheck(state.hermesLive && !state.live && !state.listening ? 0 : 14)
                    }
                }
            }
        }
        session.start()
    }
}
app.run()
