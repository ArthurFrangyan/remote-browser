"""Idempotent 32-bit Raspberry Pi Thin-Client setup (~585 kB): tigervnc-viewer, SSH keys, audio/visual launcher."""

import os
import shutil
import subprocess
import sys
from typing import Dict, List, Optional, Tuple

from .baseline import capture_once_baseline
from .sysutils import (
    apt_install_packages,
    atomic_write,
    chown_to_user,
    detect_untouched_browsers,
    is_live_linux_root,
    resolve_user_home,
    run_apt_update_tolerant,
    run_cmd,
)
from .templates import (
    render_client_conf,
    render_pi_desktop_entry,
    render_remote_chromium_launcher,
)


def parse_user_at_host(spec):
    # type: (str) -> Tuple[str, str]
    clean = spec.strip()
    if "@" in clean:
        user, host = clean.split("@", 1)
        return user.strip() or "user", host.strip()
    return "user", clean


def _ensure_ssh_key_and_trust(client_home, host_user, primary_host, fallback_ip, sync_vnc_passwd, dry_run, non_interactive=False):
    # type: (str, str, str, str, bool, bool, bool) -> List[str]
    notes = []  # type: List[str]
    ssh_dir = os.path.join(client_home, ".ssh")
    ed25519_key = os.path.join(ssh_dir, "id_ed25519")
    rsa_key = os.path.join(ssh_dir, "id_rsa")
    key_path = ed25519_key if os.path.isfile(ed25519_key) else (rsa_key if os.path.isfile(rsa_key) else ed25519_key)

    if dry_run:
        notes.append("[DRY-RUN] Would ensure SSH key ({}), populate known_hosts, and verify ssh-copy-id to {}@{}".format(
            key_path, host_user, primary_host
        ))
        return notes

    os.makedirs(ssh_dir, exist_ok=True)
    os.chmod(ssh_dir, 0o700)
    if not os.path.isfile(key_path):
        rc, _, err = run_cmd(["ssh-keygen", "-t", "ed25519", "-N", "", "-f", key_path], timeout=30)
        if rc == 0:
            notes.append("Generated passwordless SSH key {}".format(key_path))
        else:
            notes.append("Warning: ssh-keygen returned {}: {}".format(rc, err.strip()))

    # Pre-populate known_hosts for primary mDNS host AND fallback IP so launcher never hangs on yes/no!
    known_hosts = os.path.join(ssh_dir, "known_hosts")
    existing = ""
    if os.path.isfile(known_hosts):
        with open(known_hosts, "r", encoding="utf-8", errors="replace") as fh:
            existing = fh.read()
    added_hosts = []  # type: List[str]
    for h in (primary_host, fallback_ip):
        if not h:
            continue
        rc_scan, out_scan, _ = run_cmd(["ssh-keyscan", "-T", "5", h], timeout=10)
        if rc_scan == 0 and out_scan.strip():
            new_lines = [ln for ln in out_scan.splitlines() if ln.strip() and ln.strip() not in existing]
            if new_lines:
                with open(known_hosts, "a", encoding="utf-8", newline="\n") as fh:
                    fh.write("\n".join(new_lines) + "\n")
                existing += "\n".join(new_lines) + "\n"
                added_hosts.append(h)
    if added_hosts:
        os.chmod(known_hosts, 0o644)
        notes.append("Pre-populated SSH known_hosts for: {}".format(", ".join(added_hosts)))

    # Pick whichever target host responds right now for ssh-copy-id & optional VNC passwd sync
    active_host = ""
    for candidate in (primary_host, fallback_ip):
        if not candidate:
            continue
        rc_probe, _, _ = run_cmd(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=3", "{}@{}".format(host_user, candidate), "true"],
            timeout=8,
        )
        if rc_probe == 0:
            active_host = candidate
            notes.append("Passwordless SSH auth already working for {}@{}.".format(host_user, candidate))
            break
    if not active_host:
        target_for_copy = primary_host or fallback_ip
        can_prompt = (not non_interactive) and hasattr(sys.stdin, "isatty") and sys.stdin.isatty()
        if target_for_copy and shutil.which("ssh-copy-id") and can_prompt:
            print("Installing SSH key onto {}@{} (enter the Ubuntu PC password once):".format(host_user, target_for_copy))
            proc = subprocess.run(["ssh-copy-id", "-i", key_path + ".pub", "{}@{}".format(host_user, target_for_copy)])
            if proc.returncode == 0:
                active_host = target_for_copy
                notes.append("Copied SSH key to {}@{} cleanly.".format(host_user, target_for_copy))
            else:
                notes.append("Note: ssh-copy-id did not complete now — run `ssh-copy-id {}@{}` when the Ubuntu PC is online.".format(host_user, target_for_copy))
        elif target_for_copy:
            notes.append("Non-interactive mode: skipped password prompt for ssh-copy-id (run `ssh-copy-id {}@{}` once if key auth is not yet enabled).".format(host_user, target_for_copy))

    if sync_vnc_passwd and active_host:
        dest_passwd = os.path.join(client_home, ".config", "remote-browser", "passwd")
        os.makedirs(os.path.dirname(dest_passwd), exist_ok=True)
        rc_scp, _, _ = run_cmd(
            ["scp", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "{}@{}:~/.vnc/passwd".format(host_user, active_host), dest_passwd],
            timeout=15,
        )
        if rc_scp == 0 and os.path.isfile(dest_passwd):
            os.chmod(dest_passwd, 0o600)
            notes.append("Synced obfuscated VNC password to {} (chmod 600) for 1-click launch.".format(dest_passwd))
        else:
            notes.append("VNC password file not synced yet (viewer will prompt once or copy ~/.vnc/passwd later).")

    return notes


