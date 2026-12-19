"""Progressive-disclosure trilingual desktop GUI (GTK3 with Tkinter fallback) for armath-remote-browser.

- Default language is English ('en') with instant 1-click EN / RU / HY switching in the header bar.
- Auto-detects Ubuntu 64-bit Host PC vs Raspberry Pi Thin Client and adapts controls cleanly.
- Prefers passwordless `sudo -n` (default Raspberry Pi OS) before falling back to `pkexec`.
- Calls the exact same scriptable CLI engine (--yes --no-color) in a background thread so UI never freezes.
- Pure Python 3.6+ stdlib + optional pre-installed GTK3 (`gi`) or Tkinter (`tkinter`).
"""

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from typing import Dict, List, Optional, Tuple

from . import BUNDLE_CLI_BYTES, BUNDLE_PATH, __version__
from .client_setup import read_client_config
from .i18n import LANG_BUTTON_LABELS, SUPPORTED_LANGS, load_saved_lang, normalize_lang, save_lang, tr
from .selfinstall import inspect_installed, version_tuple
from .sysutils import detect_arch, resolve_user_home


class RemoteBrowserController(object):
    """Bridge between the desktop GUI and the scriptable armath-remote-browser CLI engine."""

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
                fd, tmp = tempfile.mkstemp(prefix="armath-remote-browser-cli-", suffix=".sh")
                with os.fdopen(fd, "wb") as fh:
                    fh.write(BUNDLE_CLI_BYTES)
                os.chmod(tmp, 0o700)
                self._temp_cli = tmp
                atexit.register(self._cleanup_temp_cli)
            return [sys.executable, "-B", self._temp_cli]
        installed = os.path.join(self.root_dir, "usr", "local", "bin", "armath-remote-browser")
        if os.path.isfile(installed):
            return [sys.executable, "-B", installed]
        here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
        src_launcher = os.path.join(here, "armath-remote-browser")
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
        cfg_dir = os.path.join(home, ".config", "armath-remote-browser")
        host_json = os.path.join(cfg_dir, "host.json")
        _, client_cfg = read_client_config(client_user=uname, root_dir=self.root_dir)

        is_host = os.path.isfile(host_json) or (not client_cfg and detect_arch() in ("x86_64", "amd64"))
        host_seats = []  # type: List[int]
        if os.path.isfile(host_json):
            try:
                with open(host_json, "r", encoding="utf-8") as fh:
                    host_seats = list(json.load(fh).get("seats", [1]))
            except (OSError, ValueError):
                host_seats = [1]

        inst = inspect_installed("armath-remote-browser", "armath_remote_browser", root_dir=self.root_dir)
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

        return {
            "user": uname,
            "is_host": is_host,
            "host_configured": os.path.isfile(host_json),
            "host_seats": host_seats,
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

    def run_host_install(self, seats, vnc_password):
        # type: (int, str) -> Tuple[bool, str, str]
        pw_file = ""
        try:
            args = ["host", "install", "--seats", str(seats), "--yes"]
            if vnc_password:
                fd, pw_file = tempfile.mkstemp(prefix="armath-vnc-pw-")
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
            self.set_default_size(640, 560)
            self.set_border_width(14)
            self.lang = normalize_lang(initial_lang)
            self.busy = False
            self.state = controller.get_state()
            self.is_host = bool(self.state["is_host"])
            self.lang_buttons = {}  # type: Dict[str, Gtk.ToggleButton]

            root_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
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

            lbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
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

            # Status frame
            self.status_frame = Gtk.Frame()
            sgrid = Gtk.Grid(column_spacing=12, row_spacing=6)
            sgrid.set_border_width(10)
            self.status_frame.add(sgrid)
            self.stat_labels = {}  # type: Dict[str, Tuple[Gtk.Label, Gtk.Label]]
            for idx, key in enumerate(("lbl_role", "lbl_cli", "lbl_setup")):
                kl = Gtk.Label(xalign=0)
                vl = Gtk.Label(xalign=0)
                vl.set_line_wrap(True)
                sgrid.attach(kl, 0, idx, 1, 1)
                sgrid.attach(vl, 1, idx, 1, 1)
                self.stat_labels[key] = (kl, vl)
            root_box.pack_start(self.status_frame, False, False, 0)

            # Role-specific simple setup inputs
            self.opt_frame = Gtk.Frame()
            ogrid = Gtk.Grid(column_spacing=10, row_spacing=6)
            ogrid.set_border_width(10)
            self.opt_frame.add(ogrid)

            if self.is_host:
                self.lbl_seats = Gtk.Label(xalign=0)
                self.spin_seats = Gtk.SpinButton.new_with_range(1, 8, 1)
                self.spin_seats.set_value(len(self.state["host_seats"]) or 1)
                self.lbl_pw = Gtk.Label(xalign=0)
                self.ent_pw = Gtk.Entry()
                self.ent_pw.set_visibility(False)
                ogrid.attach(self.lbl_seats, 0, 0, 1, 1)
                ogrid.attach(self.spin_seats, 1, 0, 1, 1)
                ogrid.attach(self.lbl_pw, 0, 1, 1, 1)
                ogrid.attach(self.ent_pw, 1, 1, 1, 1)
            else:
                cfg = self.state["client_cfg"]
                self.lbl_chost = Gtk.Label(xalign=0)
                self.ent_chost = Gtk.Entry()
                self.ent_chost.set_text("{}@{}".format(cfg.get("HOST_USER", "armath"), cfg.get("PRIMARY_HOST", "armath-pc.local")))
                self.lbl_cip = Gtk.Label(xalign=0)
                self.ent_cip = Gtk.Entry()
                self.ent_cip.set_text(cfg.get("FALLBACK_IP", ""))
                self.lbl_cseat = Gtk.Label(xalign=0)
                self.spin_cseat = Gtk.SpinButton.new_with_range(1, 8, 1)
                self.spin_cseat.set_value(int(cfg.get("SEAT", "1") or "1"))
                self.lbl_cprof = Gtk.Label(xalign=0)
                self.cmb_cprof = Gtk.ComboBoxText()
                self.lbl_caud = Gtk.Label(xalign=0)
                self.cmb_caud = Gtk.ComboBoxText()
                for row_i, (lbl, wid) in enumerate(
                    (
                        (self.lbl_chost, self.ent_chost),
                        (self.lbl_cip, self.ent_cip),
                        (self.lbl_cseat, self.spin_cseat),
                        (self.lbl_cprof, self.cmb_cprof),
                        (self.lbl_caud, self.cmb_caud),
                    )
                ):
                    ogrid.attach(lbl, 0, row_i, 1, 1)
                    ogrid.attach(wid, 1, row_i, 1, 1)
            root_box.pack_start(self.opt_frame, False, False, 0)

            # Primary CTA button
            self.btn_primary = Gtk.Button()
            self.btn_primary.set_size_request(-1, 44)
            self.btn_primary.get_style_context().add_class("suggested-action")
            self.btn_primary.connect("clicked", self._on_primary)
            root_box.pack_start(self.btn_primary, False, False, 0)

            # Secondary buttons
            row1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.btn_doctor = Gtk.Button()
            self.btn_doctor.connect("clicked", self._on_doctor)
            self.btn_install = Gtk.Button()
            self.btn_install.connect("clicked", self._on_install_cli)
            row1.pack_start(self.btn_doctor, True, True, 0)
            row1.pack_start(self.btn_install, True, True, 0)
            if not self.is_host:
                self.btn_launch = Gtk.Button()
                self.btn_launch.connect("clicked", self._on_launch)
                row1.pack_start(self.btn_launch, True, True, 0)
            else:
                self.btn_launch = None
            root_box.pack_start(row1, False, False, 0)

            row2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.btn_uninstall = Gtk.Button()
            self.btn_uninstall.connect("clicked", self._on_uninstall)
            self.btn_refresh = Gtk.Button()
            self.btn_refresh.connect("clicked", lambda _b: self._refresh_state())
            row2.pack_start(self.btn_uninstall, True, True, 0)
            row2.pack_start(self.btn_refresh, False, False, 0)
            root_box.pack_start(row2, False, False, 0)

            self.lbl_feedback = Gtk.Label(xalign=0)
            self.lbl_feedback.set_line_wrap(True)
            root_box.pack_start(self.lbl_feedback, False, False, 0)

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

        def _apply_language(self):
            L = self.lang
            self.set_title("{} v{}".format(tr(L, "app_title"), __version__))
            self.lbl_title.set_markup("<b><big>{}</big></b>  <small>v{}</small>".format(tr(L, "app_title"), __version__))
            self.lbl_sub.set_text(tr(L, "app_subtitle"))
            self.status_frame.set_label(" " + tr(L, "status_heading") + " ")
            self.opt_frame.set_label(" " + tr(L, "settings_heading") + " ")
            for key, (kl, _) in self.stat_labels.items():
                kl.set_markup("<b>{}</b>".format(tr(L, key)))
            if self.is_host:
                self.lbl_seats.set_text(tr(L, "lbl_host_seats"))
                self.lbl_pw.set_text(tr(L, "lbl_host_passwd"))
                self.btn_primary.set_label(tr(L, "btn_setup_host"))
            else:
                self.lbl_chost.set_text(tr(L, "lbl_client_host"))
                self.lbl_cip.set_text(tr(L, "lbl_client_fallback"))
                self.lbl_cseat.set_text(tr(L, "lbl_client_seat"))
                self.lbl_cprof.set_text(tr(L, "lbl_client_profile"))
                self.lbl_caud.set_text(tr(L, "lbl_client_audio"))
                cur_p = self.cmb_cprof.get_active()
                if cur_p < 0:
                    cur_p = 1 if self.state["client_cfg"].get("PROFILE") == "crisp" else 0
                self.cmb_cprof.remove_all()
                self.cmb_cprof.append_text(tr(L, "prof_fast"))
                self.cmb_cprof.append_text(tr(L, "prof_crisp"))
                self.cmb_cprof.set_active(cur_p)
                cur_a = self.cmb_caud.get_active()
                if cur_a < 0:
                    am = self.state["client_cfg"].get("AUDIO_MODE", "pcm")
                    cur_a = 1 if am == "opus" else (2 if am == "off" else 0)
                self.cmb_caud.remove_all()
                self.cmb_caud.append_text(tr(L, "aud_pcm"))
                self.cmb_caud.append_text(tr(L, "aud_opus"))
                self.cmb_caud.append_text(tr(L, "aud_off"))
                self.cmb_caud.set_active(cur_a)
                self.btn_primary.set_label(tr(L, "btn_setup_client"))
                if self.btn_launch:
                    self.btn_launch.set_label(tr(L, "btn_launch"))
            self.btn_doctor.set_label(tr(L, "btn_doctor"))
            self.btn_uninstall.set_label(tr(L, "btn_uninstall"))
            self.btn_refresh.set_label(tr(L, "btn_refresh"))
            self.expander.set_label(tr(L, "details_title"))
            if not self.busy:
                self.lbl_feedback.set_text(tr(L, "ready_hint"))

        def _refresh_state(self):
            L = self.lang
            self.state = controller.get_state()
            st = self.state
            self.stat_labels["lbl_role"][1].set_text(tr(L, "role_host" if self.is_host else "role_client"))
            if st["layout"] == "none":
                cli_txt = tr(L, "val_not_installed")
            elif st["layout"] == "legacy":
                cli_txt = tr(L, "val_legacy", new=st["bundled_version"])
            elif st["needs_install"]:
                cli_txt = tr(L, "val_outdated_v", old=st["installed_version"], new=st["bundled_version"])
            else:
                cli_txt = tr(L, "val_installed_v", ver=st["installed_version"] or st["bundled_version"])
            self.stat_labels["lbl_cli"][1].set_text(cli_txt)
            if self.is_host:
                setup_txt = tr(L, "val_configured_host", seats=len(st["host_seats"])) if st["host_configured"] else tr(L, "val_not_configured")
            else:
                c = st["client_cfg"]
                setup_txt = (
                    tr(L, "val_configured_client", host=c.get("PRIMARY_HOST", "?"), seat=c.get("SEAT", "1"))
                    if st["client_configured"]
                    else tr(L, "val_not_configured")
                )
            self.stat_labels["lbl_setup"][1].set_text(setup_txt)
            self.btn_install.set_label(tr(L, "btn_update" if st["layout"] != "none" else "btn_install", ver=st["bundled_version"]))
            self.btn_install.set_sensitive((not self.busy) and bool(st["has_bundle"]))
            if self.btn_launch:
                self.btn_launch.set_sensitive((not self.busy) and bool(st["launcher_bin"]))

        def _set_busy(self, val):
            self.busy = val
            for b in (self.btn_primary, self.btn_doctor, self.btn_install, self.btn_uninstall, self.btn_refresh):
                b.set_sensitive(not val)
            if self.btn_launch:
                self.btn_launch.set_sensitive(not val)
            if val:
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
            if self.is_host:
                pw = self.ent_pw.get_text().strip()
                if pw and len(pw) < 6:
                    self.lbl_feedback.set_text(tr(self.lang, "err_short_passwd"))
                    return
                if not self._confirm("confirm_host_title", "confirm_host_msg"):
                    return
                seats = int(self.spin_seats.get_value_as_int())
                self._run_bg(lambda: controller.run_host_install(seats, pw))
            else:
                host = self.ent_chost.get_text().strip() or "armath@armath-pc.local"
                fb = self.ent_cip.get_text().strip()
                seat = int(self.spin_cseat.get_value_as_int())
                prof = "crisp" if self.cmb_cprof.get_active() == 1 else "fast"
                aud_map = {0: "pcm", 1: "opus", 2: "off"}
                aud = aud_map.get(self.cmb_caud.get_active(), "pcm")
                args = ["client", "install", "--host", host, "--seat", str(seat), "--profile", prof, "--audio", aud, "--yes"]
                if fb:
                    args.extend(["--fallback-ip", fb])
                self._run_bg(lambda: controller.run_cli(args, privileged=False))

        def _on_doctor(self, _btn):
            self.expander.set_expanded(True)
            mode = "host" if self.is_host else "client"
            self._run_bg(lambda: controller.run_cli(["doctor", "--mode", mode], privileged=False))

        def _on_install_cli(self, _btn):
            self._run_bg(lambda: controller.run_cli(["install-cli", "--yes"], privileged=True))

        def _on_launch(self, _btn):
            lb = self.state.get("launcher_bin")
            if lb:
                try:
                    subprocess.Popen([str(lb)])
                except OSError as exc:
                    self.lbl_feedback.set_text(str(exc))

        def _on_uninstall(self, _btn):
            if not self._confirm("confirm_uninstall_title", "confirm_uninstall_msg"):
                return
            mode = "host" if self.is_host else "client"
            self._run_bg(lambda: controller.run_cli(["uninstall", "--mode", mode, "--remove-cli", "--yes"], privileged=True))

    win = AppWindow()
    win.show_all()
    Gtk.main()
    return 0


def _run_tk(controller, initial_lang):
    # type: (RemoteBrowserController, str) -> int
    import tkinter as tk
    from tkinter import messagebox, scrolledtext, ttk

    root = tk.Tk()
    root.geometry("640x560")
    lang_var = tk.StringVar(value=normalize_lang(initial_lang))
    state = [controller.get_state()]
    is_host = bool(state[0]["is_host"])
    busy = [False]

    top = ttk.Frame(root, padding=12)
    top.pack(fill="both", expand=True)

    hdr = ttk.Frame(top)
    hdr.pack(fill="x", pady=(0, 8))
    tcol = ttk.Frame(hdr)
    tcol.pack(side="left", fill="x", expand=True)
    lbl_title = ttk.Label(tcol, font=("TkDefaultFont", 13, "bold"))
    lbl_title.pack(anchor="w")
    lbl_sub = ttk.Label(tcol, wraplength=430)
    lbl_sub.pack(anchor="w")
    lcol = ttk.Frame(hdr)
    lcol.pack(side="right")

    status_frame = ttk.LabelFrame(top, padding=10)
    status_frame.pack(fill="x", pady=5)
    stat_labels = {}  # type: Dict[str, Tuple[ttk.Label, ttk.Label]]
    for idx, key in enumerate(("lbl_role", "lbl_cli", "lbl_setup")):
        kl = ttk.Label(status_frame, font=("TkDefaultFont", 9, "bold"))
        vl = ttk.Label(status_frame, wraplength=400)
        kl.grid(row=idx, column=0, sticky="w", padx=(0, 12), pady=2)
        vl.grid(row=idx, column=1, sticky="w", pady=2)
        stat_labels[key] = (kl, vl)

    opt_frame = ttk.LabelFrame(top, padding=10)
    opt_frame.pack(fill="x", pady=5)
    widgets = {}  # type: Dict[str, object]
    if is_host:
        widgets["lbl_seats"] = ttk.Label(opt_frame)
        widgets["seats_var"] = tk.StringVar(value=str(len(state[0]["host_seats"]) or 1))
        widgets["spin_seats"] = ttk.Spinbox(opt_frame, from_=1, to=8, textvariable=widgets["seats_var"], width=6)
        widgets["lbl_pw"] = ttk.Label(opt_frame)
        widgets["pw_var"] = tk.StringVar()
        widgets["ent_pw"] = ttk.Entry(opt_frame, textvariable=widgets["pw_var"], show="*")
        widgets["lbl_seats"].grid(row=0, column=0, sticky="w", padx=(0, 10), pady=2)  # type: ignore
        widgets["spin_seats"].grid(row=0, column=1, sticky="w", pady=2)  # type: ignore
        widgets["lbl_pw"].grid(row=1, column=0, sticky="w", padx=(0, 10), pady=2)  # type: ignore
        widgets["ent_pw"].grid(row=1, column=1, sticky="ew", pady=2)  # type: ignore
    else:
        cfg = state[0]["client_cfg"]
        widgets["lbl_chost"] = ttk.Label(opt_frame)
        widgets["chost_var"] = tk.StringVar(value="{}@{}".format(cfg.get("HOST_USER", "armath"), cfg.get("PRIMARY_HOST", "armath-pc.local")))
        widgets["ent_chost"] = ttk.Entry(opt_frame, textvariable=widgets["chost_var"], width=32)
        widgets["lbl_cip"] = ttk.Label(opt_frame)
        widgets["cip_var"] = tk.StringVar(value=cfg.get("FALLBACK_IP", ""))
        widgets["ent_cip"] = ttk.Entry(opt_frame, textvariable=widgets["cip_var"], width=20)
        widgets["lbl_cseat"] = ttk.Label(opt_frame)
        widgets["cseat_var"] = tk.StringVar(value=cfg.get("SEAT", "1"))
        widgets["spin_cseat"] = ttk.Spinbox(opt_frame, from_=1, to=8, textvariable=widgets["cseat_var"], width=6)
        widgets["lbl_cprof"] = ttk.Label(opt_frame)
        widgets["cprof_var"] = tk.StringVar(value=cfg.get("PROFILE", "fast"))
        widgets["cmb_cprof"] = ttk.Combobox(opt_frame, values=["fast", "crisp"], textvariable=widgets["cprof_var"], state="readonly", width=12)
        widgets["lbl_caud"] = ttk.Label(opt_frame)
        widgets["caud_var"] = tk.StringVar(value=cfg.get("AUDIO_MODE", "pcm"))
        widgets["cmb_caud"] = ttk.Combobox(opt_frame, values=["pcm", "opus", "off"], textvariable=widgets["caud_var"], state="readonly", width=12)
        for ri, (lk, wk) in enumerate(
            (("lbl_chost", "ent_chost"), ("lbl_cip", "ent_cip"), ("lbl_cseat", "spin_cseat"), ("lbl_cprof", "cmb_cprof"), ("lbl_caud", "cmb_caud"))
        ):
            widgets[lk].grid(row=ri, column=0, sticky="w", padx=(0, 10), pady=2)  # type: ignore
            widgets[wk].grid(row=ri, column=1, sticky="w", pady=2)  # type: ignore

    btn_primary = ttk.Button(top)
    btn_primary.pack(fill="x", pady=(6, 4), ipady=6)

    row1 = ttk.Frame(top)
    row1.pack(fill="x", pady=3)
    btn_doctor = ttk.Button(row1)
    btn_doctor.pack(side="left", fill="x", expand=True, padx=(0, 4))
    btn_install = ttk.Button(row1)
    btn_install.pack(side="left", fill="x", expand=True, padx=4)
    btn_launch = None
    if not is_host:
        btn_launch = ttk.Button(row1)
        btn_launch.pack(side="left", fill="x", expand=True, padx=(4, 0))

    row2 = ttk.Frame(top)
    row2.pack(fill="x", pady=3)
    btn_uninstall = ttk.Button(row2)
    btn_uninstall.pack(side="left", fill="x", expand=True, padx=(0, 4))
    btn_refresh = ttk.Button(row2)
    btn_refresh.pack(side="left", padx=(4, 0))

    lbl_feedback = ttk.Label(top, wraplength=600)
    lbl_feedback.pack(fill="x", pady=(6, 4))

    log_shown = [False]
    btn_details = ttk.Button(top)
    btn_details.pack(anchor="w")
    log_box = scrolledtext.ScrolledText(top, height=8, state="disabled")

    def toggle_log(force_open=None):
        want = (not log_shown[0]) if force_open is None else bool(force_open)
        log_shown[0] = want
        if want:
            log_box.pack(fill="both", expand=True, pady=(4, 0))
        else:
            log_box.pack_forget()

    btn_details.configure(command=toggle_log)

    def apply_lang():
        L = lang_var.get()
        root.title("{} v{}".format(tr(L, "app_title"), __version__))
        lbl_title.configure(text="{} v{}".format(tr(L, "app_title"), __version__))
        lbl_sub.configure(text=tr(L, "app_subtitle"))
        status_frame.configure(text=tr(L, "status_heading"))
        opt_frame.configure(text=tr(L, "settings_heading"))
        for key, (kl, _) in stat_labels.items():
            kl.configure(text=tr(L, key) + ":")
        if is_host:
            widgets["lbl_seats"].configure(text=tr(L, "lbl_host_seats"))  # type: ignore
            widgets["lbl_pw"].configure(text=tr(L, "lbl_host_passwd"))  # type: ignore
            btn_primary.configure(text=tr(L, "btn_setup_host"))
        else:
            widgets["lbl_chost"].configure(text=tr(L, "lbl_client_host"))  # type: ignore
            widgets["lbl_cip"].configure(text=tr(L, "lbl_client_fallback"))  # type: ignore
            widgets["lbl_cseat"].configure(text=tr(L, "lbl_client_seat"))  # type: ignore
            widgets["lbl_cprof"].configure(text=tr(L, "lbl_client_profile"))  # type: ignore
            widgets["lbl_caud"].configure(text=tr(L, "lbl_client_audio"))  # type: ignore
            btn_primary.configure(text=tr(L, "btn_setup_client"))
            if btn_launch:
                btn_launch.configure(text=tr(L, "btn_launch"))
        btn_doctor.configure(text=tr(L, "btn_doctor"))
        btn_uninstall.configure(text=tr(L, "btn_uninstall"))
        btn_refresh.configure(text=tr(L, "btn_refresh"))
        btn_details.configure(text=tr(L, "details_title"))
        if not busy[0]:
            lbl_feedback.configure(text=tr(L, "ready_hint"))

    def refresh_state():
        L = lang_var.get()
        state[0] = controller.get_state()
        st = state[0]
        stat_labels["lbl_role"][1].configure(text=tr(L, "role_host" if is_host else "role_client"))
        if st["layout"] == "none":
            cli_txt = tr(L, "val_not_installed")
        elif st["layout"] == "legacy":
            cli_txt = tr(L, "val_legacy", new=st["bundled_version"])
        elif st["needs_install"]:
            cli_txt = tr(L, "val_outdated_v", old=st["installed_version"], new=st["bundled_version"])
        else:
            cli_txt = tr(L, "val_installed_v", ver=st["installed_version"] or st["bundled_version"])
        stat_labels["lbl_cli"][1].configure(text=cli_txt)
        if is_host:
            setup_txt = tr(L, "val_configured_host", seats=len(st["host_seats"])) if st["host_configured"] else tr(L, "val_not_configured")
        else:
            c = st["client_cfg"]
            setup_txt = (
                tr(L, "val_configured_client", host=c.get("PRIMARY_HOST", "?"), seat=c.get("SEAT", "1"))
                if st["client_configured"]
                else tr(L, "val_not_configured")
            )
        stat_labels["lbl_setup"][1].configure(text=setup_txt)
        btn_install.configure(text=tr(L, "btn_update" if st["layout"] != "none" else "btn_install", ver=st["bundled_version"]))
        btn_install.configure(state="normal" if (not busy[0] and st["has_bundle"]) else "disabled")
        if btn_launch:
            btn_launch.configure(state="normal" if (not busy[0] and st["launcher_bin"]) else "disabled")

    def set_lang(code):
        lang_var.set(save_lang(code))
        apply_lang()
        refresh_state()

    for code in SUPPORTED_LANGS:
        ttk.Button(lcol, text=code.upper(), width=4, command=lambda c=code: set_lang(c)).pack(side="left", padx=2)

    def set_busy(val):
        busy[0] = val
        st = "disabled" if val else "normal"
        for b in (btn_primary, btn_doctor, btn_install, btn_uninstall, btn_refresh):
            b.configure(state=st)
        if btn_launch:
            btn_launch.configure(state=st)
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

    def on_primary():
        L = lang_var.get()
        if is_host:
            pw = widgets["pw_var"].get().strip()  # type: ignore
            if pw and len(pw) < 6:
                lbl_feedback.configure(text=tr(L, "err_short_passwd"))
                return
            if not messagebox.askyesno(tr(L, "confirm_host_title"), tr(L, "confirm_host_msg")):
                return
            seats = int(widgets["seats_var"].get() or "1")  # type: ignore
            run_bg(lambda: controller.run_host_install(seats, pw))
        else:
            host = widgets["chost_var"].get().strip() or "armath@armath-pc.local"  # type: ignore
            fb = widgets["cip_var"].get().strip()  # type: ignore
            seat = widgets["cseat_var"].get().strip() or "1"  # type: ignore
            prof = widgets["cprof_var"].get() or "fast"  # type: ignore
            aud = widgets["caud_var"].get() or "pcm"  # type: ignore
            args = ["client", "install", "--host", host, "--seat", seat, "--profile", prof, "--audio", aud, "--yes"]
            if fb:
                args.extend(["--fallback-ip", fb])
            run_bg(lambda: controller.run_cli(args, privileged=False))

    btn_primary.configure(command=on_primary)
    btn_doctor.configure(command=lambda: (toggle_log(True), run_bg(lambda: controller.run_cli(["doctor", "--mode", "host" if is_host else "client"], privileged=False))))
    btn_install.configure(command=lambda: run_bg(lambda: controller.run_cli(["install-cli", "--yes"], privileged=True)))
    if btn_launch:
        btn_launch.configure(command=lambda: state[0].get("launcher_bin") and subprocess.Popen([str(state[0]["launcher_bin"])]))
    btn_uninstall.configure(command=lambda: messagebox.askyesno(tr(lang_var.get(), "confirm_uninstall_title"), tr(lang_var.get(), "confirm_uninstall_msg")) and run_bg(lambda: controller.run_cli(["uninstall", "--mode", "host" if is_host else "client", "--remove-cli", "--yes"], privileged=True)))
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
        sys.stderr.write("ERROR: Could not open desktop GUI ({}). Use CLI mode instead: armath-remote-browser --help\n".format(exc))
        return 1
