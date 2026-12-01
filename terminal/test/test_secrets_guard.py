"""The agent secrets guard in the image: Claude Code hook, managed settings, OpenCode policies.

Self-running (python3 test/test_secrets_guard.py), like the add-on's other Python tests.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "rootfs"
HOOK = ROOT / "etc/claude-code/hooks/secrets-guard.py"
MANAGED = ROOT / "etc/claude-code/managed-settings.d/secrets-guard.json"
OPENCODE = ROOT / "etc/opencode/opencode.json"
APPARMOR = Path(__file__).resolve().parent.parent / "apparmor.txt"


def run(event):
    return subprocess.run(
        [sys.executable, "-I", str(HOOK)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
    )


class SecretsGuard(unittest.TestCase):
    def test_blocks_secrets(self):
        for event in (
            {
                "tool_name": "Read",
                "tool_input": {"file_path": "/homeassistant/secrets.yaml"},
            },
            {
                "tool_name": "Bash",
                "tool_input": {"command": "cat /homeassistant/esphome/secrets.yaml"},
            },
            {
                "tool_name": "Bash",
                "tool_input": {"command": "cp /homeassistant/secrets.yaml /tmp/s"},
            },
            {
                "tool_name": "Glob",
                "tool_input": {"pattern": "/homeassistant/secr*.yaml"},
            },
            {
                "tool_name": "Bash",
                "tool_input": {"command": "chattr -i /homeassistant/x"},
            },
        ):
            with self.subTest(event=event):
                self.assertEqual(run(event).returncode, 2)

    def test_allows_other_work(self):
        for event in (
            {
                "tool_name": "Read",
                "tool_input": {"file_path": "/homeassistant/configuration.yaml"},
            },
            # A quoted regex is no glob; what a command leaves out isn't read.
            {
                "tool_name": "Bash",
                "tool_input": {"command": "grep -E '^x.*(a|b)' configuration.yaml"},
            },
            {
                "tool_name": "Bash",
                "tool_input": {"command": "git grep -n x -- . ':!secrets.yaml'"},
            },
        ):
            with self.subTest(event=event):
                result = run(event)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_managed_settings_run_the_hook(self):
        settings = json.loads(MANAGED.read_text())
        command = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertEqual(settings["hooks"]["PreToolUse"][0]["matcher"], "*")
        self.assertIn("/etc/claude-code/hooks/secrets-guard.py", command)
        self.assertTrue(command.startswith("/usr/bin/python3 -I "))

    def test_opencode_policies_deny_secrets(self):
        policies = json.loads(OPENCODE.read_text())["policies"]
        resources = {
            p["resource"]
            for p in policies
            if p["action"] == "tool.use" and p["effect"] == "deny"
        }
        self.assertIn("*secrets.yaml*", resources)

    def test_apparmor_denies_secrets(self):
        text = APPARMOR.read_text()
        self.assertIn("deny /homeassistant/{,**/}secrets*.y*ml* rwlkmx,", text)


if __name__ == "__main__":
    unittest.main()
