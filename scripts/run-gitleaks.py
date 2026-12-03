#!/usr/bin/env python3
"""Run a pinned, checksum-verified local Gitleaks scan; print only opaque locations."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
VERSION = '8.30.1'
# Official v8.30.1 checksums; temporary tool only, never an app dependency.
ASSETS = {
    ('Darwin', 'arm64'): ('darwin_arm64', 'b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5'),
    ('Linux', 'x86_64'): ('linux_x64', '551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb'),
}
FINDINGS_EXIT = 3

# Gitleaks 8.30.1 can return success after a silent failure of its git log child.
GIT_LAUNCHER = """#!/bin/sh
if [ "$1" = "-C" ] && [ "$3" = "log" ]; then
    "$CONTEXTLENS_SCAN_GIT" "$@"
    status=$?
    printf '%s\\n' "$status" >> "$CONTEXTLENS_SCAN_GIT_STATUS" || exit 125
    exit "$status"
fi
exec "$CONTEXTLENS_SCAN_GIT" "$@"
"""


class ScannerFailure(ValueError):
    """A fixed diagnostic category, never scanner output or exception text."""
    def __init__(self, reason, exit_code=None):
        super().__init__('Gitleaks did not complete: ' + reason)
        self.reason = reason
        self.exit_code = exit_code


def install_tool(directory, system=None, machine=None):
    key = (system or platform.system(), machine or platform.machine())
    if key not in ASSETS: raise ScannerFailure('unsupported-host')
    platform_asset, checksum = ASSETS[key]
    filename = f'gitleaks_{VERSION}_{platform_asset}.tar.gz'
    # The anonymous release asset API can reject requests from shared CI runners.
    request = urllib.request.Request(
        f'https://github.com/gitleaks/gitleaks/releases/download/v{VERSION}/{filename}',
        headers={'User-Agent': 'ContextLens-publication-audit'},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(32 * 1024 * 1024 + 1)
    if len(data) > 32 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != checksum:
        raise ScannerFailure('archive-checksum-mismatch')
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        member = archive.getmember('gitleaks')
        if not member.isfile() or member.size > 32 * 1024 * 1024: raise ScannerFailure('invalid-archive-member')
        binary = archive.extractfile(member).read()
    path = Path(directory) / 'gitleaks'
    path.write_bytes(binary); path.chmod(0o700)
    return path


def scan(binary, root, directory):
    root = Path(root).resolve(); directory = Path(directory)
    config = directory / 'default-rules.toml'
    config.write_text('[extend]\nuseDefault = true\n')
    ignore = directory / 'empty.ignore'; ignore.write_text('')
    report = directory / 'findings.json'
    env = {k: v for k, v in os.environ.items() if not k.startswith('GITLEAKS_')}
    git = shutil.which('git')
    if git is None:
        raise ScannerFailure('git-unavailable')
    launcher = directory / 'git'
    launcher.write_text(GIT_LAUNCHER)
    launcher.chmod(0o700)
    log_status = directory / 'git-log-status'
    env.update(CONTEXTLENS_SCAN_GIT=str(Path(git).absolute()),
               CONTEXTLENS_SCAN_GIT_STATUS=str(log_status),
               PATH=os.pathsep.join([str(directory), *os.get_exec_path(env)]))
    result = subprocess.run([str(binary), 'git', str(root), '--log-opts=--all', '--redact=100', '--no-banner',
                             '--exit-code', str(FINDINGS_EXIT), '--log-level', 'error',
                             '--config', str(config), '--ignore-gitleaks-allow',
                             '--gitleaks-ignore-path', str(ignore), '--report-format', 'json', '--report-path', str(report)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, timeout=300)
    if result.returncode not in [0, FINDINGS_EXIT]:
        raise ScannerFailure('scanner-exit', result.returncode)
    if not log_status.is_file():
        raise ScannerFailure('missing-git-log-status')
    statuses = log_status.read_text(encoding='ascii').splitlines()
    if len(statuses) != 1 or not statuses[0].isdigit():
        raise ScannerFailure('invalid-git-log-status')
    if int(statuses[0]) != 0:
        raise ScannerFailure('git-log-exit', int(statuses[0]))
    if not report.is_file():
        raise ScannerFailure('missing-report')
    findings = json.loads(report.read_text())
    if not isinstance(findings, list) or bool(findings) != (result.returncode == FINDINGS_EXIT):
        raise ScannerFailure('inconsistent-report')
    # Neither Match, Secret, context lines nor commit-author fields leave the temporary report.
    safe = []
    for finding in findings:
        commit = finding.get('Commit', '')
        rule = finding.get('RuleID', '')
        path_id = hashlib.sha256(str(finding.get('File', '')).encode('utf-8')).hexdigest()
        safe.append({'path_sha256': path_id,
                     'line': int(finding.get('StartLine', 0)),
                     'rule': rule if re.fullmatch('[a-z0-9-]{1,80}', rule) else '<unknown>',
                     'commit': commit if re.fullmatch('[0-9a-f]{40}', commit) else '<unknown>'})
    return safe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    args = parser.parse_args()
    stage = 'download-and-verify'
    try:
        with tempfile.TemporaryDirectory(prefix='contextlens-gitleaks-') as temporary:
            binary = install_tool(temporary)
            stage = 'scan'
            findings = scan(binary, args.root, temporary)
        stage = 'report'
        print(json.dumps({'scanner': 'Gitleaks ' + VERSION, 'scope': 'all reachable Git history', 'findings': findings}, indent=2))
        return 1 if findings else 0
    except Exception as error:
        # Only fixed categories and numeric status codes leave this boundary. Network
        # exceptions can contain signed URLs; scanner output can contain source values.
        diagnostic = {'scanner': 'Gitleaks ' + VERSION, 'status': 'error', 'stage': stage}
        if isinstance(error, ScannerFailure):
            diagnostic['reason'] = error.reason
            if error.exit_code is not None:
                diagnostic['exit_code'] = error.exit_code
        elif isinstance(error, urllib.error.HTTPError):
            diagnostic.update(reason='http-error', http_status=error.code)
        elif isinstance(error, urllib.error.URLError):
            diagnostic['reason'] = 'network-error'
        elif isinstance(error, (subprocess.TimeoutExpired, TimeoutError)):
            diagnostic['reason'] = 'timeout'
        elif isinstance(error, (json.JSONDecodeError, ValueError, KeyError, TypeError, tarfile.TarError)):
            diagnostic['reason'] = 'invalid-data'
        elif isinstance(error, OSError):
            diagnostic['reason'] = 'io-error'
        else:
            diagnostic['reason'] = 'unexpected-error'
        print(json.dumps(diagnostic, sort_keys=True))
        print('Gitleaks audit could not complete; no source values printed.')
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
