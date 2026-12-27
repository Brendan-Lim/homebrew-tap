# Brendan-Lim Homebrew tap

Homebrew packages for the [bstack](https://github.com/bstack-tools) tools:

- **[ContextLens](https://github.com/bstack-tools/ContextLens)**, a native Mac app that captures and annotates a window you choose and hands the result to your coding agent.
- **[ALL](https://github.com/bstack-tools/all-agent-learning-loop)**, a command-line tool that turns the corrections you give your coding agent into lessons it keeps.
- **[Baton](https://github.com/bstack-tools/baton)**, a command-line tool that finds the lines in your agent handoffs that are no longer true.

## Install ALL

```sh
brew install Brendan-Lim/tap/bstack-all
```

This works on macOS and Linux. Then run `bstack-all init` in your project and restart your agent session. In Codex, also type `/hooks` and trust ALL.

## Install Baton

```sh
brew install Brendan-Lim/tap/baton
```

This works on macOS and Linux. Run `baton` in a repo to check it, or `baton setup` to have Claude Code and Codex run it by themselves. In Codex, also type `/hooks` and trust Baton.

## Install ContextLens

```sh
brew install --cask Brendan-Lim/tap/contextlens
```

This installs [ContextLens v1.0.0](https://github.com/bstack-tools/ContextLens/releases/tag/v1.0.0) and links `contextlens-cli`. It requires Apple Silicon and macOS 15 or later. The release is unnotarized. If macOS asks for first-launch approval, follow the steps below.

To switch from the preview, quit ContextLens and back up your sessions and exports. Run `brew uninstall --cask contextlens-preview`, then install the stable cask. Both channels use the same app path, CLI link and sessions. Use the [migration guide](https://github.com/bstack-tools/ContextLens/blob/main/docs/homebrew.md) if you installed the app manually.

## Install the ContextLens preview

```sh
brew install --cask Brendan-Lim/tap/contextlens-preview
```

This installs [ContextLens 0.3.1-preview.2](https://github.com/bstack-tools/ContextLens/releases/tag/v0.3.1-preview.2) and links `contextlens-cli`. The cask uses the published release archive and its exact SHA-256, and is install-tested on a GitHub-hosted macOS runner.

**First launch.** Previews are Apple Silicon builds for macOS 14+ that aren't notarized by Apple yet, so macOS asks you to confirm the first time:

1. Open ContextLens from Applications and close the "can't verify" message.
2. Go to **System Settings → Privacy & Security** and click **Open Anyway** ([Apple's guide](https://support.apple.com/en-us/102445)).
3. Allow **Screen Recording** when prompted, then try `contextlens-cli --help`.

Keep macOS security and quarantine enabled, and only authorize a copy from the official release.

**Uninstall.** `brew uninstall --cask contextlens-preview` removes the app and CLI link. Your sessions, settings and exports are kept.

<details>
<summary><strong>For maintainers</strong></summary>

**Before committing** cask or workflow changes:

```sh
python3 scripts/audit-public-files.py --staged   # then again without --staged; add --history in a full clone
python3 scripts/run-gitleaks.py                  # pinned local secret scan
python3 scripts/check-public-links.py            # public Markdown links
python3 scripts/validate.py                      # channel templates and generated casks
python3 -m unittest discover -s scripts/tests -v
```

The read-only Publication Security workflow runs the same checks. See [publication security](https://github.com/bstack-tools/ContextLens/blob/main/docs/publication-security.md). Never force-push or replace release assets automatically.

An incomplete Gitleaks scan exits 2 and reports its stage, a fixed reason category,
and an HTTP status or scanner exit code when available. Signed URLs, exception text,
and raw scanner output stay private; execution failures never count as clean scans.
The wrapper requires the Git history producer to finish and identifies finding paths by SHA-256.

**Formulae** are written by the tool's own release script, such as `node scripts/release.mjs formula /path/to/tap` in the [ALL](https://github.com/bstack-tools/all-agent-learning-loop/blob/main/docs/releasing.md) repository. It checks the published file and its SHA-256 first. CI then styles, audits, installs, tests and uninstalls every formula on disposable macOS and Linux machines.

**Preview casks** are generated from the main repository with `python3 scripts/preview-release.py update-tap VERSION /path/to/tap`. Push candidates to `preview/**` to run style, online audit, fetch and disposable install/uninstall checks before promoting to `main`. The cask downloads the release's browser URL, not the REST asset API, whose anonymous limit (60 requests an hour per IP) made installs fail with HTTP 403 on shared networks. Because that URL names a GitHub prerelease, `audit_exceptions/github_prerelease_allowlist.json` lets `brew audit --online` accept `contextlens-preview`.

**Stable casks** are generated with the main repository's `scripts/update-homebrew.py VERSION /path/to/this/tap`. Add `--unnotarized-official` for the ad-hoc channel after the [release acceptance procedure](https://github.com/bstack-tools/ContextLens/blob/main/docs/release-acceptance/README.md). For the notarized channel, set `CONTEXTLENS_TEAM_ID` first. The updater verifies checksums, signatures and provenance. Use a `release/**` branch to test the exact generated cask before merging. The stable CI job checks style, the public ZIP, a clean install, preview-to-stable migration and uninstall on disposable Macs. On `main` that job tests the public tap.

Full details: [preview releases](https://github.com/bstack-tools/ContextLens/blob/main/docs/preview-releases.md)

</details>
