class Baton < Formula
  include Language::Node::Shebang

  desc "Finds the claims in agent handoffs that are no longer true"
  homepage "https://github.com/bstack-tools/baton"
  url "https://github.com/bstack-tools/baton/releases/download/v0.1.0/bstack-baton-0.1.0.tgz"
  sha256 "97ec70c9f4fd8a25a4b86c2eaaff26e2c0fd93a4395029f18d62d19e5b8099b7"
  license "MIT"

  depends_on "node"

  def install
    system "npm", "install", *std_npm_args
    # Use Homebrew's Node, whichever older one comes first on the PATH.
    rewrite_shebang detected_node_shebang, libexec/"lib/node_modules/@bstack/baton/dist/cli.js"
    bin.install_symlink libexec.glob("bin/*")
  end

  def caveats
    <<~EOS
      To have Claude Code and Codex run Baton by themselves:
        baton setup
      In Codex, also type /hooks and trust Baton.
    EOS
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/baton --version")
    system "git", "init", "-q", testpath
    (testpath/"HANDOFF.md").write "Run `npm run lint` first.\n"
    (testpath/"package.json").write "{\"scripts\":{}}"
    assert_match "script.missing", shell_output("#{bin}/baton --offline #{testpath}", 1)
  end
end