def install_client(
    host_spec="user@browser-host.local",
    fallback_ip="",
    seat=1,
    profile="fast",
    audio_mode="pcm",
    quality=7,
    compress=2,
    fullscreen=True,
    sync_vnc_passwd=True,
    client_user=None,
    root_dir="/",
    dry_run=False,
    non_interactive=False,
):
    # type: (str, str, int, str, str, int, int, bool, bool, Optional[str], str, bool, bool) -> Dict[str, object]
    """Configure a Raspberry Pi thin client (~585 kB tigervnc-viewer + 1-click smooth audio/visual launcher)."""
    if profile not in ("fast", "crisp"):
        return {"ok": False, "error": "Profile must be 'fast' or 'crisp'."}
    if audio_mode not in ("pcm", "opus", "off"):
        return {"ok": False, "error": "Audio mode must be 'pcm', 'opus', or 'off'."}

    live = is_live_linux_root(root_dir)
    host_user, primary_host = parse_user_at_host(host_spec)
    user_name = client_user or os.environ.get("SUDO_USER") or os.environ.get("USER") or "pi"
    client_home = resolve_user_home(user_name, root_dir=root_dir)
    notes = []  # type: List[str]

    browsers_before = detect_untouched_browsers()
    if "chromium-browser" in browsers_before:
        notes.append("Preserving native Raspberry Pi Chromium {} untouched.".format(browsers_before["chromium-browser"]))

    # 1. Install minimal tigervnc-viewer (~585 kB) only (+ optional opus-tools if --audio opus)
    if live:
        pkgs = []  # type: List[str]
        if not shutil.which("xtigervncviewer"):
            pkgs.append("tigervnc-viewer")
        if audio_mode == "opus" and not shutil.which("opusdec"):
            pkgs.append("opus-tools")
        if pkgs:
            if dry_run:
                notes.append("[DRY-RUN] Would install minimal packages: {}".format(", ".join(pkgs)))
            else:
                if hasattr(os, "geteuid") and os.geteuid() != 0:
                    notes.append("Installing {} via sudo apt-get...".format(", ".join(pkgs)))
                    run_cmd(["sudo", "apt-get", "update", "--allow-releaseinfo-change"], timeout=120)
                    rc, out, err = run_cmd(["sudo", "apt-get", "install", "-y"] + pkgs, timeout=300)
                    if rc != 0:
                        return {"ok": False, "error": "Failed installing {}:\n{}\n{}".format(", ".join(pkgs), out[-600:], err[-600:])}
                else:
                    run_apt_update_tolerant()
                    rc, out = apt_install_packages(pkgs)
                    if rc != 0:
                        return {"ok": False, "error": "Failed installing {}:\n{}".format(", ".join(pkgs), out[-800:])}
                notes.append("Installed minimal client package(s): {}.".format(", ".join(pkgs)))
        else:
            notes.append("Minimal viewer already installed (xtigervncviewer present — 0 kB added).")

    # 2. Write client.conf, /usr/local/bin/remote-chromium launcher, and .desktop shortcuts
    cfg_dir = os.path.join(client_home, ".config", "remote-browser")
    conf_path = os.path.join(cfg_dir, "client.conf")
    passwd_path = os.path.join(cfg_dir, "passwd")
    launcher_path = os.path.join(root_dir, "usr", "local", "bin", "remote-chromium")
    local_bin_launcher = os.path.join(client_home, ".local", "bin", "remote-chromium")
    app_desktop_path = os.path.join(client_home, ".local", "share", "applications", "remote-chromium.desktop")
    desktop_dir = os.path.join(client_home, "Desktop")
    desktop_icon_path = os.path.join(desktop_dir, "Modern-Chromium-Remote.desktop")
    baseline_dir = os.path.join(client_home, ".local", "share", "remote-browser-backups", "baseline")

    conf_data = {
        "HOST_USER": host_user,
        "PRIMARY_HOST": primary_host,
        "FALLBACK_IP": fallback_ip,
        "SEAT": str(seat),
        "PROFILE": profile,
        "AUDIO_MODE": audio_mode,
        "QUALITY_LEVEL": str(quality),
        "COMPRESS_LEVEL": str(compress),
        "FULLSCREEN": "1" if fullscreen else "0",
        "PASSWD_FILE": "$HOME/.config/remote-browser/passwd",
    }

    if dry_run:
        notes.append("[DRY-RUN] Would capture immutable baseline at {} (once) and write {}, {}, and {}".format(
            baseline_dir, conf_path, launcher_path, app_desktop_path
        ))
    else:
        _, base_msg = capture_once_baseline(
            baseline_dir=baseline_dir,
            tracked_paths=[
                ("launcher_sys", launcher_path),
                ("launcher_user", local_bin_launcher),
                ("app_desktop", app_desktop_path),
                ("desktop_icon", desktop_icon_path),
            ],
            owner_fn=lambda p: chown_to_user(p, user_name, root_dir=root_dir),
        )
        notes.append(base_msg)
        os.makedirs(cfg_dir, exist_ok=True)
        chown_to_user(cfg_dir, user_name, root_dir=root_dir)
        atomic_write(conf_path, render_client_conf(conf_data), mode=0o644)
        chown_to_user(conf_path, user_name, root_dir=root_dir)

        launcher_text = render_remote_chromium_launcher()
        if live and hasattr(os, "geteuid") and os.geteuid() != 0:
            local_tmp = os.path.join(cfg_dir, "remote-chromium.tmp")
            atomic_write(local_tmp, launcher_text, mode=0o755)
            rc_inst, _, err_inst = run_cmd(["sudo", "install", "-m", "755", local_tmp, launcher_path], timeout=20)
            os.remove(local_tmp)
            if rc_inst != 0:
                # Fallback to ~/.local/bin/remote-chromium if sudo unavailable
                launcher_path = os.path.join(client_home, ".local", "bin", "remote-chromium")
                atomic_write(launcher_path, launcher_text, mode=0o755)
                notes.append("Installed launcher to {} (no sudo needed).".format(launcher_path))
            else:
                notes.append("Installed launcher to {}.".format(launcher_path))
        else:
            atomic_write(launcher_path, launcher_text, mode=0o755)
            notes.append("Installed launcher to {}.".format(launcher_path))

        desktop_exec = "/usr/local/bin/remote-chromium" if launcher_path.endswith(os.path.join("usr", "local", "bin", "remote-chromium")) else launcher_path
        desktop_text = render_pi_desktop_entry(launcher_path=desktop_exec)
        atomic_write(app_desktop_path, desktop_text, mode=0o755)
        chown_to_user(app_desktop_path, user_name, root_dir=root_dir)
        if os.path.isdir(desktop_dir) or not live:
            atomic_write(desktop_icon_path, desktop_text, mode=0o755)
            chown_to_user(desktop_icon_path, user_name, root_dir=root_dir)
            if live and shutil.which("gio"):
                run_cmd(["gio", "set", desktop_icon_path, "metadata::trusted", "true"], timeout=5)
        if live and shutil.which("update-desktop-database"):
            run_cmd(["update-desktop-database", os.path.dirname(app_desktop_path)], timeout=10)
        notes.append("Created one-click desktop/menu icon: Modern Chromium (Remote).")

    # 3. SSH keygen, known_hosts, ssh-copy-id & optional VNC password sync on live Linux
    if live:
        notes.extend(
            _ensure_ssh_key_and_trust(
                client_home=client_home,
                host_user=host_user,
                primary_host=primary_host,
                fallback_ip=fallback_ip,
                sync_vnc_passwd=sync_vnc_passwd,
                dry_run=dry_run,
                non_interactive=non_interactive,
            )
        )

    return {
        "ok": True,
        "dry_run": dry_run,
        "client_user": user_name,
        "config_path": conf_path,
        "passwd_path": passwd_path,
        "launcher_path": launcher_path,
        "notes": notes,
    }


