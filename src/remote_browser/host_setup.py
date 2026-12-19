"""Idempotent 64-bit Ubuntu Host setup: Flatpak Chromium, TigerVNC, Openbox, isolated PulseAudio & systemd."""

import getpass
import json
import os
import shutil
import subprocess
import sys
from typing import Dict, List, Optional

from .baseline import capture_once_baseline
from .sysutils import (
    apt_install_packages,
    atomic_write,
    chown_to_user,
    detect_arch,
    detect_untouched_browsers,
    is_live_linux_root,
    parse_os_release,
    resolve_user_home,
    run_apt_update_tolerant,
    run_cmd,
)
from .templates import (
    SUPPORTED_BROWSERS,
    render_openbox_kiosk_xml,
    render_systemd_unit,
    render_xstartup_seat_sh,
)

HOST_APT_PACKAGES = [
    "software-properties-common",
    "flatpak",
    "tigervnc-standalone-server",
    "tigervnc-common",
    "openbox",
    "dbus-x11",
    "pulseaudio",
    "pulseaudio-utils",
    "openssh-server",
    "avahi-daemon",
]


def _needs_flatpak_ppa(os_rel):
    # type: (Dict[str, str]) -> bool
    if os_rel.get("ID", "").lower() != "ubuntu":
        return False
    ver = os_rel.get("VERSION_ID", "")
    try:
        major = int(ver.split(".", 1)[0])
        return major < 20
    except ValueError:
        return False


def _ensure_vnc_password(host_user, host_home, vnc_password_file=None, dry_run=False):
    # type: (str, str, Optional[str], bool) -> str
    vnc_dir = os.path.join(host_home, ".vnc")
    passwd_path = os.path.join(vnc_dir, "passwd")
    if os.path.isfile(passwd_path) and not vnc_password_file:
        return "Kept existing VNC password file ({})".format(passwd_path)
    if dry_run:
        return "[DRY-RUN] Would create VNC password at {}".format(passwd_path)

    os.makedirs(vnc_dir, exist_ok=True)
    chown_to_user(vnc_dir, host_user)
    if vnc_password_file and os.path.isfile(vnc_password_file):
        with open(vnc_password_file, "r", encoding="utf-8") as fh:
            secret = fh.read().strip()
        if len(secret) < 6:
            raise RuntimeError("VNC password in {} must be at least 6 characters.".format(vnc_password_file))
    elif os.environ.get("REMOTE_BROWSER_VNC_PASSWORD", "").strip():
        secret = os.environ.get("REMOTE_BROWSER_VNC_PASSWORD", "").strip()
        if len(secret) < 6:
            raise RuntimeError("REMOTE_BROWSER_VNC_PASSWORD must be at least 6 characters.")
    else:
        if not (hasattr(sys.stdin, "isatty") and sys.stdin.isatty()):
            raise RuntimeError(
                "No interactive terminal for VNC password prompt. Pass --vnc-password-file <path> or set REMOTE_BROWSER_VNC_PASSWORD."
            )
        secret = ""
        while len(secret) < 6:
            p1 = getpass.getpass("Create VNC password for Raspberry Pi clients (min 6 chars): ")
            p2 = getpass.getpass("Verify VNC password: ")
            if p1 != p2:
                print("Passwords did not match — please try again.")
            elif len(p1) < 6:
                print("VNC password must be at least 6 characters.")
            else:
                secret = p1

    proc = subprocess.run(
        ["vncpasswd", "-f"],
        input=(secret + "\n").encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=15,
    )
    if proc.returncode != 0:
        raise RuntimeError("vncpasswd failed: {}".format(proc.stderr.decode("utf-8", errors="replace")))
    with open(passwd_path, "wb") as fh:
        fh.write(proc.stdout)
    os.chmod(passwd_path, 0o600)
    chown_to_user(passwd_path, host_user)
    return "Created VNC password file at {} (chmod 600)".format(passwd_path)


