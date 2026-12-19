"""Verify best-practice Terminal UI/UX: NO_COLOR, ASCII fallback, --json, client config diff, seat reset, completion, Ctrl+C."""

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

from remote_browser.cli import _installed_cli_status, _run_menu_subcommand, main
from remote_browser.client_setup import install_client
from remote_browser.host_setup import install_host
from remote_browser.templates import render_remote_chromium_launcher
from remote_browser.tui import EXIT_INTERRUPTED, EXIT_OK, Console


class _AsciiStream(io.StringIO):
    encoding = "ascii"

    def isatty(self):
        return True


class TestTerminalUX(unittest.TestCase):
    def test_no_color_env_and_ascii_fallback_emit_clean_text(self):
        old_nc = os.environ.get("NO_COLOR")
        try:
            os.environ["NO_COLOR"] = "1"
            buf = _AsciiStream()
            con = Console(color_mode="auto", stdout=buf, stderr=buf)
            self.assertFalse(con.use_color)
            self.assertFalse(con.use_utf8)
            con.banner("Remote Browser", "ASCII check")
            con.write_out(con.badge("OK", "READY"))
            out = buf.getvalue()
            self.assertNotIn("\x1b[", out)
            self.assertIn("[+ READY]", out)
            self.assertNotIn("\u2713", out)
        finally:
            if old_nc is None:
                os.environ.pop("NO_COLOR", None)
            else:
                os.environ["NO_COLOR"] = old_nc

    def test_doctor_and_host_seat_list_json_output_is_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(install_host(host_user="user", seats=2, root_dir=tmp)["ok"])

            out_doc = io.StringIO()
            rc_doc = main(["--no-color", "doctor", "--mode", "host", "--user", "user", "--root", tmp, "--json"], stdout=out_doc, stderr=io.StringIO())
            self.assertEqual(rc_doc, EXIT_OK)
            data_doc = json.loads(out_doc.getvalue())
            self.assertTrue(data_doc["ok"])
            self.assertEqual(data_doc["mode"], "host")
            self.assertIsInstance(data_doc["checks"], list)

            out_seat = io.StringIO()
            rc_seat = main(["host", "seat", "list", "--user", "user", "--root", tmp, "--json"], stdout=out_seat, stderr=io.StringIO())
            self.assertEqual(rc_seat, EXIT_OK)
            data_seat = json.loads(out_seat.getvalue())
            self.assertEqual(data_seat["seats"], [1, 2])
            self.assertEqual(len(data_seat["seat_details"]), 2)
            self.assertEqual(data_seat["seat_details"][1]["audio_sink"], "remote_browser_seat_2")

    def test_client_config_diff_cancel_and_apply_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "home", "pi", "Desktop"))
            self.assertTrue(
                install_client(
                    host_spec="user@browser-host.local",
                    seat=1,
                    profile="fast",
                    audio_mode="pcm",
                    client_user="pi",
                    root_dir=tmp,
                )["ok"]
            )

            # Cancel interactive diff prompt -> client.conf unchanged!
            out_cancel = io.StringIO()
            rc_cancel = main(
                ["client", "config", "--profile", "crisp", "--audio", "opus", "--user", "pi", "--root", tmp, "--no-color"],
                stdout=out_cancel,
                stderr=io.StringIO(),
                input_fn=lambda _: "n",
            )
            self.assertEqual(rc_cancel, EXIT_OK)
            self.assertIn("- PROFILE=fast", out_cancel.getvalue())
            self.assertIn("+ PROFILE=crisp", out_cancel.getvalue())
            self.assertIn("CANCELLED", out_cancel.getvalue())

            # Apply with --yes --json -> updated cleanly
            out_apply = io.StringIO()
            rc_apply = main(
                ["client", "config", "--profile", "crisp", "--audio", "off", "--windowed", "--yes", "--json", "--user", "pi", "--root", tmp],
                stdout=out_apply,
                stderr=io.StringIO(),
            )
            self.assertEqual(rc_apply, EXIT_OK)
            data = json.loads(out_apply.getvalue())
            self.assertTrue(data["ok"])
            self.assertTrue(data["changed"])
            self.assertEqual(data["config"]["PROFILE"], "crisp")
            self.assertEqual(data["config"]["AUDIO_MODE"], "off")
            self.assertEqual(data["config"]["FULLSCREEN"], "0")

    def test_host_seat_reset_profile_confirms_and_resets_only_target_seat(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(install_host(host_user="user", seats=2, root_dir=tmp)["ok"])
            p1 = os.path.join(tmp, "home", "user", ".var", "app", "org.chromium.Chromium", "config", "chromium-pi-1")
            p2 = os.path.join(tmp, "home", "user", ".var", "app", "org.chromium.Chromium", "config", "chromium-pi-2")
            os.makedirs(p1)
            os.makedirs(p2)
            with open(os.path.join(p1, "History"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write("student1\n")
            with open(os.path.join(p2, "History"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write("student2\n")

            # Pressing Enter defaults to No (destructive safety!) -> History survives!
            rc_no = main(
                ["host", "seat", "reset-profile", "1", "--user", "user", "--root", tmp, "--no-color"],
                stdout=io.StringIO(),
                stderr=io.StringIO(),
                input_fn=lambda _: "",
            )
            self.assertEqual(rc_no, EXIT_OK)
            self.assertTrue(os.path.isfile(os.path.join(p1, "History")))

            # With --yes -> seat 1 reset, seat 2 untouched!
            rc_yes = main(
                ["host", "seat", "reset-profile", "1", "--yes", "--user", "user", "--root", tmp, "--no-color"],
                stdout=io.StringIO(),
                stderr=io.StringIO(),
            )
            self.assertEqual(rc_yes, EXIT_OK)
            self.assertFalse(os.path.isfile(os.path.join(p1, "History")))
            self.assertTrue(os.path.isdir(p1))
            self.assertTrue(os.path.isfile(os.path.join(p2, "History")))

    def test_completion_bash_uninstall_cleanup_launcher_pid_lock_and_ctrl_c_130(self):
        # Bash completion covers both remote-browser and remote-chromium
        out_comp = io.StringIO()
        rc_comp = main(["completion", "bash"], stdout=out_comp, stderr=io.StringIO())
        self.assertEqual(rc_comp, EXIT_OK)
        script = out_comp.getvalue()
        self.assertIn("complete -F _remote_browser_completions remote-browser", script)
        self.assertIn("complete -F _remote_chromium_completions remote-chromium", script)
        self.assertNotIn("\x1b[", script)

        # Launcher includes [1/4]..[4/4] steps, --quiet/--no-color, and single-instance PID lock cleaned in cleanup()
        launcher = render_remote_chromium_launcher()
        self.assertIn("seat-${SEAT}.pid", launcher)
        self.assertIn("[1/4]", launcher)
        self.assertIn("[4/4]", launcher)
        self.assertIn("--quiet", launcher)
        self.assertIn('rm -f "$LOCK_FILE"', launcher)

        # Uninstall --remove-cli deletes /etc/bash_completion.d/remote-browser and ~/.cache/remote-browser
        with tempfile.TemporaryDirectory() as tmp:
            comp_file = os.path.join(tmp, "etc", "bash_completion.d", "remote-browser")
            cache_dir = os.path.join(tmp, "home", "pi", ".cache", "remote-browser")
            os.makedirs(os.path.dirname(comp_file))
            os.makedirs(cache_dir)
            with open(comp_file, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(script)
            with open(os.path.join(cache_dir, "seat-1.pid"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write("99999\n")

            rc_un = main(
                ["uninstall", "--mode", "client", "--user", "pi", "--remove-cli", "--yes", "--root", tmp, "--no-color"],
                stdout=io.StringIO(),
                stderr=io.StringIO(),
            )
            self.assertEqual(rc_un, EXIT_OK)
            self.assertFalse(os.path.exists(comp_file))
            self.assertFalse(os.path.exists(cache_dir))

        # Ctrl+C during interactive menu returns exit code 130 cleanly
        def _raise_ctrl_c(_prompt):
            raise KeyboardInterrupt()

        err_buf = io.StringIO()
        rc_int = main(["--no-color"], stdout=io.StringIO(), stderr=err_buf, input_fn=_raise_ctrl_c)
        self.assertEqual(rc_int, EXIT_INTERRUPTED)
        self.assertIn("Ctrl+C", err_buf.getvalue())

    def test_looping_menu_smart_default_and_auto_sudo_elevation(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(install_host(host_user="user", seats=1, root_dir=tmp)["ok"])

            st0, lbl0, rec0 = _installed_cli_status(tmp)
            self.assertEqual(st0, "Not installed")
            self.assertTrue(rec0)
            self.assertIn("recommended", lbl0)

            # Looping menu: bare Enter selects smart default [1] (Doctor), pause, then 0 exits
            prompts = []
            answers = iter(["", "", "0"])

            def fake_input(prompt):
                prompts.append(prompt)
                return next(answers)

            out = io.StringIO()
            rc = main(["--no-color", "--root", tmp], stdout=out, stderr=io.StringIO(), input_fn=fake_input)
            self.assertEqual(rc, EXIT_OK)
            self.assertTrue(any("[1]" in p for p in prompts), prompts)
            self.assertTrue(any("return to the menu" in p for p in prompts), prompts)
            self.assertGreaterEqual(out.getvalue().count("Terminal Control Panel"), 2)

            # Auto-sudo elevation triggers ONLY for privileged commands, NEVER for read-only ones
            sudo_calls = []
            con = Console(color_mode="never", stdout=io.StringIO(), stderr=io.StringIO())
            rc_ro = _run_menu_subcommand(
                ["doctor", "--mode", "host", "--user", "user", "--root", tmp, "--no-color"],
                needs_root=False,
                root_dir=tmp,
                con=con,
                sudo_runner=lambda cmd: sudo_calls.append(cmd) or 0,
                force_non_root=True,
            )
            self.assertEqual(rc_ro, EXIT_OK)
            self.assertEqual(sudo_calls, [])

            rc_priv = _run_menu_subcommand(
                ["host", "install", "--no-color"],
                needs_root=True,
                root_dir=tmp,
                con=con,
                sudo_runner=lambda cmd: sudo_calls.append(cmd) or 0,
                force_non_root=True,
                bundle_path="/tmp/remote-browser.sh",
            )
            self.assertEqual(rc_priv, EXIT_OK)
            self.assertEqual(len(sudo_calls), 1)
            self.assertEqual(sudo_calls[0][0], "sudo")
            self.assertIn("/tmp/remote-browser.sh", sudo_calls[0])
            self.assertIn("install", sudo_calls[0])

    def test_sudo_permission_ux_script_non_blocking_and_tty_offer(self):
        import argparse
        from remote_browser.cli import _enforce_root_or_elevate
        from remote_browser.tui import EXIT_PERMISSION

        args = argparse.Namespace(root="/", yes=False, json=False, quiet=False, _raw_argv=["host", "install", "--seats", "2"])
        err_s = io.StringIO()
        con_s = Console(color_mode="never", stdout=io.StringIO(), stderr=err_s)
        rc_s = _enforce_root_or_elevate(args, con_s, "remote-browser host install", force_non_root=True)
        self.assertEqual(rc_s, EXIT_PERMISSION)
        self.assertIn("Administrator privileges required", err_s.getvalue())
        self.assertIn("--seats 2", err_s.getvalue())
        self.assertIn("--dry-run", err_s.getvalue())

        sudo_cmds = []
        rc_no = _enforce_root_or_elevate(
            args, con_s, "remote-browser host install", input_fn=lambda _p: "n", sudo_runner=lambda c: sudo_cmds.append(c) or 0, force_non_root=True
        )
        self.assertEqual(rc_no, EXIT_PERMISSION)
        self.assertEqual(sudo_cmds, [])

        rc_yes = _enforce_root_or_elevate(
            args, con_s, "remote-browser host install", input_fn=lambda _p: "y", sudo_runner=lambda c: sudo_cmds.append(c) or 0, force_non_root=True
        )
        self.assertEqual(rc_yes, 0)
        self.assertEqual(len(sudo_cmds), 1)
        self.assertEqual(sudo_cmds[0][0], "sudo")
        self.assertIn("--seats", sudo_cmds[0])

    def test_interactive_menu_help_and_q_exit_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(install_host(host_user="user", seats=1, root_dir=tmp)["ok"])

            answers = iter(["h", "", "h host", "", "?", "", "q"])
            out = io.StringIO()
            err = io.StringIO()
            rc = main(["--no-color", "--root", tmp], stdout=out, stderr=err, input_fn=lambda _p: next(answers))
            self.assertEqual(rc, EXIT_OK)
            txt = out.getvalue()
            self.assertIn("[h/?]", txt)
            self.assertIn("[0/q]", txt)
            self.assertIn("Help & Command Reference", txt)
            self.assertIn("Menu Keys:", txt)
            self.assertIn("usage: remote-browser host", txt)


if __name__ == "__main__":
    unittest.main()
