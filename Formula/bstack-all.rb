class BstackAll < Formula
  include Language::Node::Shebang

  desc "Turns corrections you give a coding agent into lessons it keeps"
  homepage "https://github.com/bstack-tools/all-agent-learning-loop"
  url "https://github.com/bstack-tools/all-agent-learning-loop/releases/download/v1.0.0/bstack-all-1.0.0.tgz"
  sha256 "0ed191e12cee55b46d04c6b73783cddd4c28943f05afb2faf4edcafb93bc39a4"
  license "MIT"

  depends_on "node"

  def install
    system "npm", "install", *std_npm_args
    # Use Homebrew's Node, whichever older one comes first on the PATH.
    rewrite_shebang detected_node_shebang, libexec/"lib/node_modules/@bstack/all/dist/standalone.js"
    bin.install_symlink libexec.glob("bin/*")
  end

  def caveats
    <<~EOS
      In each project you want ALL to learn from, run:
        bstack-all init
      Then restart your agent session. In Codex, also type /hooks and trust ALL.
    EOS
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/bstack-all --version")
    system "git", "init", "-q", testpath/"project"
    data = testpath/"data"
    cd testpath/"project" do
      system bin/"bstack-all", "init", "--agents", "manual", "--data", data
      system bin/"bstack-all", "learn", "--text", "You forgot the click handler", "--data", data
      assert_match "candidate", shell_output("#{bin}/bstack-all status --json --data #{data}")
    end
  end
end
