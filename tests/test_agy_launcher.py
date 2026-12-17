import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FUNDING = ("AGY_ADC_AUTH GEMINI_API_KEY GOOGLE_API_KEY GOOGLE_APPLICATION_CREDENTIALS "
           "GOOGLE_GENAI_USE_VERTEXAI GOOGLE_GENAI_USE_ENTERPRISE GOOGLE_GEMINI_BASE_URL").split()
SETTINGS = ["--settings", '{"useG1Credits":false,"modelProvider":""}']


class LauncherTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.native = self.home / ".local/bin/agy"
        self.native.parent.mkdir(parents=True)
        self.native.write_text("""#!/usr/bin/env python3
import json, os, sys
print(json.dumps([sys.argv[1:], sorted(os.environ.keys() & %r)]))
""" % FUNDING)
        self.native.chmod(0o755)
        self.configs = [self.home / ".gemini" / name for name in
                        ("antigravity-cli/settings.json", "config/config.json")]
        for path in self.configs:
            path.parent.mkdir(parents=True)

    def launch(self, *args, status=0):
        env = dict(os.environ, HOME=str(self.home), **dict.fromkeys(FUNDING, "poison"))
        result = subprocess.run([ROOT / "bin/agy", *args], capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, status, (args, result.stderr))
        if status:
            self.assertEqual(result.stdout, "")
        else:
            argv, leaked = json.loads(result.stdout)
            self.assertEqual(leaked, [])
            return argv

    def test_native_required(self):
        self.native.chmod(0o644)
        self.launch(status=78)
        self.native.unlink()
        self.launch("help", status=78)

    def test_injection_and_environment(self):
        self.assertEqual(self.launch(), SETTINGS)
        args = ["--prompt", "a b", "--", "--settings-file"]
        self.assertEqual(self.launch(*args), SETTINGS + args)
        for cmd in ("help --help -h --version version mcp models usage agents agent plugin plugins "
                    "update install changelog remote-control mic-serve acp").split():
            self.assertEqual(self.launch(cmd), [cmd])
        self.assertEqual(self.launch("acp", "--help"), ["acp", "--help"])

    def test_redirects_anywhere(self):
        for flag in ("settings", "cli_dir_name", "cli-dir-name", "gemini-dir", "gemini_dir",
                     "app-data-dir", "app_data_dir"):
            for dash in ("-", "--"):
                opt = dash + flag
                self.launch(opt, "other", status=78)
                self.launch(opt + "=other", status=78)
        self.launch("help", "--settings", status=78)
        self.launch("acp", "-gemini_dir=other", status=78)
        self.launch("models", "--", "--app-data-dir=", status=78)

    def test_config_symlinks(self):
        target = self.home / "settings.json"
        for path in self.configs:
            path.symlink_to(target)
            self.launch(status=78)
            target.write_text("{}")
            self.launch(status=78)
            path.unlink()
            target.unlink()

    def test_both_configs_fail_closed(self):
        for path in self.configs:
            for bad in ("{", "null", "[]", "1", '{"x":NaN}', '{"x":Infinity}', '{"x":-Infinity}',
                        '{"useG1Credits":true}', '{"useG1Credits":0}', '{"modelProvider":"api"}',
                        '{"gcp":{"project":"x"}}', '{"userSettings":[]}', '{"user_settings":false}'):
                with self.subTest(path=path.name, bad=bad):
                    path.write_text(bad)
                    self.launch("models", status=78)
            for section in ("userSettings", "user_settings"):
                path.write_text(json.dumps({section: None}))
                self.launch(status=78)
                for key in ("useAiCredits", "use_ai_credits"):
                    path.write_text(json.dumps({section: {key: True}}))
                    self.launch("acp", status=78)
            path.write_text('{"useG1Credits":true}')
            self.launch(status=78)
            self.launch("-h", status=78)
            path.unlink()
            path.mkdir()
            self.launch(status=78)
            path.rmdir()
            path.write_text('{"userSettings":{},"user_settings":{"useAiCredits":false},'
                            '"modelProvider":"","gcp":{},"useG1Credits":false}')
        self.assertEqual(self.launch("usage"), ["usage"])
