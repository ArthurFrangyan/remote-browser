"""Guided, progressive-disclosure trilingual desktop GUI (GTK3 with Tkinter fallback) for remote-browser.

- Default language is English ('en') with instant 1-click EN / RU / HY switching in the header bar.
- Clear Role Switcher (1. Browser Host PC | 2. Client Raspberry Pi) + Step 1 -> Step 2 "What To Do" card.
- Displays copy-ready Host Address (user@hostname.local) and LAN IP once Host setup is ready.
- Plain helper hints under every input, ONE obvious primary button, advanced actions in More Options.
- Prefers passwordless `sudo -n` (default Raspberry Pi OS) before falling back to `pkexec`.
- Pure Python 3.6+ stdlib + optional pre-installed GTK3 (`gi`) or Tkinter (`tkinter`).
"""

import atexit
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from typing import Dict, List, Optional, Tuple

from . import BUNDLE_CLI_BYTES, BUNDLE_PATH, __version__
from .client_setup import read_client_config
from .i18n import LANG_BUTTON_LABELS, SUPPORTED_LANGS, load_saved_lang, normalize_lang, save_lang, tr
from .options import (
    HOST_TOGGLE_OPTIONS,
    default_browser_id,
    default_host_options,
    enabled_browser_options,
    host_options_from_meta,
    host_options_to_cli_flags,
    should_show_browser_picker,
)
from .selfinstall import inspect_installed, version_tuple
from .sysutils import detect_arch, parse_os_release, resolve_user_home


