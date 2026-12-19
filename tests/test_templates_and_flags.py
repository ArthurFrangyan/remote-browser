"""Verify generated Host/Client templates enforce WebGL SwiftShader, smooth VNC, isolated audio & seat safety."""

import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from armath_remote_browser.templates import (
    render_openbox_kiosk_xml,
    render_pi_desktop_entry,
    render_remote_chromium_launcher,
    render_systemd_unit,
    render_xstartup_seat_sh,
)


class TestTemplatesAndFlags(unittest.TestCase):
    def test_xstartup_relaunch_webgl_swiftshader_and_isolated_audio_sink(self):
        script = render_xstartup_seat_sh(browser_key="chromium")
        self.assertNotIn("\r", script)
        # Auto-relaunch fixes empty Openbox black desktop bug
        self.assertIn("while true; do", script)
        # Isolated per-seat virtual sink so audio never leaks to Ubuntu PC speakers
        self.assertIn("module-null-sink", script)
        self.assertIn("armath_pi_${SEAT}", script)
        self.assertIn("--socket=pulseaudio", script)
        self.assertIn("PULSE_SINK=", script)
        # Per-seat profile isolation
        self.assertIn("chromium-pi-${SEAT}", script)
        # WebGL preserved for Tinkercad & Scratch 3 (MUST NOT disable software rasterizer!)
        self.assertIn("--use-gl=angle", script)
        self.assertIn("--use-angle=swiftshader", script)
        self.assertNotIn("--disable-software-rasterizer", script)
        # Eliminates rubbery VNC scroll lag & enables clipboard sync
        self.assertIn("--disable-smooth-scrolling", script)
        self.assertIn("vncconfig -nowin", script)

    def test_systemd_unit_is_localhost_only_with_safe_stale_lock_cleanup(self):
        unit = render_systemd_unit("armath", "/home/armath", geometry="1280x720")
        self.assertNotIn("\r", unit)
        self.assertIn("-localhost yes", unit)
        self.assertIn("-fg", unit)
        self.assertIn('Environment="HOME=/home/armath"', unit)
        self.assertIn("/tmp/.X%i-lock", unit)
        self.assertIn("ExecStartPre=/bin/sh -c", unit)

    def test_openbox_kiosk_removes_double_borders(self):
        xml = render_openbox_kiosk_xml()
        self.assertIn("<decor>no</decor>", xml)
        self.assertIn("<maximized>true</maximized>", xml)

    def test_remote_chromium_launcher_tunes_visuals_audio_mdns_and_cleanup(self):
        launcher = render_remote_chromium_launcher()
        self.assertNotIn("\r", launcher)
        # Fast ARM cipher + no double compression
        self.assertIn("chacha20-poly1305@openssh.com", launcher)
        self.assertIn("Compression=no", launcher)
        self.assertIn("IPQoS=lowdelay", launcher)
        # Tuned TigerVNC Tight flags + dynamic resize
        self.assertIn("-AutoSelect=0", launcher)
        self.assertIn("-PreferredEncoding=Tight", launcher)
        self.assertIn("-CompressLevel=", launcher)
        self.assertIn("-QualityLevel=", launcher)
        self.assertIn("-RemoteResize=1", launcher)
        # Isolated audio streaming (parec -> aplay / pacat / optional opus) + clean exit trap
        self.assertIn("parec -d", launcher)
        self.assertIn("aplay -q -D default -f cd -t raw --buffer-size=2048", launcher)
        self.assertIn("opusenc", launcher)
        self.assertIn("trap cleanup EXIT INT TERM HUP", launcher)
        # Ensure child processes are killed BEFORE subshell so no orphan ssh/aplay survive!
        self.assertLess(launcher.index('pkill -P "$AUDIO_PID"'), launcher.index('kill "$AUDIO_PID"'))
        # mDNS primary + fallback IP + friendly GUI error via zenity
        self.assertIn("FALLBACK_IP", launcher)
        self.assertIn("zenity --error", launcher)
        # Safe KEY=VALUE config parser (never sources arbitrary shell code from client.conf!)
        self.assertIn("load_client_conf()", launcher)
        self.assertNotIn('. "$CONF_FILE"', launcher)
        self.assertIn("${line%$'\\r'}", launcher)

    def test_desktop_entry_points_to_launcher(self):
        desktop = render_pi_desktop_entry()
        self.assertIn("Name=Modern Chromium (Remote)", desktop)
        self.assertIn("Name[ru]=", desktop)
        self.assertIn("Name[hy]=", desktop)
        self.assertIn("Comment[ru]=", desktop)
        self.assertIn("Comment[hy]=", desktop)
        self.assertIn("Exec=/usr/local/bin/remote-chromium %U", desktop)


if __name__ == "__main__":
    unittest.main()
