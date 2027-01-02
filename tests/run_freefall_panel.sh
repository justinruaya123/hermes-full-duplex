#!/bin/sh
set -eu
folder=$(mktemp -d)
trap 'rm -f "$folder/main.swift" "$folder/test"; rmdir "$folder"' EXIT
sed '/^let app = NSApplication.shared/,$d' integrations/FreefallPanel.swift > "$folder/main.swift"
cat tests/FreefallPanelTests.swift >> "$folder/main.swift"
swiftc -swift-version 5 "$folder/main.swift" -o "$folder/test"
"$folder/test"
