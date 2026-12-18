"""Safe, non-destructive uninstall leaving native Chromium 78 (Pi) and legacy Chrome 77 (Ubuntu) 100% untouched."""

import json
import os
import shutil
from typing import Dict, List, Optional

from .sysutils import is_live_linux_root, resolve_user_home, run_cmd


def run_uninstall(mode="auto", user=None, purge_flatpak=False, root_dir="/", dry_run=False):
    # type: (str, Optional[str], bool, str, bool) -> Dict[str, object]
    live = is_live_linux_root(root_dir)
    uname = user or os.environ.get("SUDO_USER") or os.environ.get("USER") or "pi"
    home = resolve_user_home(uname, root_dir=root_dir)
    cfg_dir = os.path.join(home, ".config", "armath-remote-browser")
    host_json = os.path.join(cfg_dir, "host.json")
    client_conf = os.path.join(cfg_dir, "client.conf")

    resolved = mode
    if resolved == "auto":
        resolved = "host" if os.path.isfile(host_json) else "client"

    notes = []  # type: List[str]
    removed = []  # type: List[str]

    def _rm(path):
        # type: (str) -> None
        if os.path.islink(path) or os.path.isfile(path):
            if dry_run:
                notes.append("[DRY-RUN] Would remove file {}".format(path))
            else:
                os.unlink(path)
                removed.append(path)
        elif os.path.isdir(path):
            if dry_run:
                notes.append("[DRY-RUN] Would remove directory {}".format(path))
            else:
                shutil.rmtree(path)
                removed.append(path)

    if resolved == "host":
        seats = [1]
        app_id = "org.chromium.Chromium"
        if os.path.isfile(host_json):
            with open(host_json, "r", encoding="utf-8") as fh:
                meta = json.load(fh)
            seats = list(meta.get("seats", [1]))
            app_id = str(meta.get("app_id", app_id))

        if live and not dry_run:
            for seat in seats:
                run_cmd(["systemctl", "disable", "--now", "armath-browser@{}.service".format(seat)], timeout=20)
            run_cmd(["systemctl", "daemon-reload"], timeout=20)
            # Unload any virtual armath_pi_* PulseAudio null sinks cleanly
            rc_m, out_m, _ = run_cmd(["pactl", "list", "short", "modules"], timeout=10)
            if rc_m == 0:
                for ln in out_m.splitlines():
                    if "sink_name=armath_pi_" in ln:
                        mod_id = ln.split()[0]
                        run_cmd(["pactl", "unload-module", mod_id], timeout=10)
            if purge_flatpak:
                run_cmd(["flatpak", "uninstall", "-y", app_id], timeout=180)
                notes.append("Purged Flatpak {} (--purge-flatpak requested).".format(app_id))

        _rm(os.path.join(root_dir, "etc", "systemd", "system", "armath-browser@.service"))

        # Restore pre-existing ~/.vnc/xstartup backup if one existed
        vnc_xstartup = os.path.join(home, ".vnc", "xstartup")
        bak_xstartup = vnc_xstartup + ".armath-bak"
        if os.path.isfile(bak_xstartup):
            if dry_run:
                notes.append("[DRY-RUN] Would restore original {} from {}".format(vnc_xstartup, bak_xstartup))
            else:
                os.replace(bak_xstartup, vnc_xstartup)
                notes.append("Restored previous {}".format(vnc_xstartup))
        elif os.path.isfile(vnc_xstartup):
            with open(vnc_xstartup, "r", encoding="utf-8", errors="replace") as fh:
                txt = fh.read()
            if "Managed by armath-remote-browser" in txt:
                _rm(vnc_xstartup)

        _rm(cfg_dir)
        notes.append("Legacy Google Chrome (.deb) on Ubuntu PC was NEVER modified or removed.")
    else:
        _rm(os.path.join(root_dir, "usr", "local", "bin", "remote-chromium"))
        _rm(os.path.join(home, ".local", "bin", "remote-chromium"))
        _rm(os.path.join(home, ".local", "share", "applications", "armath-remote-chromium.desktop"))
        _rm(os.path.join(home, "Desktop", "Modern-Chromium-Remote.desktop"))
        _rm(cfg_dir)
        notes.append("Native Raspberry Pi Chromium 78 and SSH keys (~/.ssh) were NEVER modified or removed.")

    return {"ok": True, "mode": resolved, "dry_run": dry_run, "removed": removed, "notes": notes}
