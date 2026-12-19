"""Safe, zero-leftover uninstall restoring baselines and leaving Chromium 78 & Chrome 77 untouched."""

import glob
import json
import os
import shutil
from typing import Dict, List, Optional

from .baseline import has_sealed_baseline, restore_from_baseline
from .sysutils import is_live_linux_root, resolve_user_home, run_cmd


def _run_as_host_user(uname, cmd, timeout=15):
    # type: (str, List[str], int) -> None
    """Run user-session commands (pactl, vncserver) inside the target user's runtime environment."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        uid = ""
        try:
            import pwd

            uid = str(pwd.getpwnam(uname).pw_uid)
        except Exception:
            uid = ""
        env_prefix = ["env", "XDG_RUNTIME_DIR=/run/user/{}".format(uid)] if uid else []
        run_cmd(["sudo", "-u", uname] + env_prefix + cmd, timeout=timeout)
    else:
        run_cmd(cmd, timeout=timeout)


def _unlink_possibly_root(path, live):
    # type: (str, bool) -> bool
    if not (os.path.islink(path) or os.path.isfile(path)):
        return False
    try:
        os.unlink(path)
        return True
    except PermissionError:
        if live:
            rc, _, _ = run_cmd(["sudo", "rm", "-f", path], timeout=15)
            return rc == 0
        raise


def run_uninstall(
    mode="auto",
    user=None,
    purge_flatpak=False,
    purge_profiles=False,
    purge_backups=False,
    remove_cli=False,
    root_dir="/",
    dry_run=False,
):
    # type: (str, Optional[str], bool, bool, bool, bool, str, bool) -> Dict[str, object]
    live = is_live_linux_root(root_dir)
    uname = user or os.environ.get("SUDO_USER") or os.environ.get("USER") or "pi"
    home = resolve_user_home(uname, root_dir=root_dir)
    cfg_dir = os.path.join(home, ".config", "remote-browser")
    host_json = os.path.join(cfg_dir, "host.json")

    resolved = mode
    if resolved == "auto":
        resolved = "host" if os.path.isfile(host_json) else "client"

    notes = []  # type: List[str]
    removed = []  # type: List[str]
    restored = []  # type: List[str]

    def _rm(path):
        # type: (str) -> None
        if os.path.islink(path) or os.path.isfile(path):
            if dry_run:
                notes.append("[DRY-RUN] Would remove file {}".format(path))
            elif _unlink_possibly_root(path, live=live):
                removed.append(path)
        elif os.path.isdir(path):
            if dry_run:
                notes.append("[DRY-RUN] Would remove directory {}".format(path))
            else:
                try:
                    shutil.rmtree(path)
                    removed.append(path)
                except PermissionError:
                    if live:
                        rc, _, _ = run_cmd(["sudo", "rm", "-rf", path], timeout=20)
                        if rc == 0:
                            removed.append(path)
                    else:
                        raise

    if resolved == "host":
        seats = [1]
        app_id = "org.chromium.Chromium"
        linger_preexisted = True
        if os.path.isfile(host_json):
            with open(host_json, "r", encoding="utf-8") as fh:
                meta = json.load(fh)
            seats = list(meta.get("seats", [1]))
            app_id = str(meta.get("app_id", app_id))
            linger_preexisted = bool(meta.get("linger_preexisted", True))

        if live and not dry_run:
            for seat in seats:
                run_cmd(["systemctl", "disable", "--now", "remote-browser@{}.service".format(seat)], timeout=20)
                # Also kill any SSH-started on-demand vncserver :seat & clean stale X lock files
                _run_as_host_user(uname, ["vncserver", "-kill", ":{}".format(seat)], timeout=15)
                rc_pg, _, _ = run_cmd(["pgrep", "-f", "Xtigervnc :{}\\b".format(seat)], timeout=5)
                if rc_pg != 0:
                    for lockf in ("/tmp/.X{}-lock".format(seat), "/tmp/.X11-unix/X{}".format(seat)):
                        if os.path.exists(lockf):
                            try:
                                os.unlink(lockf)
                            except OSError:
                                pass

            # Unload per-seat remote_browser_seat_* PulseAudio virtual sinks inside <uname>'s user PulseAudio session!
            uid = ""
            try:
                import pwd

                uid = str(pwd.getpwnam(uname).pw_uid)
            except Exception:
                uid = ""
            pa_prefix = (
                ["sudo", "-u", uname, "env", "XDG_RUNTIME_DIR=/run/user/{}".format(uid)]
                if (hasattr(os, "geteuid") and os.geteuid() == 0 and uid)
                else []
            )
            rc_m, out_m, _ = run_cmd(pa_prefix + ["pactl", "list", "short", "modules"], timeout=10)
            if rc_m == 0:
                for ln in out_m.splitlines():
                    if "sink_name=remote_browser_seat_" in ln:
                        mod_id = ln.split()[0]
                        run_cmd(pa_prefix + ["pactl", "unload-module", mod_id], timeout=10)

            if not linger_preexisted:
                run_cmd(["loginctl", "disable-linger", uname], timeout=20)
                notes.append("Disabled systemd linger for {} (restored pre-install state).".format(uname))

            if purge_flatpak:
                run_cmd(["flatpak", "uninstall", "-y", app_id], timeout=180)
                notes.append("Purged Flatpak {} (--purge-flatpak requested).".format(app_id))

        host_baseline = os.path.join(home, ".vnc", ".remote-browser-baseline")
        if has_sealed_baseline(host_baseline):
            b_restored, b_removed, archived = restore_from_baseline(host_baseline, dry_run=dry_run)
            restored.extend(b_restored)
            removed.extend(b_removed)
            if archived:
                notes.append("Restored original pre-install baseline (archived at {}).".format(archived))
        else:
            _rm(os.path.join(root_dir, "etc", "systemd", "system", "remote-browser@.service"))
            _rm(os.path.join(home, "Desktop", "Flatpak-Chromium.desktop"))
            vnc_xstartup = os.path.join(home, ".vnc", "xstartup")
            if os.path.isfile(vnc_xstartup):
                with open(vnc_xstartup, "r", encoding="utf-8", errors="replace") as fh:
                    txt = fh.read()
                if "Managed by remote-browser" in txt:
                    _rm(vnc_xstartup)

        # Reload systemd & clear any failed unit state AFTER removing /etc/systemd/system/remote-browser@.service
        if live and not dry_run:
            run_cmd(["systemctl", "daemon-reload"], timeout=20)
            for seat in seats:
                run_cmd(["systemctl", "reset-failed", "remote-browser@{}.service".format(seat)], timeout=10)
            run_cmd(["systemctl", "reset-failed"], timeout=10)
            local_apps_dir = os.path.join(home, ".local", "share", "applications")
            if os.path.isdir(local_apps_dir) and shutil.which("update-desktop-database"):
                run_cmd(["update-desktop-database", local_apps_dir], timeout=10)

        if purge_profiles or purge_flatpak:
            prof_glob = os.path.join(home, ".var", "app", app_id, "config", "chromium-pi-*")
            for pdir in sorted(glob.glob(prof_glob)):
                _rm(pdir)
            notes.append("Removed isolated per-seat Chromium profile folders (chromium-pi-*).")
        else:
            notes.append("Kept per-seat browser profiles under ~/.var/app/{}/config/chromium-pi-* (pass --purge-profiles to delete).".format(app_id))

        if purge_backups:
            for bdir in sorted(glob.glob(os.path.join(home, ".vnc", ".remote-browser-baseline*"))):
                _rm(bdir)
            notes.append("Purged archived host baseline backups (--purge-backups requested).")

        _rm(cfg_dir)
        notes.append("Existing pre-installed browsers on the Host PC were NEVER modified or removed.")
    else:
        if live and not dry_run:
            # Stop any active SSH VNC tunnels or audio pipes before uninstalling
            run_cmd(["pkill", "-f", "127\\.0\\.0\\.1:1590[0-9]:127\\.0\\.0\\.1:590[0-9]"], timeout=5)
            run_cmd(["pkill", "-f", "parec -d remote_browser_seat_"], timeout=5)

        client_baseline = os.path.join(home, ".local", "share", "remote-browser-backups", "baseline")
        if has_sealed_baseline(client_baseline):
            try:
                b_restored, b_removed, archived = restore_from_baseline(client_baseline, dry_run=dry_run)
                restored.extend(b_restored)
                removed.extend(b_removed)
                if archived:
                    notes.append("Restored original pre-install client baseline (archived at {}).".format(archived))
            except PermissionError:
                # Non-root fallback when /usr/local/bin/remote-chromium was root-owned
                _rm(os.path.join(root_dir, "usr", "local", "bin", "remote-chromium"))
                b_restored, b_removed, archived = restore_from_baseline(client_baseline, dry_run=dry_run)
                restored.extend(b_restored)
                removed.extend(b_removed)
        else:
            _rm(os.path.join(root_dir, "usr", "local", "bin", "remote-chromium"))
            _rm(os.path.join(home, ".local", "bin", "remote-chromium"))
            _rm(os.path.join(home, ".local", "share", "applications", "remote-chromium.desktop"))
            _rm(os.path.join(home, "Desktop", "Modern-Chromium-Remote.desktop"))

        if purge_backups:
            _rm(os.path.join(home, ".local", "share", "remote-browser-backups"))
            notes.append("Purged archived client baseline backups (--purge-backups requested).")

        _rm(cfg_dir)
        _rm(os.path.join(home, ".cache", "remote-browser"))
        if live and not dry_run:
            local_apps_dir = os.path.join(home, ".local", "share", "applications")
            if os.path.isdir(local_apps_dir) and shutil.which("update-desktop-database"):
                run_cmd(["update-desktop-database", local_apps_dir], timeout=10)
        notes.append("Native Raspberry Pi Chromium 78 and SSH keys (~/.ssh) were NEVER modified or removed.")

    if remove_cli:
        _rm(os.path.join(root_dir, "usr", "local", "bin", "remote-browser"))
        _rm(os.path.join(root_dir, "usr", "local", "share", "applications", "remote-browser.desktop"))
        _rm(os.path.join(root_dir, "opt", "remote-browser"))
        _rm(os.path.join(root_dir, "etc", "bash_completion.d", "remote-browser"))
        if live and not dry_run and shutil.which("update-desktop-database"):
            sys_apps = os.path.join(root_dir, "usr", "local", "share", "applications")
            if os.path.isdir(sys_apps):
                run_cmd(["update-desktop-database", sys_apps], timeout=10)
        notes.append("Removed installed CLI, Applications Menu launcher, and bash completion.")

    return {
        "ok": True,
        "mode": resolved,
        "dry_run": dry_run,
        "restored": restored,
        "removed": removed,
        "notes": notes,
    }
