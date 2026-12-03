import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

SPEC=importlib.util.spec_from_file_location('gitleaks_runner',Path(__file__).resolve().parents[1]/'run-gitleaks.py')
runner=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(runner)


class GitleaksRunnerTests(unittest.TestCase):
    def run_main(self):
        output = io.StringIO()
        with patch('sys.argv', ['run-gitleaks.py']), patch('sys.stdout', output):
            status = runner.main()
        return status, output.getvalue()

    def test_download_http_failure_reports_status_without_signed_url(self):
        sensitive = 'private-redirect-value'
        error = urllib.error.HTTPError('https://example.invalid/?signature=' + sensitive, 403, sensitive, {}, None)
        with patch.object(runner, 'install_tool', side_effect=error):
            status, output = self.run_main()
        self.assertEqual(status, 2)
        self.assertIn('"stage": "download-and-verify"', output)
        self.assertIn('"reason": "http-error"', output)
        self.assertIn('"http_status": 403', output)
        self.assertNotIn(sensitive, output)
        self.assertNotIn('example.invalid', output)

    def test_scanner_exit_reports_numeric_code_without_raw_output(self):
        with patch.object(runner, 'install_tool', return_value=Path('/tmp/scanner')), patch.object(
            runner.subprocess, 'run', return_value=type('Result', (), {'returncode': 17})()
        ):
            status, output = self.run_main()
        self.assertEqual(status, 2)
        self.assertIn('"stage": "scan"', output)
        self.assertIn('"reason": "scanner-exit"', output)
        self.assertIn('"exit_code": 17', output)

    def test_timeout_does_not_echo_command_or_output(self):
        sensitive = 'private-command-value'
        error = runner.subprocess.TimeoutExpired([sensitive], 300, output=sensitive, stderr=sensitive)
        with patch.object(runner, 'install_tool', return_value=Path('/tmp/scanner')), patch.object(
            runner, 'scan', side_effect=error
        ):
            status, output = self.run_main()
        self.assertEqual(status, 2)
        self.assertIn('"stage": "scan"', output)
        self.assertIn('"reason": "timeout"', output)
        self.assertNotIn(sensitive, output)

    def test_unexpected_exception_remains_private(self):
        sensitive = 'private-exception-value'
        with patch.object(runner, 'install_tool', side_effect=RuntimeError(sensitive)):
            status, output = self.run_main()
        self.assertEqual(status, 2)
        self.assertIn('"reason": "unexpected-error"', output)
        self.assertNotIn(sensitive, output)

    def test_tampered_download_is_rejected_before_executable_creation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(runner.urllib.request,'urlopen',return_value=io.BytesIO(b'tampered')) as download:
            with self.assertRaisesRegex(ValueError,'checksum'):
                runner.install_tool(tmp,'Darwin','arm64')
            self.assertEqual(download.call_args.args[0].full_url,
                             f'https://github.com/gitleaks/gitleaks/releases/download/v{runner.VERSION}/gitleaks_{runner.VERSION}_darwin_arm64.tar.gz')
            self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_redaction_and_safe_report_are_mandatory(self):
        secret='ghp_'+'X'*36
        filename='config?X-Amz-Signature=fictional-private-value.txt'
        with tempfile.TemporaryDirectory() as tmp:
            def execute(command,**kwargs):
                self.assertIn('--redact=100',command)
                self.assertIn('--ignore-gitleaks-allow',command)
                self.assertIn('--gitleaks-ignore-path',command)
                self.assertIn('--log-opts=--all',command)
                self.assertIn(str(runner.FINDINGS_EXIT),command)
                Path(kwargs['env']['CONTEXTLENS_SCAN_GIT_STATUS']).write_text('0\n')
                Path(tmp,'findings.json').write_text(json.dumps([{'File':filename,'StartLine':3,'RuleID':'github-pat','Commit':'a'*40,'Secret':secret,'Match':secret}]))
                return runner.subprocess.CompletedProcess(command, runner.FINDINGS_EXIT)
            with patch.object(runner.subprocess,'run',side_effect=execute):
                findings=runner.scan('/tmp/scanner',tmp,tmp)
            self.assertNotIn(secret,json.dumps(findings))
            self.assertNotIn('fictional-private-value',json.dumps(findings))
            self.assertEqual(len(findings[0]['path_sha256']), 64)
            self.assertEqual(findings[0]['line'],3)

    def test_missing_report_cannot_be_interpreted_as_clean(self):
        def execute(command, **kwargs):
            Path(kwargs['env']['CONTEXTLENS_SCAN_GIT_STATUS']).write_text('0\n')
            return runner.subprocess.CompletedProcess(command, 0)
        with tempfile.TemporaryDirectory() as tmp, patch.object(runner.subprocess, 'run', side_effect=execute):
            with self.assertRaisesRegex(ValueError, 'missing-report'):
                runner.scan('/tmp/scanner',tmp,tmp)

    def test_scanner_must_observe_a_successful_git_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            fixture_bin = directory / 'fixtures'
            fixture_bin.mkdir()
            git = fixture_bin / 'git'
            scanner = fixture_bin / 'scanner'
            scanner.write_text("""#!/bin/sh
if [ "$SIMULATE_MISSING_LOG" != 1 ]; then
    git -C "$2" log -p -U0 --all
fi
while [ "$1" != "--report-path" ]; do shift; done
printf '[]' > "$2"
""")
            scanner.chmod(0o700)
            for git_exit, skip_log, failure in [(137, '0', 'git-log-exit'),
                                                (0, '1', 'missing-git-log-status'),
                                                (0, '0', None)]:
                with self.subTest(git_exit=git_exit, skip_log=skip_log):
                    git.write_text(f'#!/bin/sh\nexit {git_exit}\n')
                    git.chmod(0o700)
                    with tempfile.TemporaryDirectory(dir=directory) as scan_dir, patch.dict(
                        os.environ, PATH=str(fixture_bin), SIMULATE_MISSING_LOG=skip_log
                    ):
                        if failure:
                            with self.assertRaisesRegex(runner.ScannerFailure, failure) as caught:
                                runner.scan(scanner, directory, scan_dir)
                            self.assertEqual(caught.exception.exit_code, git_exit or None)
                        else:
                            self.assertEqual(runner.scan(scanner, directory, scan_dir), [])