def install_host(
    host_user="user",
    seats=1,
    browser="chromium",
    geometry="1280x720",
    vnc_password_file=None,
    root_dir="/",
    dry_run=False,
):
    # type: (str, int, str, str, Optional[str], str, bool) -> Dict[str, object]
    """Configure a 64-bit Ubuntu PC as a headless multi-seat Flatpak Chromium VNC+Audio Host."""
    live = is_live_linux_root(root_dir)
    arch = detect_arch()
    if live and arch not in ("x86_64", "amd64"):
        return {
            "ok": False,
            "error": "Host mode requires a 64-bit x86_64 PC (detected '{}'). Use `client install` on Raspberry Pi.".format(arch),
        }

    if browser not in SUPPORTED_BROWSERS:
        return {"ok": False, "error": "Unsupported browser '{}'. Choose: chromium or chrome.".format(browser)}
    if seats < 1 or seats > 8:
        return {"ok": False, "error": "Seats must be between 1 and 8 (requested {}).".format(seats)}

    os_rel = parse_os_release(root_dir=root_dir)
    host_home = resolve_user_home(host_user, root_dir=root_dir)
    app_id = SUPPORTED_BROWSERS[browser]
    notes = []  # type: List[str]

    browsers_before = detect_untouched_browsers()
    if "google-chrome-stable" in browsers_before:
        notes.append("Preserving existing legacy Google Chrome {} untouched.".format(browsers_before["google-chrome-stable"]))

    linger_marker = os.path.join(root_dir, "var", "lib", "systemd", "linger", host_user)
    linger_preexisted = os.path.isfile(linger_marker)

    # 1. System packages, Flatpak PPA (Ubuntu 18.04), Flathub, and Flatpak Chromium
    if live:
        if dry_run:
            notes.append("[DRY-RUN] Would wait for dpkg locks, run tolerant apt update, and install {}".format(", ".join(HOST_APT_PACKAGES)))
            if _needs_flatpak_ppa(os_rel):
                notes.append("[DRY-RUN] Would add ppa:flatpak/stable for Ubuntu {}".format(os_rel.get("VERSION_ID", "")))
            notes.append("[DRY-RUN] Would add Flathub remote and install Flatpak {}".format(app_id))
        else:
            if shutil.which("apt-repo-guard"):
                notes.append("Tip: apt-repo-guard detected on PATH (run `sudo apt-repo-guard apply` anytime to silence EOL repo warnings).")
            run_apt_update_tolerant()
            if _needs_flatpak_ppa(os_rel):
                apt_install_packages(["software-properties-common"])
                run_cmd(["add-apt-repository", "-y", "ppa:flatpak/stable"], timeout=120)
                run_apt_update_tolerant()
            rc, out = apt_install_packages(HOST_APT_PACKAGES)
            if rc != 0:
                return {"ok": False, "error": "APT package installation failed:\n{}".format(out[-1200:])}
            notes.append("Installed required host packages (TigerVNC, Openbox, PulseAudio, OpenSSH, Avahi, Flatpak).")

            run_cmd(
                ["flatpak", "remote-add", "--if-not-exists", "flathub", "https://flathub.org/repo/flathub.flatpakrepo"],
                timeout=120,
            )
            rc_fp, out_fp, err_fp = run_cmd(["flatpak", "install", "-y", "flathub", app_id], timeout=1200)
            if rc_fp != 0:
                return {"ok": False, "error": "Flatpak install of {} failed:\n{}\n{}".format(app_id, out_fp[-800:], err_fp[-800:])}
            notes.append("Installed/verified Flatpak {}.".format(app_id))

            # Enable OpenSSH & Avahi mDNS (<hostname>.local) + UFW allow 22/tcp if active
            run_cmd(["systemctl", "enable", "--now", "ssh"], timeout=30)
            run_cmd(["systemctl", "enable", "--now", "avahi-daemon"], timeout=30)
            run_cmd(["loginctl", "enable-linger", host_user], timeout=30)
            rc_ufw, out_ufw, _ = run_cmd(["ufw", "status"], timeout=15)
            if rc_ufw == 0 and "Status: active" in out_ufw:
                run_cmd(["ufw", "allow", "22/tcp"], timeout=15)
                notes.append("UFW is active — allowed SSH port 22/tcp (VNC stays localhost-only!).")

    # 2. Write Openbox kiosk rule, resilient xstartup-seat.sh, and host config JSON
    cfg_dir = os.path.join(host_home, ".config", "remote-browser")
    openbox_path = os.path.join(cfg_dir, "openbox-kiosk-rc.xml")
    xstartup_path = os.path.join(cfg_dir, "xstartup-seat.sh")
    host_conf_path = os.path.join(cfg_dir, "host.json")
    vnc_dir = os.path.join(host_home, ".vnc")
    vnc_xstartup = os.path.join(vnc_dir, "xstartup")
    vnc_passwd = os.path.join(vnc_dir, "passwd")
    baseline_dir = os.path.join(vnc_dir, ".remote-browser-baseline")
    unit_path = os.path.join(root_dir, "etc", "systemd", "system", "remote-browser@.service")
    local_apps_dir = os.path.join(host_home, ".local", "share", "applications")
    local_desktop_link = os.path.join(local_apps_dir, "{}.desktop".format(app_id))

    if dry_run:
        notes.append("[DRY-RUN] Would capture immutable baseline at {} (once) and write {}, {}, and {}".format(
            baseline_dir, openbox_path, xstartup_path, unit_path
        ))
    else:
        os.makedirs(vnc_dir, exist_ok=True)
        chown_to_user(vnc_dir, host_user, root_dir=root_dir)
        _, base_msg = capture_once_baseline(
            baseline_dir=baseline_dir,
            tracked_paths=[
                ("vnc_xstartup", vnc_xstartup),
                ("vnc_passwd", vnc_passwd),
                ("flatpak_desktop", local_desktop_link),
                ("systemd_unit", unit_path),
            ],
            owner_fn=lambda p: chown_to_user(p, host_user, root_dir=root_dir),
        )
        notes.append(base_msg)

        os.makedirs(cfg_dir, exist_ok=True)
        chown_to_user(cfg_dir, host_user, root_dir=root_dir)
        atomic_write(openbox_path, render_openbox_kiosk_xml(), mode=0o644)
        chown_to_user(openbox_path, host_user, root_dir=root_dir)

        xstartup_script = render_xstartup_seat_sh(browser_key=browser)
        atomic_write(xstartup_path, xstartup_script, mode=0o755)
        chown_to_user(xstartup_path, host_user, root_dir=root_dir)

        atomic_write(vnc_xstartup, xstartup_script, mode=0o755)
        chown_to_user(vnc_xstartup, host_user, root_dir=root_dir)

        # Make Flatpak app searchable in Ubuntu's desktop launcher immediately without relogin
        exported_desktop = os.path.join(
            root_dir, "var", "lib", "flatpak", "exports", "share", "applications", "{}.desktop".format(app_id)
        )
        if os.path.isfile(exported_desktop):
            os.makedirs(local_apps_dir, exist_ok=True)
            chown_to_user(local_apps_dir, host_user, root_dir=root_dir)
            if not os.path.lexists(local_desktop_link):
                try:
                    os.symlink(exported_desktop, local_desktop_link)
                    notes.append("Symlinked {} into {} for immediate desktop search.".format(app_id, local_apps_dir))
                except OSError:
                    shutil.copy2(exported_desktop, local_desktop_link)
            if live and shutil.which("update-desktop-database"):
                run_cmd(["update-desktop-database", local_apps_dir], timeout=10)

        # Save host metadata (preserve original linger_preexisted if re-installing!)
        if os.path.isfile(host_conf_path):
            try:
                with open(host_conf_path, "r", encoding="utf-8") as fh:
                    prev_meta = json.load(fh)
                if "linger_preexisted" in prev_meta:
                    linger_preexisted = bool(prev_meta["linger_preexisted"])
            except (OSError, ValueError):
                pass
        host_meta = {
            "host_user": host_user,
            "browser": browser,
            "app_id": app_id,
            "geometry": geometry,
            "seats": list(range(1, seats + 1)),
            "linger_preexisted": linger_preexisted,
        }
        atomic_write(host_conf_path, json.dumps(host_meta, indent=2, sort_keys=True) + "\n", mode=0o644)
        chown_to_user(host_conf_path, host_user, root_dir=root_dir)

        # Write systemd template unit
        real_home_for_unit = "/home/{}".format(host_user) if not live else host_home
        atomic_write(unit_path, render_systemd_unit(host_user, real_home_for_unit, geometry=geometry), mode=0o644)
        notes.append("Wrote systemd template unit {} (localhost-only, auto-recovers stale locks).".format(unit_path))

    # 3. VNC password & start systemd seat services on live host
    if live:
        try:
            notes.append(_ensure_vnc_password(host_user, host_home, vnc_password_file=vnc_password_file, dry_run=dry_run))
        except RuntimeError as exc:
            return {"ok": False, "error": str(exc)}
        if not dry_run:
            run_cmd(["systemctl", "daemon-reload"], timeout=30)
            for seat in range(1, seats + 1):
                unit = "remote-browser@{}.service".format(seat)
                run_cmd(["systemctl", "enable", "--now", unit], timeout=30)
                notes.append("Enabled & started {} (display :{}, 127.0.0.1:590{}).".format(unit, seat, seat))

    return {
        "ok": True,
        "dry_run": dry_run,
        "host_user": host_user,
        "seats": list(range(1, seats + 1)),
        "browser": app_id,
        "notes": notes,
    }