def detect_host_address(uname):
    # type: (str) -> Tuple[str, str]
    """Return ('user@hostname.local', 'lan_ip') without sending network traffic."""
    host = socket.gethostname().split(".", 1)[0] or "linux-pc"
    host_addr = "{}@{}.local".format(uname or "user", host)
    lan_ip = "(check router / ip addr)"
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("192.0.2.1", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            lan_ip = ip
    except OSError:
        pass
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
    return host_addr, lan_ip


class RemoteBrowserController(object):
    """Bridge between the desktop GUI and the scriptable remote-browser CLI engine."""

    def __init__(self, root_dir="/"):
        # type: (str) -> None
        self.root_dir = root_dir
        self._nopasswd_sudo = None  # type: Optional[bool]
        self._temp_cli = None  # type: Optional[str]

    def has_passwordless_sudo(self):
        # type: () -> bool
        if self._nopasswd_sudo is not None:
            return self._nopasswd_sudo
        if self.root_dir != "/" or (hasattr(os, "geteuid") and os.geteuid() == 0):
            self._nopasswd_sudo = True
        elif shutil.which("sudo"):
            try:
                proc = subprocess.run(
                    ["sudo", "-n", "true"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    universal_newlines=True,
                    timeout=3,
                )
                self._nopasswd_sudo = proc.returncode == 0
            except (OSError, subprocess.SubprocessError):
                self._nopasswd_sudo = False
        else:
            self._nopasswd_sudo = False
        return self._nopasswd_sudo

    def cli_executable(self):
        # type: () -> List[str]
        if BUNDLE_PATH and os.path.isfile(str(BUNDLE_PATH)):
            return [sys.executable, "-B", str(BUNDLE_PATH)]
        if BUNDLE_CLI_BYTES:
            if not self._temp_cli or not os.path.isfile(self._temp_cli):
                fd, tmp = tempfile.mkstemp(prefix="remote-browser-cli-", suffix=".sh")
                with os.fdopen(fd, "wb") as fh:
                    fh.write(BUNDLE_CLI_BYTES)
                os.chmod(tmp, 0o700)
                self._temp_cli = tmp
                atexit.register(self._cleanup_temp_cli)
            return [sys.executable, "-B", self._temp_cli]
        for cand in (
            os.path.join(self.root_dir, "usr", "local", "bin", "remote-browser"),
            os.path.join(self.root_dir, "usr", "bin", "remote-browser"),
        ):
            if os.path.isfile(cand):
                return [sys.executable, "-B", cand]
        here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
        src_launcher = os.path.join(here, "remote-browser")
        if os.path.isfile(src_launcher):
            return [sys.executable, "-B", src_launcher]
        return [sys.executable, "-B", os.path.realpath(sys.argv[0])]

    def _cleanup_temp_cli(self):
        # type: () -> None
        if self._temp_cli and os.path.isfile(self._temp_cli):
            try:
                os.unlink(self._temp_cli)
            except OSError:
                pass
            self._temp_cli = None

    def wrap_privileged(self, cmd):
        # type: (List[str]) -> List[str]
        if self.root_dir != "/" or (hasattr(os, "geteuid") and os.geteuid() == 0):
            return cmd
        if self.has_passwordless_sudo():
            return ["sudo", "-n"] + cmd
        if shutil.which("pkexec"):
            return ["pkexec"] + cmd
        if shutil.which("sudo"):
            return ["sudo", "-n"] + cmd
        return cmd

    def get_state(self):
        # type: () -> Dict[str, object]
        uname = os.environ.get("SUDO_USER") or os.environ.get("USER") or "pi"
        home = resolve_user_home(uname, root_dir=self.root_dir)
        cfg_dir = os.path.join(home, ".config", "remote-browser")
        host_json = os.path.join(cfg_dir, "host.json")
        _, client_cfg = read_client_config(client_user=uname, root_dir=self.root_dir)

        is_host = os.path.isfile(host_json) or (not client_cfg and detect_arch() in ("x86_64", "amd64"))
        host_seats = []  # type: List[int]
        host_meta = None  # type: Optional[Dict[str, object]]
        if os.path.isfile(host_json):
            try:
                with open(host_json, "r", encoding="utf-8") as fh:
                    host_meta = json.load(fh)
                host_seats = list(host_meta.get("seats", [1]))  # type: ignore
            except (OSError, ValueError):
                host_seats = [1]
                host_meta = None

        os_rel = parse_os_release(root_dir=self.root_dir)
        host_options = host_options_from_meta(host_meta)
        browser_choices = enabled_browser_options(os_rel=os_rel)
        show_browser_picker = should_show_browser_picker(os_rel=os_rel)

        inst = inspect_installed("remote-browser", "remote_browser", root_dir=self.root_dir)
        layout = str(inst.get("layout", "none"))
        old_ver = str(inst.get("version", ""))
        needs_install = layout in ("none", "legacy") or (
            layout == "single-file" and version_tuple(__version__) > version_tuple(old_ver)
        )

        launcher_bin = shutil.which("remote-chromium") or (
            os.path.join(self.root_dir, "usr", "local", "bin", "remote-chromium")
            if os.path.isfile(os.path.join(self.root_dir, "usr", "local", "bin", "remote-chromium"))
            else ""
        )

        host_addr, lan_ip = detect_host_address(uname)

        return {
            "user": uname,
            "is_host": is_host,
            "host_configured": os.path.isfile(host_json),
            "host_seats": host_seats,
            "host_options": host_options,
            "browser_choices": browser_choices,
            "show_browser_picker": show_browser_picker,
            "host_addr": host_addr,
            "lan_ip": lan_ip,
            "client_configured": bool(client_cfg),
            "client_cfg": client_cfg,
            "launcher_bin": launcher_bin,
            "layout": layout,
            "installed_version": old_ver,
            "bundled_version": __version__,
            "needs_install": needs_install,
            "has_bundle": bool(BUNDLE_PATH or BUNDLE_CLI_BYTES),
        }

    def run_cli(self, sub_args, privileged=False, timeout=900):
        # type: (List[str], bool, int) -> Tuple[bool, str, str]
        cmd = self.cli_executable() + ["--no-color"] + sub_args
        if self.root_dir != "/":
            cmd.extend(["--root", self.root_dir])
        full = self.wrap_privileged(cmd) if privileged else cmd
        used_pkexec = bool(full and full[0] == "pkexec")
        env = os.environ.copy()
        env["NO_COLOR"] = "1"
        try:
            proc = subprocess.run(
                full,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                timeout=timeout,
                env=env,
            )
        except subprocess.TimeoutExpired:
            return False, "timeout", "Command timed out."
        except OSError as exc:
            return False, "oserror", str(exc)

        out = (proc.stdout or "").strip()
        if used_pkexec and proc.returncode in (126, 127):
            return False, "cancelled", out
        return proc.returncode == 0, ("ok" if proc.returncode == 0 else "error"), out

    def run_host_install(self, seats, vnc_password, host_opts=None):
        # type: (int, str, Optional[Dict[str, object]]) -> Tuple[bool, str, str]
        pw_file = ""
        try:
            merged = default_host_options()
            if isinstance(host_opts, dict):
                merged.update(host_opts)
            merged["seats"] = int(seats)
            args = ["host", "install"] + host_options_to_cli_flags(merged) + ["--yes"]
            if vnc_password:
                fd, pw_file = tempfile.mkstemp(prefix="remote-browser-pw-")
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(vnc_password + "\n")
                os.chmod(pw_file, 0o600)
                args.extend(["--vnc-password-file", pw_file])
            return self.run_cli(args, privileged=True, timeout=1200)
        finally:
            if pw_file and os.path.isfile(pw_file):
                try:
                    os.unlink(pw_file)
                except OSError:
                    pass


def _run_gtk(controller, initial_lang):
    # type: (RemoteBrowserController, str) -> int
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk

    class AppWindow(Gtk.Window):
        def __init__(self):
            Gtk.Window.__init__(self, title=tr(initial_lang, "app_title"))
            self.set_default_size(680, 640)
            self.set_border_width(14)
            self.set_position(Gtk.WindowPosition.CENTER)
            self.lang = normalize_lang(initial_lang)
            self.busy = False
            self._switching_role = False
            self.state = controller.get_state()
            self.view_role = "host" if bool(self.state["is_host"]) else "client"
            self.lang_buttons = {}  # type: Dict[str, Gtk.ToggleButton]

            root_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
            self.add(root_box)

            # Header with instant EN | RU | HY switcher
            hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            self.lbl_title = Gtk.Label(xalign=0)
            self.lbl_sub = Gtk.Label(xalign=0)
            self.lbl_sub.set_line_wrap(True)
            tbox.pack_start(self.lbl_title, False, False, 0)
            tbox.pack_start(self.lbl_sub, False, False, 0)
            hdr.pack_start(tbox, True, True, 0)

            lbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            lbox.get_style_context().add_class("linked")
            for code in SUPPORTED_LANGS:
                btn = Gtk.ToggleButton(label=code.upper())
                btn.set_tooltip_text(LANG_BUTTON_LABELS[code])
                btn.set_active(code == self.lang)
                btn.connect("toggled", self._on_lang_toggled, code)
                lbox.pack_start(btn, False, False, 0)
                self.lang_buttons[code] = btn
            hdr.pack_end(lbox, False, False, 0)
            root_box.pack_start(hdr, False, False, 0)
            root_box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)

            # Role Switcher (Step 1 Host PC | Step 2 Pi Client)
            role_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            role_box.get_style_context().add_class("linked")
            self.btn_role_host = Gtk.ToggleButton()
            self.btn_role_client = Gtk.ToggleButton()
            self.btn_role_host.set_active(self.view_role == "host")
            self.btn_role_client.set_active(self.view_role == "client")
            self.btn_role_host.connect("toggled", self._on_role_toggled, "host")
            self.btn_role_client.connect("toggled", self._on_role_toggled, "client")
            role_box.pack_start(self.btn_role_host, True, True, 0)
            role_box.pack_start(self.btn_role_client, True, True, 0)
            root_box.pack_start(role_box, False, False, 0)

            # Clear "What To Do" Guide Card (selectable text so user can copy Host Address!)
            self.guide_frame = Gtk.Frame()
            gbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            gbox.set_border_width(10)
            self.lbl_guide = Gtk.Label(xalign=0)
            self.lbl_guide.set_line_wrap(True)
            self.lbl_guide.set_selectable(True)
            gbox.pack_start(self.lbl_guide, False, False, 0)
            self.guide_frame.add(gbox)
            root_box.pack_start(self.guide_frame, False, False, 0)

            # Status Summary Card
            self.status_frame = Gtk.Frame()
            sgrid = Gtk.Grid(column_spacing=12, row_spacing=4)
            sgrid.set_border_width(8)
            self.status_frame.add(sgrid)
            self.stat_labels = {}  # type: Dict[str, Tuple[Gtk.Label, Gtk.Label]]
            for idx, key in enumerate(("lbl_role", "lbl_setup", "lbl_cli")):
                kl = Gtk.Label(xalign=0)
                vl = Gtk.Label(xalign=0)
                vl.set_line_wrap(True)
                sgrid.attach(kl, 0, idx, 1, 1)
                sgrid.attach(vl, 1, idx, 1, 1)
                self.stat_labels[key] = (kl, vl)
            root_box.pack_start(self.status_frame, False, False, 0)

            # Setup Options (Host panel + Client panel with plain helper hints)
            self.opt_frame = Gtk.Frame()
            opt_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            opt_outer.set_border_width(10)
            self.opt_frame.add(opt_outer)

            # Host form
            self.host_grid = Gtk.Grid(column_spacing=10, row_spacing=4)
            self.lbl_seats = Gtk.Label(xalign=0)
            self.spin_seats = Gtk.SpinButton.new_with_range(1, 8, 1)
            self.spin_seats.set_value(len(self.state["host_seats"]) or 1)
            self.hint_seats = Gtk.Label(xalign=0)
            self.hint_seats.set_line_wrap(True)
            self.hint_seats.get_style_context().add_class("dim-label")

            self.lbl_pw = Gtk.Label(xalign=0)
            self.ent_pw = Gtk.Entry()
            self.ent_pw.set_visibility(False)
            self.hint_pw = Gtk.Label(xalign=0)
            self.hint_pw.set_line_wrap(True)
            self.hint_pw.get_style_context().add_class("dim-label")

            self.host_grid.attach(self.lbl_seats, 0, 0, 1, 1)
            self.host_grid.attach(self.spin_seats, 1, 0, 1, 1)
            self.host_grid.attach(self.hint_seats, 0, 1, 2, 1)
            self.host_grid.attach(self.lbl_pw, 0, 2, 1, 1)
            self.host_grid.attach(self.ent_pw, 1, 2, 1, 1)
            self.host_grid.attach(self.hint_pw, 0, 3, 2, 1)

            # Collapsible Advanced Host Options (auto-hides browser picker when only 1 option is active!)
            self.host_adv_expander = Gtk.Expander()
            self.host_adv_expander.set_expanded(False)
            adv_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            adv_box.set_margin_top(6)

            self.host_browser_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.lbl_hbrowser = Gtk.Label(xalign=0)
            self.cmb_hbrowser = Gtk.ComboBoxText()
            self.host_browser_row.pack_start(self.lbl_hbrowser, False, False, 0)
            self.host_browser_row.pack_start(self.cmb_hbrowser, True, True, 0)
            adv_box.pack_start(self.host_browser_row, False, False, 0)

            self.host_toggle_checks = {}  # type: Dict[str, Gtk.CheckButton]
            saved_hopts = self.state.get("host_options", default_host_options())
            for item in HOST_TOGGLE_OPTIONS:
                tkey = str(item["key"])
                cb = Gtk.CheckButton()
                cb.set_active(bool(saved_hopts.get(tkey, item["default"])))  # type: ignore
                adv_box.pack_start(cb, False, False, 0)
                self.host_toggle_checks[tkey] = cb

            self.btn_host_reset = Gtk.Button()
            self.btn_host_reset.set_halign(Gtk.Align.START)
            self.btn_host_reset.connect("clicked", self._on_host_reset_defaults)
            adv_box.pack_start(self.btn_host_reset, False, False, 2)

            self.host_adv_expander.add(adv_box)
            self.host_grid.attach(self.host_adv_expander, 0, 4, 2, 1)
            opt_outer.pack_start(self.host_grid, False, False, 0)

            # Client form
            self.client_grid = Gtk.Grid(column_spacing=10, row_spacing=4)
            cfg = self.state["client_cfg"]
            self.lbl_chost = Gtk.Label(xalign=0)
            self.ent_chost = Gtk.Entry()
            self.ent_chost.set_hexpand(True)
            self.ent_chost.set_text("{}@{}".format(cfg.get("HOST_USER", "user"), cfg.get("PRIMARY_HOST", "browser-host.local")))
            self.hint_chost = Gtk.Label(xalign=0)
            self.hint_chost.set_line_wrap(True)
            self.hint_chost.get_style_context().add_class("dim-label")

            self.lbl_cip = Gtk.Label(xalign=0)
            self.ent_cip = Gtk.Entry()
            self.ent_cip.set_text(cfg.get("FALLBACK_IP", ""))
            self.hint_cip = Gtk.Label(xalign=0)
            self.hint_cip.set_line_wrap(True)
            self.hint_cip.get_style_context().add_class("dim-label")

            self.lbl_cseat = Gtk.Label(xalign=0)
            self.spin_cseat = Gtk.SpinButton.new_with_range(1, 8, 1)
            self.spin_cseat.set_value(int(cfg.get("SEAT", "1") or "1"))
            self.hint_cseat = Gtk.Label(xalign=0)
            self.hint_cseat.set_line_wrap(True)
            self.hint_cseat.get_style_context().add_class("dim-label")

            self.lbl_cprof = Gtk.Label(xalign=0)
            self.cmb_cprof = Gtk.ComboBoxText()
            self.lbl_caud = Gtk.Label(xalign=0)
            self.cmb_caud = Gtk.ComboBoxText()

            self.client_grid.attach(self.lbl_chost, 0, 0, 1, 1)
            self.client_grid.attach(self.ent_chost, 1, 0, 1, 1)
            self.client_grid.attach(self.hint_chost, 0, 1, 2, 1)
            self.client_grid.attach(self.lbl_cip, 0, 2, 1, 1)
            self.client_grid.attach(self.ent_cip, 1, 2, 1, 1)
            self.client_grid.attach(self.hint_cip, 0, 3, 2, 1)
            self.client_grid.attach(self.lbl_cseat, 0, 4, 1, 1)
            self.client_grid.attach(self.spin_cseat, 1, 4, 1, 1)
            self.client_grid.attach(self.hint_cseat, 0, 5, 2, 1)
            self.client_grid.attach(self.lbl_cprof, 0, 6, 1, 1)
            self.client_grid.attach(self.cmb_cprof, 1, 6, 1, 1)
            self.client_grid.attach(self.lbl_caud, 0, 7, 1, 1)
            self.client_grid.attach(self.cmb_caud, 1, 7, 1, 1)
            opt_outer.pack_start(self.client_grid, False, False, 0)
            root_box.pack_start(self.opt_frame, False, False, 0)

            # ONE big obvious Primary CTA button
            self.btn_primary = Gtk.Button()
            self.btn_primary.set_size_request(-1, 46)
            self.btn_primary.get_style_context().add_class("suggested-action")
            self.btn_primary.connect("clicked", self._on_primary)
            root_box.pack_start(self.btn_primary, False, False, 0)

            # Live feedback bar
            self.lbl_feedback = Gtk.Label(xalign=0)
            self.lbl_feedback.set_line_wrap(True)
            root_box.pack_start(self.lbl_feedback, False, False, 0)

            # Collapsible "More options" expander
            self.more_expander = Gtk.Expander()
            self.more_expander.set_expanded(False)
            more_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            more_box.set_margin_top(6)

            mrow1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.btn_reapply = Gtk.Button()
            self.btn_reapply.connect("clicked", self._on_setup_action)
            self.btn_doctor = Gtk.Button()
            self.btn_doctor.connect("clicked", self._on_doctor)
            self.btn_install = Gtk.Button()
            self.btn_install.connect("clicked", self._on_install_cli)
            mrow1.pack_start(self.btn_reapply, True, True, 0)
            mrow1.pack_start(self.btn_doctor, True, True, 0)
            mrow1.pack_start(self.btn_install, True, True, 0)
            more_box.pack_start(mrow1, False, False, 0)

            mrow2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.btn_uninstall = Gtk.Button()
            self.btn_uninstall.connect("clicked", self._on_uninstall)
            self.btn_refresh = Gtk.Button()
            self.btn_refresh.connect("clicked", lambda _b: self._refresh_state())
            mrow2.pack_start(self.btn_uninstall, True, True, 0)
            mrow2.pack_start(self.btn_refresh, False, False, 0)
            more_box.pack_start(mrow2, False, False, 0)

            self.more_expander.add(more_box)
            root_box.pack_start(self.more_expander, False, False, 0)

            # Collapsible Technical Details / Log
            self.expander = Gtk.Expander()
            self.expander.set_expanded(False)
            sw = Gtk.ScrolledWindow()
            sw.set_min_content_height(120)
            self.log_view = Gtk.TextView()
            self.log_view.set_editable(False)
            self.log_view.set_monospace(True)
            sw.add(self.log_view)
            self.expander.add(sw)
            root_box.pack_start(self.expander, True, True, 0)

            self.connect("destroy", Gtk.main_quit)
            self._apply_language()
            self._refresh_state()

        def _on_lang_toggled(self, btn, code):
            if not btn.get_active():
                if self.lang == code:
                    btn.set_active(True)
                return
            self.lang = save_lang(code)
            for other, obtn in self.lang_buttons.items():
                if other != code and obtn.get_active():
                    obtn.set_active(False)
            self._apply_language()
            self._refresh_state()

        def _on_role_toggled(self, btn, role):
            if self._switching_role:
                return
            if not btn.get_active():
                if self.view_role == role:
                    self._switching_role = True
                    btn.set_active(True)
                    self._switching_role = False
                return
            self._switching_role = True
            self.view_role = role
            self.btn_role_host.set_active(role == "host")
            self.btn_role_client.set_active(role == "client")
            self._switching_role = False
            self._refresh_state()

        def _populate_client_combos(self):
            L = self.lang
            cfg = self.state.get("client_cfg", {})
            cur_p = self.cmb_cprof.get_active()
            if cur_p < 0:
                cur_p = 1 if cfg.get("PROFILE") == "crisp" else 0
            self.cmb_cprof.remove_all()
            self.cmb_cprof.append_text(tr(L, "prof_fast"))
            self.cmb_cprof.append_text(tr(L, "prof_crisp"))
            self.cmb_cprof.set_active(cur_p)

            cur_a = self.cmb_caud.get_active()
            if cur_a < 0:
                aud = cfg.get("AUDIO_MODE", "pcm")
                cur_a = 1 if aud == "opus" else (2 if aud == "off" else 0)
            self.cmb_caud.remove_all()
            self.cmb_caud.append_text(tr(L, "aud_pcm"))
            self.cmb_caud.append_text(tr(L, "aud_opus"))
            self.cmb_caud.append_text(tr(L, "aud_off"))
            self.cmb_caud.set_active(cur_a)

        def _populate_host_browser_combo(self):
            L = self.lang
            choices = self.state.get("browser_choices", [])
            hopts = self.state.get("host_options", default_host_options())
            cur_idx = self.cmb_hbrowser.get_active()
            self.cmb_hbrowser.remove_all()
            selected = 0
            for idx, b in enumerate(choices):  # type: ignore
                tier_key = "tier_" + str(b.get("effective_tier", "default"))
                label = "{} [{}]".format(tr(L, str(b["i18n_label"])), tr(L, tier_key))
                self.cmb_hbrowser.append_text(label)
                if str(b["id"]) == str(hopts.get("browser", default_browser_id())):  # type: ignore
                    selected = idx
            if choices:
                self.cmb_hbrowser.set_active(cur_idx if 0 <= cur_idx < len(choices) else selected)  # type: ignore

        def _on_host_reset_defaults(self, _btn):
            defs = default_host_options()
            for item in HOST_TOGGLE_OPTIONS:
                tkey = str(item["key"])
                self.host_toggle_checks[tkey].set_active(bool(defs[tkey]))
            if self.state.get("browser_choices"):
                self.cmb_hbrowser.set_active(0)

        def _collect_host_options(self):
            opts = default_host_options()
            for item in HOST_TOGGLE_OPTIONS:
                tkey = str(item["key"])
                opts[tkey] = bool(self.host_toggle_checks[tkey].get_active())
            choices = self.state.get("browser_choices", [])
            idx = self.cmb_hbrowser.get_active()
            if choices and 0 <= idx < len(choices):  # type: ignore
                opts["browser"] = str(choices[idx]["id"])  # type: ignore
            return opts

        def _apply_language(self):
            L = self.lang
            self.set_title("{} v{}".format(tr(L, "app_title"), __version__))
            self.lbl_title.set_markup("<b><big>{}</big></b>  <small>v{}</small>".format(tr(L, "app_title"), __version__))
            self.lbl_sub.set_text(tr(L, "app_subtitle"))
            self.btn_role_host.set_label(tr(L, "role_tab_host"))
            self.btn_role_client.set_label(tr(L, "role_tab_client"))
            self.guide_frame.set_label(" " + tr(L, "guide_heading") + " ")
            self.status_frame.set_label(" " + tr(L, "status_heading") + " ")
            self.opt_frame.set_label(" " + tr(L, "settings_heading") + " ")
            for key, (kl, _) in self.stat_labels.items():
                kl.set_markup("<b>{}</b>".format(tr(L, key)))
            self.lbl_seats.set_text(tr(L, "lbl_host_seats"))
            self.hint_seats.set_markup("<small>{}</small>".format(GLib.markup_escape_text(tr(L, "hint_host_seats"))))
            self.lbl_pw.set_text(tr(L, "lbl_host_passwd"))
            self.hint_pw.set_markup("<small>{}</small>".format(GLib.markup_escape_text(tr(L, "hint_host_passwd"))))
            self.host_adv_expander.set_label(tr(L, "adv_options_title"))
            self.lbl_hbrowser.set_text(tr(L, "lbl_host_browser"))
            for item in HOST_TOGGLE_OPTIONS:
                tkey = str(item["key"])
                cb = self.host_toggle_checks[tkey]
                cb.set_label(tr(L, str(item["i18n_label"])))
                cb.set_tooltip_text(tr(L, str(item["i18n_hint"])))
            self.btn_host_reset.set_label(tr(L, "btn_reset_defaults"))
            self._populate_host_browser_combo()
            self.lbl_chost.set_text(tr(L, "lbl_client_host"))
            self.hint_chost.set_markup("<small>{}</small>".format(GLib.markup_escape_text(tr(L, "hint_client_host"))))
            self.lbl_cip.set_text(tr(L, "lbl_client_fallback"))
            self.hint_cip.set_markup("<small>{}</small>".format(GLib.markup_escape_text(tr(L, "hint_client_fallback"))))
            self.lbl_cseat.set_text(tr(L, "lbl_client_seat"))
            self.hint_cseat.set_markup("<small>{}</small>".format(GLib.markup_escape_text(tr(L, "hint_client_seat"))))
            self.lbl_cprof.set_text(tr(L, "lbl_client_profile"))
            self.lbl_caud.set_text(tr(L, "lbl_client_audio"))
            self._populate_client_combos()
            self.btn_doctor.set_label(tr(L, "btn_doctor"))
            self.btn_uninstall.set_label(tr(L, "btn_uninstall"))
            self.btn_refresh.set_label(tr(L, "btn_refresh"))
            self.more_expander.set_label(tr(L, "more_options"))
            self.expander.set_label(tr(L, "details_title"))
            if not self.busy:
                self.lbl_feedback.set_text(tr(L, "ready_hint"))

        def _refresh_state(self):
            L = self.lang
            self.state = controller.get_state()
            st = self.state
            viewing_host = self.view_role == "host"

            self.stat_labels["lbl_role"][1].set_text(tr(L, "role_host" if viewing_host else "role_client"))
            if st["layout"] == "deb":
                cli_txt = tr(L, "val_installed_deb", ver=st["installed_version"] or st["bundled_version"])
            elif st["layout"] == "none":
                cli_txt = tr(L, "val_not_installed")
            elif st["layout"] == "legacy":
                cli_txt = tr(L, "val_legacy", new=st["bundled_version"])
            elif st["needs_install"]:
                cli_txt = tr(L, "val_outdated_v", old=st["installed_version"], new=st["bundled_version"])
            else:
                cli_txt = tr(L, "val_installed_v", ver=st["installed_version"] or st["bundled_version"])
            self.stat_labels["lbl_cli"][1].set_text(cli_txt)

            if viewing_host:
                self.host_grid.show()
                self.host_browser_row.set_visible(bool(st.get("show_browser_picker")))
                self.client_grid.hide()
                if st["host_configured"]:
                    seats_n = len(st["host_seats"]) or 1
                    self.stat_labels["lbl_setup"][1].set_text(tr(L, "val_configured_host", seats=seats_n))
                    self.lbl_guide.set_text(
                        tr(L, "guide_host_ready", seats=seats_n, host_addr=st["host_addr"], lan_ip=st["lan_ip"])
                    )
                    self.btn_primary.set_label(tr(L, "btn_doctor"))
                    self.btn_reapply.set_label(tr(L, "btn_update_host"))
                    self.btn_reapply.show()
                else:
                    self.stat_labels["lbl_setup"][1].set_text(tr(L, "val_not_configured"))
                    self.lbl_guide.set_text(tr(L, "guide_host_before"))
                    self.btn_primary.set_label(tr(L, "btn_setup_host"))
                    self.btn_reapply.hide()
            else:
                self.host_grid.hide()
                self.client_grid.show()
                if st["client_configured"]:
                    cfg = st["client_cfg"]
                    hdisp = "{}@{}".format(cfg.get("HOST_USER", "user"), cfg.get("PRIMARY_HOST", ""))
                    sdisp = cfg.get("SEAT", "1")
                    self.stat_labels["lbl_setup"][1].set_text(
                        tr(L, "val_configured_client", host=hdisp, seat=sdisp)
                    )
                    self.lbl_guide.set_text(tr(L, "guide_client_ready", host=hdisp, seat=sdisp))
                    self.btn_primary.set_label(tr(L, "btn_launch"))
                    self.btn_reapply.set_label(tr(L, "btn_update_client"))
                    self.btn_reapply.show()
                else:
                    self.stat_labels["lbl_setup"][1].set_text(tr(L, "val_not_configured"))
                    self.lbl_guide.set_text(tr(L, "guide_client_before"))
                    self.btn_primary.set_label(tr(L, "btn_setup_client"))
                    self.btn_reapply.hide()

            show_install = bool(st["has_bundle"]) and st["layout"] != "deb"
            self.btn_install.set_label(
                tr(L, "btn_update" if st["layout"] != "none" else "btn_install", ver=st["bundled_version"])
            )
            self.btn_install.set_visible(show_install)
            self.btn_install.set_sensitive((not self.busy) and show_install)

        def _set_busy(self, busy):
            self.busy = busy
            for b in (
                self.btn_role_host,
                self.btn_role_client,
                self.btn_primary,
                self.btn_reapply,
                self.btn_doctor,
                self.btn_install,
                self.btn_uninstall,
                self.btn_refresh,
            ):
                b.set_sensitive(not busy)
            if busy:
                self.lbl_feedback.set_text(tr(self.lang, "working"))

        def _confirm(self, title_key, msg_key):
            dlg = Gtk.MessageDialog(
                transient_for=self,
                flags=0,
                message_type=Gtk.MessageType.QUESTION,
                buttons=Gtk.ButtonsType.NONE,
                text=tr(self.lang, title_key),
            )
            dlg.format_secondary_text(tr(self.lang, msg_key))
            dlg.add_button(tr(self.lang, "btn_cancel"), Gtk.ResponseType.CANCEL)
            dlg.add_button(tr(self.lang, "btn_yes"), Gtk.ResponseType.OK)
            resp = dlg.run()
            dlg.destroy()
            return resp == Gtk.ResponseType.OK

        def _run_bg(self, fn):
            self._set_busy(True)

            def worker():
                ok, status, output = fn()
                GLib.idle_add(self._on_done, ok, status, output)

            threading.Thread(target=worker, daemon=True).start()

        def _on_done(self, ok, status, output):
            self._set_busy(False)
            self.log_view.get_buffer().set_text(output or "")
            if status == "cancelled":
                self.lbl_feedback.set_text(tr(self.lang, "auth_cancelled"))
            elif ok:
                self.lbl_feedback.set_text(tr(self.lang, "done_ok"))
            else:
                self.lbl_feedback.set_text(tr(self.lang, "done_err"))
                self.expander.set_expanded(True)
            self._refresh_state()

        def _on_primary(self, _btn):
            if self.view_role == "host":
                if self.state.get("host_configured"):
                    self._on_doctor(_btn)
                else:
                    self._on_setup_action(_btn)
            else:
                if self.state.get("client_configured") and self.state.get("launcher_bin"):
                    self._on_launch(_btn)
                else:
                    self._on_setup_action(_btn)

        def _on_setup_action(self, _btn):
            if self.view_role == "host":
                seats = int(self.spin_seats.get_value())
                pw = self.ent_pw.get_text().strip()
                if pw and len(pw) < 6:
                    self.lbl_feedback.set_text(tr(self.lang, "err_short_passwd"))
                    return
                if not self._confirm("confirm_host_title", "confirm_host_msg"):
                    return
                chosen_opts = self._collect_host_options()
                self._run_bg(lambda: controller.run_host_install(seats, pw, host_opts=chosen_opts))
            else:
                host = self.ent_chost.get_text().strip() or "user@browser-host.local"
                fb = self.ent_cip.get_text().strip()
                seat = int(self.spin_cseat.get_value())
                prof = "crisp" if self.cmb_cprof.get_active() == 1 else "fast"
                aud_i = self.cmb_caud.get_active()
                aud = "opus" if aud_i == 1 else ("off" if aud_i == 2 else "pcm")
                args = ["client", "install", "--host", host, "--seat", str(seat), "--profile", prof, "--audio", aud, "--yes"]
                if fb:
                    args.extend(["--fallback-ip", fb])
                self._run_bg(lambda: controller.run_cli(args, privileged=False, timeout=600))

        def _on_doctor(self, _btn):
            self.expander.set_expanded(True)
            mode = "host" if self.view_role == "host" else "client"
            self._run_bg(lambda: controller.run_cli(["doctor", "--mode", mode], privileged=False, timeout=60))

        def _on_install_cli(self, _btn):
            self._run_bg(lambda: controller.run_cli(["install-cli", "--yes"], privileged=True, timeout=60))

        def _on_launch(self, _btn):
            launcher = str(self.state.get("launcher_bin", ""))
            if launcher and os.path.isfile(launcher):
                try:
                    subprocess.Popen([launcher])
                except OSError:
                    pass

        def _on_uninstall(self, _btn):
            if not self._confirm("confirm_uninstall_title", "confirm_uninstall_msg"):
                return
            mode = "host" if self.view_role == "host" else "client"
            self._run_bg(lambda: controller.run_cli(["uninstall", "--mode", mode, "--yes"], privileged=(mode == "host"), timeout=120))

    win = AppWindow()
    win.show_all()
    win._refresh_state()
    Gtk.main()
    return 0


def _run_tk(controller, initial_lang):
    # type: (RemoteBrowserController, str) -> int
    import tkinter as tk
    from tkinter import messagebox, scrolledtext, ttk

    root = tk.Tk()
    root.geometry("690x660")
    lang_var = tk.StringVar(value=normalize_lang(initial_lang))
    busy = [False]
    state = controller.get_state()
    view_role = ["host" if bool(state["is_host"]) else "client"]
    more_open = [False]

    top = ttk.Frame(root, padding=12)
    top.pack(fill="both", expand=True)

    hdr = ttk.Frame(top)
    hdr.pack(fill="x", pady=(0, 6))
    tcol = ttk.Frame(hdr)
    tcol.pack(side="left", fill="x", expand=True)
    lbl_title = ttk.Label(tcol, font=("TkDefaultFont", 13, "bold"))
    lbl_title.pack(anchor="w")
    lbl_sub = ttk.Label(tcol, wraplength=470)
    lbl_sub.pack(anchor="w")
    lcol = ttk.Frame(hdr)
    lcol.pack(side="right")

    # Role Switcher
    role_bar = ttk.Frame(top)
    role_bar.pack(fill="x", pady=(0, 6))
    btn_role_host = tk.Button(role_bar, pady=4, cursor="hand2")
    btn_role_client = tk.Button(role_bar, pady=4, cursor="hand2")
    btn_role_host.pack(side="left", fill="x", expand=True, padx=(0, 2))
    btn_role_client.pack(side="left", fill="x", expand=True, padx=(2, 0))

    # Guide Card (read-only Text widget so user can select & copy Host Address easily)
    guide_frame = ttk.LabelFrame(top, padding=8)
    guide_frame.pack(fill="x", pady=(0, 6))
    guide_txt = tk.Text(guide_frame, height=5, wrap="word", relief="flat", bg="#f5f5f5", font=("TkDefaultFont", 9))
    guide_txt.pack(fill="x")
    guide_txt.configure(state="disabled")

    # Status Card
    sframe = ttk.LabelFrame(top, padding=8)
    sframe.pack(fill="x", pady=(0, 6))
    stat_labels = {}  # type: Dict[str, Tuple[ttk.Label, ttk.Label]]
    for idx, key in enumerate(("lbl_role", "lbl_setup", "lbl_cli")):
        kl = ttk.Label(sframe, font=("TkDefaultFont", 9, "bold"))
        vl = ttk.Label(sframe, wraplength=440)
        kl.grid(row=idx, column=0, sticky="w", padx=(0, 12), pady=1)
        vl.grid(row=idx, column=1, sticky="w", pady=1)
        stat_labels[key] = (kl, vl)

    # Setup Options
    oframe = ttk.LabelFrame(top, padding=8)
    oframe.pack(fill="x", pady=(0, 6))

    host_frm = ttk.Frame(oframe)
    lbl_seats = ttk.Label(host_frm)
    seats_var = tk.StringVar(value=str(len(state["host_seats"]) or 1))
    ent_seats = ttk.Spinbox(host_frm, from_=1, to=8, textvariable=seats_var, width=8)
    hint_seats = ttk.Label(host_frm, wraplength=600, foreground="#555555")
    lbl_pw = ttk.Label(host_frm)
    pw_var = tk.StringVar()
    ent_pw = ttk.Entry(host_frm, textvariable=pw_var, show="*", width=30)
    hint_pw = ttk.Label(host_frm, wraplength=600, foreground="#555555")
    lbl_seats.grid(row=0, column=0, sticky="w", padx=(0, 10))
    ent_seats.grid(row=0, column=1, sticky="w")
    hint_seats.grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 6))
    lbl_pw.grid(row=2, column=0, sticky="w", padx=(0, 10))
    ent_pw.grid(row=2, column=1, sticky="ew")
    hint_pw.grid(row=3, column=0, columnspan=2, sticky="w")

    # Collapsible Advanced Host Options (Tkinter) — browser picker auto-hides when only 1 option is active
    adv_open = [False]
    adv_wrap = ttk.Frame(host_frm)
    adv_wrap.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(6, 0))
    btn_adv_toggle = ttk.Button(adv_wrap)
    btn_adv_toggle.pack(anchor="w")
    adv_inner = ttk.Frame(adv_wrap, padding=(6, 4, 0, 0))

    hbrowser_row = ttk.Frame(adv_inner)
    lbl_hbrowser = ttk.Label(hbrowser_row)
    hbrowser_var = tk.StringVar(value=str(state.get("host_options", default_host_options()).get("browser", default_browser_id())))
    cmb_hbrowser = ttk.Combobox(hbrowser_row, textvariable=hbrowser_var, state="readonly", width=36)
    lbl_hbrowser.pack(side="left", padx=(0, 8))
    cmb_hbrowser.pack(side="left", fill="x", expand=True)

    tk_host_toggle_vars = {}  # type: Dict[str, tk.BooleanVar]
    tk_host_toggle_checks = {}  # type: Dict[str, ttk.Checkbutton]
    saved_tk_hopts = state.get("host_options", default_host_options())
    for item in HOST_TOGGLE_OPTIONS:
        tkey = str(item["key"])
        bv = tk.BooleanVar(value=bool(saved_tk_hopts.get(tkey, item["default"])))  # type: ignore
        cb = ttk.Checkbutton(adv_inner, variable=bv)
        cb.pack(anchor="w", pady=1)
        tk_host_toggle_vars[tkey] = bv
        tk_host_toggle_checks[tkey] = cb

    def reset_tk_host_defaults():
        defs = default_host_options()
        for item in HOST_TOGGLE_OPTIONS:
            tkey = str(item["key"])
            tk_host_toggle_vars[tkey].set(bool(defs[tkey]))
        hbrowser_var.set(str(defs["browser"]))

    btn_host_reset = ttk.Button(adv_inner, command=reset_tk_host_defaults)
    btn_host_reset.pack(anchor="w", pady=(4, 0))

    def update_adv_btn():
        L = lang_var.get()
        btn_adv_toggle.configure(text=tr(L, "adv_options_open" if adv_open[0] else "adv_options_closed"))

    def toggle_adv():
        adv_open[0] = not adv_open[0]
        if adv_open[0]:
            adv_inner.pack(fill="x", pady=(4, 0))
        else:
            adv_inner.pack_forget()
        update_adv_btn()

    btn_adv_toggle.configure(command=toggle_adv)

    client_frm = ttk.Frame(oframe)
    cfg = state["client_cfg"]
    lbl_chost = ttk.Label(client_frm)
    chost_var = tk.StringVar(value="{}@{}".format(cfg.get("HOST_USER", "user"), cfg.get("PRIMARY_HOST", "browser-host.local")))
    ent_chost = ttk.Entry(client_frm, textvariable=chost_var, width=32)
    hint_chost = ttk.Label(client_frm, wraplength=600, foreground="#555555")
    lbl_cip = ttk.Label(client_frm)
    cip_var = tk.StringVar(value=cfg.get("FALLBACK_IP", ""))
    ent_cip = ttk.Entry(client_frm, textvariable=cip_var, width=22)
    hint_cip = ttk.Label(client_frm, wraplength=600, foreground="#555555")
    lbl_cseat = ttk.Label(client_frm)
    cseat_var = tk.StringVar(value=str(cfg.get("SEAT", "1") or "1"))
    ent_cseat = ttk.Spinbox(client_frm, from_=1, to=8, textvariable=cseat_var, width=8)
    hint_cseat = ttk.Label(client_frm, wraplength=600, foreground="#555555")
    lbl_cprof = ttk.Label(client_frm)
    cprof_var = tk.StringVar(value=cfg.get("PROFILE", "fast"))
    cmb_cprof = ttk.Combobox(client_frm, textvariable=cprof_var, values=("fast", "crisp"), state="readonly", width=18)
    lbl_caud = ttk.Label(client_frm)
    caud_var = tk.StringVar(value=cfg.get("AUDIO_MODE", "pcm"))
    cmb_caud = ttk.Combobox(client_frm, textvariable=caud_var, values=("pcm", "opus", "off"), state="readonly", width=18)

    lbl_chost.grid(row=0, column=0, sticky="w", padx=(0, 10))
    ent_chost.grid(row=0, column=1, sticky="ew")
    hint_chost.grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 4))
    lbl_cip.grid(row=2, column=0, sticky="w", padx=(0, 10))
    ent_cip.grid(row=2, column=1, sticky="ew")
    hint_cip.grid(row=3, column=0, columnspan=2, sticky="w", pady=(0, 4))
    lbl_cseat.grid(row=4, column=0, sticky="w", padx=(0, 10))
    ent_cseat.grid(row=4, column=1, sticky="w")
    hint_cseat.grid(row=5, column=0, columnspan=2, sticky="w", pady=(0, 4))
    lbl_cprof.grid(row=6, column=0, sticky="w", padx=(0, 10))
    cmb_cprof.grid(row=6, column=1, sticky="w")
    lbl_caud.grid(row=7, column=0, sticky="w", padx=(0, 10))
    cmb_caud.grid(row=7, column=1, sticky="w")

    # ONE big primary CTA button
    btn_primary = tk.Button(
        top,
        font=("TkDefaultFont", 10, "bold"),
        bg="#1976d2",
        fg="white",
        activebackground="#1565c0",
        activeforeground="white",
        pady=8,
        cursor="hand2",
    )
    btn_primary.pack(fill="x", pady=(2, 4))

    lbl_feedback = ttk.Label(top, wraplength=640)
    lbl_feedback.pack(fill="x", pady=(2, 4))

    # Collapsible More Options
    more_wrap = ttk.Frame(top)
    more_wrap.pack(fill="x", pady=(0, 4))
    btn_more_toggle = ttk.Button(more_wrap)
    btn_more_toggle.pack(anchor="w")
    more_inner = ttk.Frame(more_wrap)

    mrow1 = ttk.Frame(more_inner)
    mrow1.pack(fill="x", pady=3)
    btn_reapply = ttk.Button(mrow1)
    btn_doctor = ttk.Button(mrow1)
    btn_install = ttk.Button(mrow1)

    mrow2 = ttk.Frame(more_inner)
    mrow2.pack(fill="x", pady=3)
    btn_uninstall = ttk.Button(mrow2)
    btn_uninstall.pack(side="left", fill="x", expand=True, padx=(0, 4))
    btn_refresh = ttk.Button(mrow2)
    btn_refresh.pack(side="left", padx=(4, 0))

    def update_more_btn():
        L = lang_var.get()
        btn_more_toggle.configure(text=tr(L, "more_options_open" if more_open[0] else "more_options_closed"))

    def toggle_more():
        more_open[0] = not more_open[0]
        if more_open[0]:
            more_inner.pack(fill="x", pady=(4, 0))
        else:
            more_inner.pack_forget()
        update_more_btn()

    btn_more_toggle.configure(command=toggle_more)

    log_shown = [False]
    btn_details = ttk.Button(top)
    btn_details.pack(anchor="w")
    log_box = scrolledtext.ScrolledText(top, height=7, state="disabled")

    def toggle_log(force_open=None):
        want = (not log_shown[0]) if force_open is None else bool(force_open)
        log_shown[0] = want
        if want:
            log_box.pack(fill="both", expand=True, pady=(4, 0))
        else:
            log_box.pack_forget()

    btn_details.configure(command=toggle_log)

    def set_guide_text(text):
        guide_txt.configure(state="normal")
        guide_txt.delete("1.0", "end")
        guide_txt.insert("1.0", text)
        guide_txt.configure(state="disabled")

    def apply_lang():
        L = lang_var.get()
        root.title("{} v{}".format(tr(L, "app_title"), __version__))
        lbl_title.configure(text="{} v{}".format(tr(L, "app_title"), __version__))
        lbl_sub.configure(text=tr(L, "app_subtitle"))
        btn_role_host.configure(text=tr(L, "role_tab_host"))
        btn_role_client.configure(text=tr(L, "role_tab_client"))
        guide_frame.configure(text=tr(L, "guide_heading"))
        sframe.configure(text=tr(L, "status_heading"))
        oframe.configure(text=tr(L, "settings_heading"))
        for key, (kl, _) in stat_labels.items():
            kl.configure(text=tr(L, key) + ":")
        lbl_seats.configure(text=tr(L, "lbl_host_seats"))
        hint_seats.configure(text=tr(L, "hint_host_seats"))
        lbl_pw.configure(text=tr(L, "lbl_host_passwd"))
        hint_pw.configure(text=tr(L, "hint_host_passwd"))
        lbl_hbrowser.configure(text=tr(L, "lbl_host_browser"))
        for item in HOST_TOGGLE_OPTIONS:
            tkey = str(item["key"])
            tk_host_toggle_checks[tkey].configure(text=tr(L, str(item["i18n_label"])))
        btn_host_reset.configure(text=tr(L, "btn_reset_defaults"))
        update_adv_btn()
        lbl_chost.configure(text=tr(L, "lbl_client_host"))
        hint_chost.configure(text=tr(L, "hint_client_host"))
        lbl_cip.configure(text=tr(L, "lbl_client_fallback"))
        hint_cip.configure(text=tr(L, "hint_client_fallback"))
        lbl_cseat.configure(text=tr(L, "lbl_client_seat"))
        hint_cseat.configure(text=tr(L, "hint_client_seat"))
        lbl_cprof.configure(text=tr(L, "lbl_client_profile"))
        lbl_caud.configure(text=tr(L, "lbl_client_audio"))
        btn_doctor.configure(text=tr(L, "btn_doctor"))
        btn_uninstall.configure(text=tr(L, "btn_uninstall"))
        btn_refresh.configure(text=tr(L, "btn_refresh"))
        btn_details.configure(text=tr(L, "details_title"))
        update_more_btn()
        if not busy[0]:
            lbl_feedback.configure(text=tr(L, "ready_hint"))

    def refresh_state():
        L = lang_var.get()
        st = controller.get_state()
        state.clear()
        state.update(st)
        viewing_host = view_role[0] == "host"

        if viewing_host:
            btn_role_host.configure(relief="sunken", bg="#1976d2", fg="white", font=("TkDefaultFont", 9, "bold"))
            btn_role_client.configure(relief="raised", bg="#e0e0e0", fg="#222222", font=("TkDefaultFont", 9, "normal"))
        else:
            btn_role_client.configure(relief="sunken", bg="#1976d2", fg="white", font=("TkDefaultFont", 9, "bold"))
            btn_role_host.configure(relief="raised", bg="#e0e0e0", fg="#222222", font=("TkDefaultFont", 9, "normal"))

        stat_labels["lbl_role"][1].configure(text=tr(L, "role_host" if viewing_host else "role_client"))
        if st["layout"] == "deb":
            cli_txt = tr(L, "val_installed_deb", ver=st["installed_version"] or st["bundled_version"])
        elif st["layout"] == "none":
            cli_txt = tr(L, "val_not_installed")
        elif st["layout"] == "legacy":
            cli_txt = tr(L, "val_legacy", new=st["bundled_version"])
        elif st["needs_install"]:
            cli_txt = tr(L, "val_outdated_v", old=st["installed_version"], new=st["bundled_version"])
        else:
            cli_txt = tr(L, "val_installed_v", ver=st["installed_version"] or st["bundled_version"])
        stat_labels["lbl_cli"][1].configure(text=cli_txt)

        host_frm.pack_forget()
        client_frm.pack_forget()
        for w in (btn_reapply, btn_doctor, btn_install):
            w.pack_forget()

        if viewing_host:
            host_frm.pack(fill="x")
            if st.get("show_browser_picker"):
                b_ids = [str(b["id"]) for b in st.get("browser_choices", [])]  # type: ignore
                cmb_hbrowser.configure(values=tuple(b_ids))
                hbrowser_row.pack(fill="x", pady=(0, 4), before=tk_host_toggle_checks[str(HOST_TOGGLE_OPTIONS[0]["key"])])
            else:
                hbrowser_row.pack_forget()
            if st["host_configured"]:
                seats_n = len(st["host_seats"]) or 1
                stat_labels["lbl_setup"][1].configure(text=tr(L, "val_configured_host", seats=seats_n))
                set_guide_text(tr(L, "guide_host_ready", seats=seats_n, host_addr=st["host_addr"], lan_ip=st["lan_ip"]))
                btn_primary.configure(text=tr(L, "btn_doctor"))
                btn_reapply.configure(text=tr(L, "btn_update_host"))
                btn_reapply.pack(side="left", fill="x", expand=True, padx=(0, 4))
            else:
                stat_labels["lbl_setup"][1].configure(text=tr(L, "val_not_configured"))
                set_guide_text(tr(L, "guide_host_before"))
                btn_primary.configure(text=tr(L, "btn_setup_host"))
        else:
            client_frm.pack(fill="x")
            if st["client_configured"]:
                c = st["client_cfg"]
                hdisp = "{}@{}".format(c.get("HOST_USER", "user"), c.get("PRIMARY_HOST", ""))
                sdisp = c.get("SEAT", "1")
                stat_labels["lbl_setup"][1].configure(text=tr(L, "val_configured_client", host=hdisp, seat=sdisp))
                set_guide_text(tr(L, "guide_client_ready", host=hdisp, seat=sdisp))
                btn_primary.configure(text=tr(L, "btn_launch"))
                btn_reapply.configure(text=tr(L, "btn_update_client"))
                btn_reapply.pack(side="left", fill="x", expand=True, padx=(0, 4))
            else:
                stat_labels["lbl_setup"][1].configure(text=tr(L, "val_not_configured"))
                set_guide_text(tr(L, "guide_client_before"))
                btn_primary.configure(text=tr(L, "btn_setup_client"))

        btn_doctor.pack(side="left", fill="x", expand=True, padx=4)
        show_install = bool(st["has_bundle"]) and st["layout"] != "deb"
        btn_install.configure(text=tr(L, "btn_update" if st["layout"] != "none" else "btn_install", ver=st["bundled_version"]))
        if show_install:
            btn_install.pack(side="left", fill="x", expand=True, padx=(4, 0))
        btn_install.configure(state="normal" if (not busy[0] and show_install) else "disabled")

    def set_lang(code):
        lang_var.set(save_lang(code))
        apply_lang()
        refresh_state()

    def set_role(r):
        view_role[0] = r
        refresh_state()

    btn_role_host.configure(command=lambda: set_role("host"))
    btn_role_client.configure(command=lambda: set_role("client"))

    for code in SUPPORTED_LANGS:
        ttk.Button(lcol, text=code.upper(), width=4, command=lambda c=code: set_lang(c)).pack(side="left", padx=2)

    def set_busy(val):
        busy[0] = val
        st = "disabled" if val else "normal"
        for b in (btn_role_host, btn_role_client, btn_primary, btn_reapply, btn_doctor, btn_install, btn_uninstall, btn_refresh):
            b.configure(state=st)
        if val:
            lbl_feedback.configure(text=tr(lang_var.get(), "working"))

    def run_bg(fn):
        set_busy(True)

        def finish(ok, status, output):
            set_busy(False)
            log_box.configure(state="normal")
            log_box.delete("1.0", "end")
            log_box.insert("1.0", output or "")
            log_box.configure(state="disabled")
            if status == "cancelled":
                lbl_feedback.configure(text=tr(lang_var.get(), "auth_cancelled"))
            elif ok:
                lbl_feedback.configure(text=tr(lang_var.get(), "done_ok"))
            else:
                lbl_feedback.configure(text=tr(lang_var.get(), "done_err"))
                toggle_log(True)
            refresh_state()

        def worker():
            ok, status, output = fn()
            root.after(0, lambda: finish(ok, status, output))

        threading.Thread(target=worker, daemon=True).start()

    def do_setup():
        L = lang_var.get()
        if view_role[0] == "host":
            seats = int(seats_var.get() or "1")
            pw = pw_var.get().strip()
            if pw and len(pw) < 6:
                lbl_feedback.configure(text=tr(L, "err_short_passwd"))
                return
            if not messagebox.askyesno(tr(L, "confirm_host_title"), tr(L, "confirm_host_msg")):
                return
            chosen_opts = default_host_options()
            for item in HOST_TOGGLE_OPTIONS:
                tkey = str(item["key"])
                chosen_opts[tkey] = bool(tk_host_toggle_vars[tkey].get())
            if state.get("show_browser_picker") and hbrowser_var.get().strip():
                chosen_opts["browser"] = hbrowser_var.get().strip()
            run_bg(lambda: controller.run_host_install(seats, pw, host_opts=chosen_opts))
        else:
            host = chost_var.get().strip() or "user@browser-host.local"
            fb = cip_var.get().strip()
            seat = int(cseat_var.get() or "1")
            prof = cprof_var.get() or "fast"
            aud = caud_var.get() or "pcm"
            args = ["client", "install", "--host", host, "--seat", str(seat), "--profile", prof, "--audio", aud, "--yes"]
            if fb:
                args.extend(["--fallback-ip", fb])
            run_bg(lambda: controller.run_cli(args, privileged=False, timeout=600))

    def on_primary():
        if view_role[0] == "host":
            if state.get("host_configured"):
                toggle_log(True)
                run_bg(lambda: controller.run_cli(["doctor", "--mode", "host"], privileged=False, timeout=60))
            else:
                do_setup()
        else:
            if state.get("client_configured") and state.get("launcher_bin"):
                launcher = str(state.get("launcher_bin", ""))
                if launcher and os.path.isfile(launcher):
                    try:
                        subprocess.Popen([launcher])
                    except OSError:
                        pass
            else:
                do_setup()

    def do_doctor():
        toggle_log(True)
        mode = "host" if view_role[0] == "host" else "client"
        run_bg(lambda: controller.run_cli(["doctor", "--mode", mode], privileged=False, timeout=60))

    def do_uninstall():
        L = lang_var.get()
        if not messagebox.askyesno(tr(L, "confirm_uninstall_title"), tr(L, "confirm_uninstall_msg")):
            return
        mode = "host" if view_role[0] == "host" else "client"
        run_bg(lambda: controller.run_cli(["uninstall", "--mode", mode, "--yes"], privileged=(mode == "host"), timeout=120))

    btn_primary.configure(command=on_primary)
    btn_reapply.configure(command=do_setup)
    btn_doctor.configure(command=do_doctor)
    btn_install.configure(command=lambda: run_bg(lambda: controller.run_cli(["install-cli", "--yes"], privileged=True, timeout=60)))
    btn_uninstall.configure(command=do_uninstall)
    btn_refresh.configure(command=refresh_state)

    apply_lang()
    refresh_state()
    root.mainloop()
    return 0


def launch_gui(lang=None, root_dir="/"):
    # type: (Optional[str], str) -> int
    chosen = normalize_lang(lang) if lang else load_saved_lang()
    controller = RemoteBrowserController(root_dir=root_dir)
    try:
        return _run_gtk(controller, chosen)
    except Exception:
        pass
    try:
        return _run_tk(controller, chosen)
    except Exception as exc:
        sys.stderr.write("ERROR: Could not open desktop GUI ({}). Use CLI mode instead: remote-browser --help\n".format(exc))
        return 1
