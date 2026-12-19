"""Tests for optional zero-coupling PeerGrid host registration and Pi client auto-discovery."""

import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from remote_browser.cli import main as cli_main
from remote_browser.peergrid_bridge import discover_host_via_peergrid, register_host_with_peergrid


class TestPeerGridIntegration(unittest.TestCase):
    def test_graceful_noop_when_peergrid_not_installed(self):
        with mock.patch("shutil.which", return_value=None):
            reg = register_host_with_peergrid("ubuntu", seats=2)
            self.assertFalse(reg["ok"])
            self.assertTrue(reg["skipped"])
            self.assertEqual(reg["reason"], "peergrid_not_installed")

            disc = discover_host_via_peergrid()
            self.assertFalse(disc["found"])
            self.assertEqual(disc["reason"], "peergrid_not_installed")

    def test_host_registration_and_client_auto_discovery_via_peergrid(self):
        captured = []

        def fake_runner(cmd):
            captured.append(cmd)
            if "register" in cmd:
                return 0, json.dumps({"ok": True, "service": {"name": "remote-browser-host"}}), ""
            if "find" in cmd:
                return (
                    0,
                    json.dumps(
                        {
                            "ok": True,
                            "service": "remote-browser-host",
                            "best": {
                                "hardware_id": "hw-pc02",
                                "desk_name": "host-pc-2",
                                "hostname": "armath-pc",
                                "primary_ip": "192.168.1.52",
                                "idle_score": 92,
                                "helper_state": "idle",
                                "services": {"remote-browser-host": {"metadata": {"free_seats": 3, "host_user": "armath"}}},
                            },
                            "candidates": [{"hardware_id": "hw-pc02"}],
                        }
                    ),
                    "",
                )
            return 1, "", "unexpected"

        reg = register_host_with_peergrid("armath", seats=3, port=5901, runner=fake_runner, peergrid_bin="/usr/bin/peergrid")
        self.assertTrue(reg["ok"])
        self.assertIn("--free-seats", captured[0])

        disc = discover_host_via_peergrid(runner=fake_runner, peergrid_bin="/usr/bin/peergrid")
        self.assertTrue(disc["found"])
        self.assertEqual(disc["host_spec"], "armath@armath-pc.local")
        self.assertEqual(disc["fallback_ip"], "192.168.1.52")
        self.assertEqual(disc["idle_score"], 92)

        # CLI `client discover --json` & `client install --auto --dry-run`
        out = io.StringIO()
        err = io.StringIO()
        with mock.patch("remote_browser.cli.discover_host_via_peergrid", return_value=disc):
            rc = cli_main(["client", "discover", "--json"], stdout=out, stderr=err)
            self.assertEqual(rc, 0, err.getvalue())
            self.assertEqual(json.loads(out.getvalue())["host_spec"], "armath@armath-pc.local")

            with tempfile.TemporaryDirectory() as tmp:
                out2 = io.StringIO()
                err2 = io.StringIO()
                rc2 = cli_main(["client", "install", "--auto", "--dry-run", "--root", tmp, "--no-color"], stdout=out2, stderr=err2)
                self.assertEqual(rc2, 0, err2.getvalue())
                self.assertIn("armath@armath-pc.local", out2.getvalue())


if __name__ == "__main__":
    unittest.main()