def manage_host_seats(action, seat_num=None, host_user="user", root_dir="/"):
    # type: (str, Optional[int], str, str) -> Dict[str, object]
    live = is_live_linux_root(root_dir)
    host_home = resolve_user_home(host_user, root_dir=root_dir)
    host_conf_path = os.path.join(host_home, ".config", "remote-browser", "host.json")
    meta = {
        "host_user": host_user,
        "browser": "chromium",
        "app_id": SUPPORTED_BROWSERS["chromium"],
        "geometry": "1280x720",
        "seats": [1],
    }
    if os.path.isfile(host_conf_path):
        with open(host_conf_path, "r", encoding="utf-8") as fh:
            loaded = json.load(fh)
        meta.update(loaded)
    seats = sorted(set(int(s) for s in meta.get("seats", [])))
    eff_user = str(meta.get("host_user", host_user))
    app_id = str(meta.get("app_id", SUPPORTED_BROWSERS["chromium"]))

    if action == "list":
        details = []
        for s in seats:
            prof_dir = os.path.join(host_home, ".var", "app", app_id, "config", "chromium-pi-{}".format(s))
            details.append(
                {
                    "seat": s,
                    "display": ":{}".format(s),
                    "vnc_port": 5900 + s,
                    "audio_sink": "remote_browser_seat_{}".format(s),
                    "profile_dir": prof_dir,
                    "profile_exists": os.path.isdir(prof_dir),
                }
            )
        return {
            "ok": True,
            "action": "list",
            "seats": seats,
            "seat_details": details,
            "host_user": eff_user,
            "app_id": app_id,
            "geometry": str(meta.get("geometry", "1280x720")),
        }

    if seat_num is None or seat_num < 1 or seat_num > 8:
        return {"ok": False, "error": "Please specify a valid seat number between 1 and 8."}

    unit = "remote-browser@{}.service".format(seat_num)
    if action == "add":
        if seat_num not in seats:
            seats.append(seat_num)
            seats.sort()
        if live:
            run_cmd(["systemctl", "enable", "--now", unit], timeout=30)
        meta["seats"] = seats
        atomic_write(host_conf_path, json.dumps(meta, indent=2, sort_keys=True) + "\n", mode=0o644)
        chown_to_user(host_conf_path, eff_user, root_dir=root_dir)
        return {"ok": True, "action": action, "seat": seat_num, "seats": seats, "host_user": eff_user}

    if action == "remove":
        if seat_num in seats:
            seats.remove(seat_num)
        if live:
            run_cmd(["systemctl", "disable", "--now", unit], timeout=30)
        meta["seats"] = seats
        atomic_write(host_conf_path, json.dumps(meta, indent=2, sort_keys=True) + "\n", mode=0o644)
        chown_to_user(host_conf_path, eff_user, root_dir=root_dir)
        return {"ok": True, "action": action, "seat": seat_num, "seats": seats, "host_user": eff_user}

    if action == "restart":
        if live:
            rc, out, err = run_cmd(["systemctl", "restart", unit], timeout=30)
            if rc != 0:
                return {"ok": False, "error": "Failed to restart {}: {}".format(unit, (err or out).strip())}
        return {
            "ok": True,
            "action": "restart",
            "seat": seat_num,
            "seats": seats,
            "host_user": eff_user,
            "unit": unit,
        }

    if action == "reset-profile":
        prof_dir = os.path.join(host_home, ".var", "app", app_id, "config", "chromium-pi-{}".format(seat_num))
        existed = os.path.isdir(prof_dir)
        if live:
            run_cmd(["systemctl", "stop", unit], timeout=20)
        if existed:
            shutil.rmtree(prof_dir)
        os.makedirs(prof_dir, exist_ok=True)
        chown_to_user(prof_dir, eff_user, root_dir=root_dir)
        if live and seat_num in seats:
            run_cmd(["systemctl", "start", unit], timeout=30)
        return {
            "ok": True,
            "action": "reset-profile",
            "seat": seat_num,
            "seats": seats,
            "host_user": eff_user,
            "profile_dir": prof_dir,
            "existed": existed,
        }

    return {"ok": False, "error": "Unsupported seat action '{}'.".format(action)}
