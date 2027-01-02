// Append to the panel types with tests/run_freefall_panel.sh. In-memory only.
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let test = Companion()
let output = FileHandle.standardError
var events = [[String:Any]]()
test.emit = { events.append($0) }
test.window.contentView = test.board
test.build()
func send(_ data: [String:Any]) { test.apply(data) }
func draw(_ name: String) {
    guard let folder = ProcessInfo.processInfo.environment["PANEL_ARTIFACTS"] else { return }
    test.board.layoutSubtreeIfNeeded()
    let r = test.board.bounds
    let bitmap = test.board.bitmapImageRepForCachingDisplay(in: r)!
    test.board.cacheDisplay(in: r, to: bitmap)
    let url = URL(fileURLWithPath: folder).appendingPathComponent(name+".png")
    try! bitmap.representation(using: .png, properties: [:])!.write(to: url)
}
send(["op":"focus", "scope":1, "label":"Atlas"])
precondition(!test.visible)
precondition(test.board.subviews.compactMap { $0 as? NSTextField }.allSatisfy { !$0.isEditable })
send(["op":"activity", "scope":1, "offline":false])
precondition(!test.visible)
send(["state":"Speaking","text":"The 8:10 gets you an extra hour.","id":15])
test.interrupt()
precondition(events.last?["event"] as? String == "interrupt" && events.last?["id"] as? Int == 15)
send(["state":"Speaking","text":"The 8:10 gets you an extra hour.","id":16])
draw("speaking")
precondition(test.visible)
test.endVoice()
precondition(events.last?["event"] as? String == "endVoice" && events.last?["id"] as? Int == 16)
send(["state":"Hidden","id":17])
precondition(!test.visible)
send(["op":"focus","scope":2,"label":"Garden"])
send(["op":"step","scope":1,"status":"ready","enabled":true])
precondition(!test.enabled)
send(["op":"step","scope":2,"status":"ready","enabled":true])
precondition(test.enabled && !test.visible)
let clip = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 480, pixelsHigh: 320, bitsPerSample: 8, samplesPerPixel: 3, hasAlpha: false, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
for y in 0..<320 {
    for x in 0..<480 {
        let offset = y*clip.bytesPerRow+x*3
        let color: UInt8 = x<60 || y%32<12 || x>430 ? 252 : 184
        for channel in 0..<3 { clip.bitmapData![offset+channel] = color }
    }
}
let jpeg = clip.representation(using:.jpeg, properties:[:])!.base64EncodedString()
send(["op":"step","scope":2,"status":"pending","enabled":true])
send(["op":"review","scope":2,"mode":"background","nonce":"one","direction":"down","preview":jpeg])
precondition(test.review == "one")
draw("review")
test.reject()
precondition(events.last?["approved"] as? Bool == false && events.last?["nonce"] as? String == "one")
send(["op":"recheck","scope":2,"nonce":"two"])
precondition(events.last?["approved"] as? Bool == false && events.last?["nonce"] as? String == "two")
send(["op":"reset"])
precondition(!test.visible && test.scope == 0)
print("Panel passed: unobtrusive link, no extra composer, targeted interruption, scoped review, rejection and reset.")

let managedPath = Companion.managedApp.path
func readiness(_ path: String, _ accessibility: Bool, version: Int = 1) -> Data {
    try! JSONSerialization.data(withJSONObject: [
        "app_path":path, "accessibility":accessibility, "version":version
    ])
}
let help = Companion.accessibilityHelp(readiness(managedPath, false))
precondition(help.contains("Freefall for Hermes") && help.contains("Privacy") &&
             help.contains("Open") && help.contains("Accessibility"))
precondition(Companion.accessibilityHelp(readiness("/Applications/Freefall.app", false)).isEmpty)
precondition(Companion.accessibilityHelp(readiness(managedPath, true)).isEmpty)
precondition(Companion.accessibilityHelp(readiness(managedPath, false, version:2)).isEmpty)
precondition(Companion.accessibilityHelp(Data("{}".utf8)).isEmpty)
print("Permission guidance passed for managed, stock, granted, unknown and incomplete reports.")
