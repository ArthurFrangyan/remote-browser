"""Tests for declarative Host option registry, OS-aware tiers, GUI auto-hiding picker, CLI flags & Advanced menu."""

import io
import json
import os
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from remote_browser.cli import main
from remote_browser.gui import RemoteBrowserController
from remote_browser.host_setup import install_host
from remote_browser.options import (
    BROWSER_OPTIONS,
    TIER_DEFAULT,
    TIER_NOT_RECOMMENDED,
    TIER_RECOMMENDED,
    describe_host_options,
    evaluate_browser_options,
    resolve_browser_option,
    should_show_browser_picker,
)
from remote_browser.tui import EXIT_OK, EXIT_USAGE
from remote_browser.uninstall import run_uninstall


class TestHostOptionsAndAdvancedMenu(unittest.TestCase):
    def test_single_enabled_default_hides_gui_picker_and_two_enabled_shows_it(self):
        # Right now only flatpak-chromium (default) is enabled -> GUI must hide browser picker
        self.assertFalse(should_show_browser_picker())
        info = describe_host_options(os_rel={"ID": "ubuntu", "VERSION_ID": "18.04"})
        self.assertEqual(info["default_browser"], "flatpak-chromium")
        self.assertEqual(info["enabled_browser_count"], 1)
        self.assertFalse(info["show_browser_picker_in_gui"])
        self.assertEqual(len(info["toggle_options"]), 5)

        # Simulate enabling a 2nd browser option -> GUI picker automatically turns ON!
        two_enabled = []
        for entry in BROWSER_OPTIONS:
            copy_e = dict(entry)
            if copy_e["id"] == "system-existing":
                copy_e["enabled"] = True
            two_enabled.append(copy_e)
        self.assertTrue(should_show_browser_picker(catalog=tuple(two_enabled)))

    def test_os_aware_tiers_and_browser_resolution(self):
        eol_opts = {o["id"]: o for o in evaluate_browser_options(os_rel={"ID": "ubuntu", "VERSION_ID": "18.04"})}
        modern_opts = {o["id"]: o for o in evaluate_browser_options(os_rel={"ID": "ubuntu", "VERSION_ID": "24.04"})}

        self.assertEqual(eol_opts["flatpak-chromium"]["effective_tier"], TIER_DEFAULT)
        self.assertEqual(eol_opts["system-existing"]["effective_tier"], TIER_NOT_RECOMMENDED)
        self.assertEqual(eol_opts["update-existing"]["effective_tier"], TIER_NOT_RECOMMENDED)
        self.assertEqual(eol_opts["flatpak-chrome"]["effective_tier"], TIER_NOT_RECOMMENDED)

        self.assertEqual(modern_opts["system-existing"]["effective_tier"], TIER_RECOMMENDED)
        self.assertEqual(modern_opts["update-existing"]["effective_tier"], TIER_RECOMMENDED)

        # Alias compatibility ('chromium' -> 'flatpak-chromium') and refusal of disabled option
        ok_opt, err_ok = resolve_browser_option("chromium")
        self.assertIsNotNone(ok_opt)
        self.assertEqual(err_ok, "")
        self.assertEqual(ok_opt["id"], "flatpak-chromium")  # type: ignore

        bad_opt, err_bad = resolve_browser_option("flatpak-chrome")
        self.assertIsNone(bad_opt)
        self.assertIn("not enabled", err_bad)

    def test_host_options_cli_json_and_toggle_flags_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "etc"))
            with open(os.path.join(tmp, "etc", "os-release"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write('ID=ubuntu\nVERSION_ID="18.04"\nPRETTY_NAME="Ubuntu 18.04"\n')

            # `remote-browser host options --json`
            out_opt = io.StringIO()
            rc_opt = main(["host", "options", "--json", "--root", tmp], stdout=out_opt, stderr=io.StringIO())
            self.assertEqual(rc_opt, EXIT_OK)
            data = json.loads(out_opt.getvalue())
            self.assertFalse(data["show_browser_picker_in_gui"])
            self.assertEqual(data["default_browser"], "flatpak-chromium")

            # Disabled browser strategy fails fast with EXIT_USAGE and actionable hint
            err_bad = io.StringIO()
            rc_bad = main(
                ["host", "install", "--browser", "flatpak-chrome", "--yes", "--root", tmp, "--no-color"],
                stdout=io.StringIO(),
                stderr=err_bad,
            )
            self.assertEqual(rc_bad, EXIT_USAGE)
            self.assertIn("remote-browser host options", err_bad.getvalue())

            # Full toggle run: audio OFF, autostart OFF, menu shortcut OFF, desktop shortcut ON, update ON
            out_inst = io.StringIO()
            rc_inst = main(
                [
                    "host",
                    "install",
                    "--user",
                    "user",
                    "--seats",
                    "2",
                    "--no-host-audio",
                    "--no-autostart",
                    "--no-menu-shortcut",
                    "--desktop-shortcut",
                    "--update-browser",
                    "--yes",
                    "--root",
                    tmp,
                    "--no-color",
                ],
                stdout=out_inst,
                stderr=io.StringIO(),
            )
            self.assertEqual(rc_inst, EXIT_OK)

            xstartup = os.path.join(tmp, "home", "user", ".config", "remote-browser", "xstartup-seat.sh")
            with open(xstartup, "r", encoding="utf-8") as fh:
                xs_txt = fh.read()
            self.assertIn("Host audio streaming disabled", xs_txt)
            self.assertNotIn("module-null-sink", xs_txt)
            self.assertNotIn("--socket=pulseaudio", xs_txt)

            desk_shortcut = os.path.join(tmp, "home", "user", "Desktop", "Flatpak-Chromium.desktop")
            self.assertTrue(os.path.isfile(desk_shortcut))
            with open(desk_shortcut, "r", encoding="utf-8") as fh:
                self.assertIn("Exec=flatpak run org.chromium.Chromium", fh.read())

            host_json = os.path.join(tmp, "home", "user", ".config", "remote-browser", "host.json")
            with open(host_json, "r", encoding="utf-8") as fh:
                meta = json.load(fh)
            self.assertEqual(
                meta["options"],
                {
                    "autostart": False,
                    "host_audio": False,
                    "menu_shortcut": False,
                    "desktop_shortcut": True,
                    "update_browser": True,
                },
            )

            # GUI controller hydrates exact options & hides single-option browser picker
            ctrl = RemoteBrowserController(root_dir=tmp)
            st = ctrl.get_state()
            self.assertFalse(st["show_browser_picker"])
            self.assertEqual(len(st["browser_choices"]), 1)

            # Uninstall cleanly removes the created Host Desktop shortcut too!
            un = run_uninstall(mode="host", user="user", root_dir=tmp)
            self.assertTrue(un["ok"])
            self.assertFalse(os.path.exists(desk_shortcut))

    def test_interactive_host_advanced_options_submenu_toggles_and_resets(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(install_host(host_user="user", seats=1, root_dir=tmp)["ok"])

            # Main menu -> 'a' (Advanced) -> toggle 2 (host_audio OFF) -> toggle 4 (desktop_shortcut ON)
            # -> '6' -> '3' (seats=3) -> 'b' (back to Host menu, verifies custom summary)
            # -> 'a' -> 'r' (reset defaults) -> 'b' -> 'q' (exit)
            answers = iter(["a", "2", "4", "6", "3", "b", "a", "r", "b", "q"])
            out = io.StringIO()
            rc = main(["--no-color", "--root", tmp], stdout=out, stderr=io.StringIO(), input_fn=lambda _p: next(answers))
            self.assertEqual(rc, EXIT_OK)
            txt = out.getvalue()
            self.assertIn("Host Advanced Options", txt)
            self.assertIn("Active custom options: seats=3, --no-host-audio, --desktop-shortcut", txt)
            self.assertIn("Reset all Host options to defaults", txt)


if __name__ == "__main__":
    unittest.main()
