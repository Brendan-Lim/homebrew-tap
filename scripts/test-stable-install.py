#!/usr/bin/env python3
"""Exercise the stable cask on a disposable GitHub-hosted Apple Silicon Mac."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import tempfile

assert os.environ.get('GITHUB_ACTIONS') == 'true'
assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted', 'Disposable hosted runner only'


def run(*args, check=True):
    result = subprocess.run([str(arg) for arg in args], text=True, capture_output=True, timeout=180)
    if check and result.returncode:
        print(result.stdout, end='')
        print(result.stderr, end='')
        result.check_returncode()
    return result


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(directory):
    return {path.relative_to(directory).as_posix(): digest(path)
            for path in directory.rglob('*') if path.is_file()}


assert run('uname', '-m').stdout.strip() == 'arm64'
stable = 'Brendan-Lim/tap/contextlens'
preview = 'Brendan-Lim/tap/contextlens-preview'
app = Path('/Applications/ContextLens.app')
prefix = Path(run('brew', '--prefix').stdout.strip())
caskroom = Path(run('brew', '--caskroom').stdout.strip())
cli = prefix / 'bin/contextlens-cli'
root = Path(__file__).resolve().parents[1]


def assert_uninstalled():
    assert not app.exists() and not app.is_symlink(), 'ContextLens app already exists'
    assert not cli.exists() and not cli.is_symlink(), 'ContextLens CLI already exists'
    for name in ('contextlens', 'contextlens-preview'):
        assert not (caskroom / name).exists(), f'{name} Caskroom already exists'


def installed_version():
    return plistlib.loads((app / 'Contents/Info.plist').read_bytes())['CFBundleShortVersionString']


def require_conflict(token, installed):
    result = run('brew', 'install', '--cask', token, check=False)
    text = result.stdout + result.stderr
    assert result.returncode and 'conflict' in text.lower() and 'contextlens' in text.lower(), text
    assert installed_version() == installed and cli.resolve() == app / 'Contents/MacOS/contextlens-cli'


assert_uninstalled()
text = (root / 'Casks/contextlens.rb').read_text()
version = re.search(r'^  version "(\d+\.\d+\.\d+)"$', text, re.M)[1]
checksum = re.search(r'^  sha256 "([0-9a-f]{64})"$', text, re.M)[1]
run('brew', 'fetch', '--cask', stable)
archive = Path(run('brew', '--cache', '--cask', stable).stdout.strip())
assert digest(archive) == checksum, 'Fetched ZIP differs from the pinned public asset'

with tempfile.TemporaryDirectory(prefix='contextlens-cask-') as temporary:
    unpacked = Path(temporary)
    run('ditto', '-x', '-k', archive, unpacked)
    expected = inventory(unpacked / 'ContextLens.app')
    info = plistlib.loads((unpacked / 'ContextLens.app/Contents/Info.plist').read_bytes())
    assert info['CFBundleIdentifier'] == 'dev.contextlens.app'
    assert info['CFBundleShortVersionString'] == version
    assert info['LSMinimumSystemVersion'] == '15.0'


def verify_stable_install():
    assert installed_version() == version
    assert cli.is_symlink() and cli.resolve() == app / 'Contents/MacOS/contextlens-cli'
    assert inventory(app) == expected, 'Installed app files differ from the fetched ZIP'
    run('codesign', '--verify', '--deep', '--strict', app)
    assert run('xattr', '-p', 'com.apple.quarantine', app).stdout.strip()
    help_text = run(cli, '--help').stdout
    assert all(name in help_text for name in ('demo', 'export', 'validate')), help_text


app.mkdir()
marker = app / 'foreign-installation-marker'
marker.write_text('preserve this existing app')
try:
    conflict = run('brew', 'install', '--cask', stable, check=False)
    assert conflict.returncode and 'already an App' in conflict.stdout + conflict.stderr
    assert inventory(app) == {marker.name: digest(marker)}
finally:
    marker.unlink()
    app.rmdir()
assert_uninstalled()

run('brew', 'install', '--cask', stable)
verify_stable_install()
require_conflict(preview, version)
run('brew', 'uninstall', '--cask', stable)
assert_uninstalled()

run('brew', 'install', '--cask', preview)
preview_version = installed_version()
require_conflict(stable, preview_version)
session = Path.home() / 'Library/Application Support/ContextLens/Sessions/stable-cask-migration-fixture'
assert not session.exists(), 'Refusing to overwrite a session'
with tempfile.TemporaryDirectory(prefix='contextlens-cask-export-') as temporary:
    exported = Path(temporary) / 'hand-off'
    run(cli, 'demo', session)
    run(cli, 'export', session, exported)
    original_session = inventory(session)
    original_export = inventory(exported)
    assert 'session.json' in original_session and 'context.md' in original_export

    run('brew', 'uninstall', '--cask', preview)
    assert_uninstalled()
    run('brew', 'install', '--cask', stable)
    verify_stable_install()
    run(cli, 'validate', session)
    assert inventory(session) == original_session and inventory(exported) == original_export

    run('brew', 'uninstall', '--cask', stable)
    assert_uninstalled()
    assert inventory(session) == original_session and inventory(exported) == original_export

report = dict(version=version, build=info['CFBundleVersion'], sha256=checksum, architecture='arm64',
              runnerOS=run('sw_vers', '-productVersion').stdout.strip(),
              homebrew=run('brew', '--version').stdout.strip(),
              existingAppProtection='pass', cleanInstallAppAndCLI='pass',
              installedBundleMatchesZIP='pass', quarantineRetained='pass',
              previewConflictsBothWays='pass', previewToStableMigration='pass',
              previousPreviewBuild=preview_version, uninstallPreservesSessionsAndExports='pass')
print(json.dumps(report, indent=2))
with Path(os.environ['GITHUB_STEP_SUMMARY']).open('a') as summary:
    summary.write('```json\n' + json.dumps(report, indent=2) + '\n```\n')