def read_client_config(client_user=None, root_dir="/"):
    # type: (Optional[str], str) -> Tuple[str, Dict[str, str]]
    """Read ~/.config/remote-browser/client.conf into a dict."""
    user_name = client_user or os.environ.get("SUDO_USER") or os.environ.get("USER") or "pi"
    client_home = resolve_user_home(user_name, root_dir=root_dir)
    conf_path = os.path.join(client_home, ".config", "remote-browser", "client.conf")
    data = {}  # type: Dict[str, str]
    if not os.path.isfile(conf_path):
        return conf_path, data
    with open(conf_path, "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
                v = v[1:-1]
            data[k.strip()] = v
    return conf_path, data


def update_client_config(
    host_spec=None,
    fallback_ip=None,
    seat=None,
    profile=None,
    audio_mode=None,
    quality=None,
    compress=None,
    fullscreen=None,
    client_user=None,
    root_dir="/",
    dry_run=False,
):
    # type: (Optional[str], Optional[str], Optional[int], Optional[str], Optional[str], Optional[int], Optional[int], Optional[bool], Optional[str], str, bool) -> Dict[str, object]
    """Inspect or atomically update ~/.config/remote-browser/client.conf with Before->After diff."""
    user_name = client_user or os.environ.get("SUDO_USER") or os.environ.get("USER") or "pi"
    conf_path, current = read_client_config(client_user=user_name, root_dir=root_dir)
    if not current:
        return {
            "ok": False,
            "error": "Client configuration not found at {}.".format(conf_path),
            "fix": "remote-browser client install --host user@browser-host.local",
        }

    if seat is not None and (seat < 1 or seat > 8):
        return {"ok": False, "error": "Seat must be between 1 and 8 (got {}).".format(seat)}
    if profile is not None and profile not in ("fast", "crisp"):
        return {"ok": False, "error": "Profile must be 'fast' or 'crisp' (got '{}').".format(profile)}
    if audio_mode is not None and audio_mode not in ("pcm", "opus", "off"):
        return {"ok": False, "error": "Audio mode must be 'pcm', 'opus', or 'off' (got '{}').".format(audio_mode)}
    if quality is not None and (quality < 1 or quality > 9):
        return {"ok": False, "error": "Quality must be between 1 and 9 (got {}).".format(quality)}
    if compress is not None and (compress < 0 or compress > 9):
        return {"ok": False, "error": "Compression must be between 0 and 9 (got {}).".format(compress)}

    updated = dict(current)
    if host_spec is not None:
        h_user, h_primary = parse_user_at_host(host_spec)
        updated["HOST_USER"] = h_user
        updated["PRIMARY_HOST"] = h_primary
    if fallback_ip is not None:
        updated["FALLBACK_IP"] = fallback_ip.strip()
    if seat is not None:
        updated["SEAT"] = str(seat)
    if profile is not None:
        updated["PROFILE"] = profile
    if audio_mode is not None:
        updated["AUDIO_MODE"] = audio_mode
    if quality is not None:
        updated["QUALITY_LEVEL"] = str(quality)
    if compress is not None:
        updated["COMPRESS_LEVEL"] = str(compress)
    if fullscreen is not None:
        updated["FULLSCREEN"] = "1" if fullscreen else "0"

    ordered_keys = [
        "HOST_USER",
        "PRIMARY_HOST",
        "FALLBACK_IP",
        "SEAT",
        "PROFILE",
        "AUDIO_MODE",
        "QUALITY_LEVEL",
        "COMPRESS_LEVEL",
        "FULLSCREEN",
        "PASSWD_FILE",
    ]
    changes = []  # type: List[Tuple[str, str, str]]
    for k in ordered_keys:
        old_v = current.get(k, "")
        new_v = updated.get(k, "")
        if old_v != new_v:
            changes.append((k, old_v, new_v))

    if changes and not dry_run:
        atomic_write(conf_path, render_client_conf(updated), mode=0o644)
        chown_to_user(conf_path, user_name, root_dir=root_dir)

    return {
        "ok": True,
        "config_path": conf_path,
        "client_user": user_name,
        "config": updated,
        "changes": changes,
        "changed": bool(changes),
        "dry_run": dry_run,
    }
