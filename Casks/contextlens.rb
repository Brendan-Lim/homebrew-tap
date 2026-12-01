cask "contextlens" do
  version "1.0.0"
  sha256 "6387462fffacfba0554d6e7f3cea3ed54516edacb9c0b546ee7d0ea95520d913"

  url "https://github.com/bstack-tools/ContextLens/releases/download/v#{version}/ContextLens-#{version}-arm64.zip"
  name "ContextLens"
  desc "Capture and annotate window states for coding agents"
  homepage "https://github.com/bstack-tools/ContextLens"

  conflicts_with cask: "contextlens-preview"
  depends_on arch: :arm64
  depends_on macos: :sequoia
  container type: :zip

  app "ContextLens.app"
  binary "#{appdir}/ContextLens.app/Contents/MacOS/contextlens-cli"

  caveats <<~EOS
    Unnotarized official project release: ad-hoc signed, without Developer ID or Apple notarization.
    Apple has not verified this app. Verify the release origin and SHA-256 before authorizing.
    If blocked, choose Open Anyway in System Settings > Privacy & Security after trying to open it.
    Keep macOS security enabled. Managed Macs may prohibit authorization.
    The CLI may require separate authorization.
    https://support.apple.com/en-us/102445
  EOS
end
