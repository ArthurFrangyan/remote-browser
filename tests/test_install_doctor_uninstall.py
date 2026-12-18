"""End-to-end temp-root tests for Host install, multi-seat, Client install, doctor, and non-destructive uninstall."""

import os
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from armath_remote_browser.client_setup import install_client
from armath_remote_browser.doctor import run_doctor
from armath_remote_browser.host_setup import install_host, manage_host_seats
from armath_remote_browser.uninstall import run_uninstall


class TestInstallDoctorUninstall(unittest.TestCase):
    def test_host_install_backs_up_xstartup_manages_seats_and_uninstalls_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            vnc_dir = os.path.join(tmp, "home", "armath", ".vnc")
            os.makedirs(vnc_dir)
            orig_xstartup = "#!/bin/sh\necho custom-previous-xstartup\n"
            with open(os.path.join(vnc_dir, "xstartup"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(orig_xstartup)

            # Host install with 2 isolated Raspberry Pi seats
            res = install_host(host_user="armath", seats=2, browser="chromium", root_dir=tmp)
            self.assertTrue(res["ok"], res.get("error"))
            self.assertEqual(res["seats"], [1, 2])
            self.assertTrue(os.path.isfile(os.path.join(tmp, "etc", "systemd", "system", "armath-browser@.service")))
            self.assertTrue(os.path.isfile(os.path.join(vnc_dir, ".armath-baseline", "manifest.json")))

            # Simulate someone manually editing ~/.vnc/xstartup (removing header) & running `host install` a 2nd time!
            with open(os.path.join(vnc_dir, "xstartup"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write("#!/bin/sh\necho overwritten-without-marker\n")
            res2 = install_host(host_user="armath", seats=2, browser="chromium", root_dir=tmp)
            self.assertTrue(res2["ok"])
            self.assertTrue(any("never overwritten" in n for n in res2["notes"]))

            # Add seat 3 via seat manager
            s_add = manage_host_seats("add", seat_num=3, host_user="armath", root_dir=tmp)
            self.assertTrue(s_add["ok"])
            self.assertEqual(s_add["seats"], [1, 2, 3])

            # Doctor passes on temp root
            doc = run_doctor(mode="host", user="armath", root_dir=tmp)
            self.assertTrue(doc["ok"], doc["checks"])

            # Non-destructive uninstall restores the TRUE original pre-1st-install ~/.vnc/xstartup & archives baseline!
            un = run_uninstall(mode="host", user="armath", root_dir=tmp)
            self.assertTrue(un["ok"])
            self.assertFalse(os.path.isfile(os.path.join(tmp, "etc", "systemd", "system", "armath-browser@.service")))
            with open(os.path.join(vnc_dir, "xstartup"), "r", encoding="utf-8") as fh:
                self.assertEqual(fh.read(), orig_xstartup)
            self.assertTrue(any(name.startswith(".armath-baseline.restored-") for name in os.listdir(vnc_dir)))

    def test_client_install_twice_preserves_preexisting_custom_launcher_and_uninstalls_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "home", "pi", "Desktop"))
            launcher = os.path.join(tmp, "usr", "local", "bin", "remote-chromium")
            os.makedirs(os.path.dirname(launcher), exist_ok=True)
            orig_launcher = "#!/bin/sh\necho my-previous-handwritten-script\n"
            with open(launcher, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(orig_launcher)

            # 1st install captures original pre-existing launcher into sealed baseline
            res1 = install_client(
                host_spec="armath@armath-pc.local",
                fallback_ip="192.168.1.52",
                seat=1,
                profile="fast",
                audio_mode="pcm",
                client_user="pi",
                root_dir=tmp,
            )
            self.assertTrue(res1["ok"], res1.get("error"))

            # 2nd install ("twice installation" with different seat!) MUST NOT overwrite the original baseline!
            res2 = install_client(
                host_spec="armath@armath-pc.local",
                fallback_ip="192.168.1.52",
                seat=2,
                profile="crisp",
                audio_mode="pcm",
                client_user="pi",
                root_dir=tmp,
            )
            self.assertTrue(res2["ok"], res2.get("error"))
            self.assertTrue(any("never overwritten" in n for n in res2["notes"]))

            conf = os.path.join(tmp, "home", "pi", ".config", "armath-remote-browser", "client.conf")
            desk = os.path.join(tmp, "home", "pi", "Desktop", "Modern-Chromium-Remote.desktop")
            self.assertTrue(os.path.isfile(conf))
            self.assertTrue(os.path.isfile(launcher))
            self.assertTrue(os.path.isfile(desk))
            with open(conf, "r", encoding="utf-8") as fh:
                cfg_txt = fh.read()
            self.assertIn('PRIMARY_HOST="armath-pc.local"', cfg_txt)
            self.assertIn('FALLBACK_IP="192.168.1.52"', cfg_txt)
            self.assertIn('SEAT="2"', cfg_txt)

            doc = run_doctor(mode="client", user="pi", root_dir=tmp)
            self.assertTrue(doc["ok"], doc["checks"])

            # Uninstall restores pre-1st-install custom launcher & removes our desktop icon (which didn't exist before)!
            un = run_uninstall(mode="client", user="pi", root_dir=tmp)
            self.assertTrue(un["ok"])
            with open(launcher, "r", encoding="utf-8") as fh:
                self.assertEqual(fh.read(), orig_launcher)
            self.assertFalse(os.path.isfile(desk))
            self.assertFalse(os.path.isdir(os.path.join(tmp, "home", "pi", ".config", "armath-remote-browser")))

    def test_full_host_uninstall_with_purge_flags_leaves_zero_leftovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "opt", "armath-remote-browser"))
            os.makedirs(os.path.join(tmp, "usr", "local", "bin"))
            with open(os.path.join(tmp, "usr", "local", "bin", "armath-remote-browser"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write("#!/bin/sh\n")
            prof_dir = os.path.join(tmp, "home", "armath", ".var", "app", "org.chromium.Chromium", "config", "chromium-pi-1")
            os.makedirs(prof_dir)
            with open(os.path.join(prof_dir, "Preferences"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write("{}\n")

            self.assertTrue(install_host(host_user="armath", seats=1, browser="chromium", root_dir=tmp)["ok"])
            un = run_uninstall(
                mode="host",
                user="armath",
                purge_profiles=True,
                purge_backups=True,
                remove_cli=True,
                root_dir=tmp,
            )
            self.assertTrue(un["ok"])
            self.assertFalse(os.path.exists(prof_dir))
            self.assertFalse(os.path.exists(os.path.join(tmp, "opt", "armath-remote-browser")))
            self.assertFalse(os.path.exists(os.path.join(tmp, "usr", "local", "bin", "armath-remote-browser")))
            self.assertFalse(os.path.exists(os.path.join(tmp, "etc", "systemd", "system", "armath-browser@.service")))
            self.assertFalse(os.path.exists(os.path.join(tmp, "home", "armath", ".vnc", ".armath-baseline")))
            self.assertFalse(os.path.exists(os.path.join(tmp, "home", "armath", ".config", "armath-remote-browser")))


if __name__ == "__main__":
    unittest.main()
