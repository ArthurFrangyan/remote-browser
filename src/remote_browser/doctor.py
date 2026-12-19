"""End-to-end diagnostics (`doctor` / `status`) for Host (Ubuntu) and Client (Raspberry Pi)."""

import glob
import json
import os
import re
import shutil
from typing import Dict, List, Optional, Tuple

from .sysutils import (
    detect_untouched_browsers,
    is_live_linux_root,
    resolve_user_home,
    run_cmd,
    tcp_port_reachable,
)


def _read_shell_conf(path):
    # type: (str) -> Dict[str, str]
    data = {}  # type: Dict[str, str]
    if not os.path.isfile(path):
        return data
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
                v = v[1:-1]
            data[k.strip()] = v
    return data


def _add(checks, level, name, detail):
    # type: (List[Tuple[str, str, str]], str, str, str) -> None
    checks.append((level, name, detail))


def run_doctor(mode="auto", user=None, root_dir="/"):
    # type: (str, Optional[str], str) -> Dict[str, object]
    live = is_live_linux_root(root_dir)
    uname = user or os.environ.get("SUDO_USER") or os.environ.get("USER") or "pi"
    home = resolve_user_home(uname, root_dir=root_dir)
    cfg_dir = os.path.join(home, ".config", "remote-browser")
    host_json = os.path.join(cfg_dir, "host.json")
    client_conf = os.path.join(cfg_dir, "client.conf")

    resolved_mode = mode
    if resolved_mode == "auto":
        if os.path.isfile(host_json):
            resolved_mode = "host"
        elif os.path.isfile(client_conf):
            resolved_mode = "client"
        else:
            resolved_mode = "client"

    checks = []  # type: List[Tuple[str, str, str]]

    # 1. Native browser preservation audit
    browsers = detect_untouched_browsers()
    if browsers:
        _add(checks, "OK", "Legacy Browsers", ", ".join("{}={}".format(k, v) for k, v in sorted(browsers.items())) + " (untouched)")
    else:
        _add(checks, "INFO", "Legacy Browsers", "None detected via dpkg on this host")

    if resolved_mode == "host":
        unit_file = os.path.join(root_dir, "etc", "systemd", "system", "remote-browser@.service")
        xstartup = os.path.join(cfg_dir, "xstartup-seat.sh")
        _add(checks, "OK" if os.path.isfile(unit_file) else "FAIL", "Systemd Unit", unit_file)
        _add(checks, "OK" if os.path.isfile(xstartup) else "FAIL", "Seat Startup", xstartup)

        seats = [1]
        if os.path.isfile(host_json):
            with open(host_json, "r", encoding="utf-8") as fh:
                meta = json.load(fh)
            seats = list(meta.get("seats", [1]))
            _add(checks, "OK", "Host Config", "user={}, browser={}, seats={}".format(
                meta.get("host_user"), meta.get("app_id"), seats
            ))
        else:
            _add(checks, "WARN", "Host Config", "Missing {}".format(host_json))

        if live:
            for bin_name in ("vncserver", "flatpak", "openbox", "pactl", "parec", "sshd"):
                found = shutil.which(bin_name) or (os.path.isfile("/usr/sbin/" + bin_name) and "/usr/sbin/" + bin_name)
                _add(checks, "OK" if found else "FAIL", "Binary " + bin_name, str(found or "NOT FOUND"))
            rc_vnc, out_vnc, _ = run_cmd(["vncserver", "-list"], timeout=10)
            _add(checks, "OK" if (rc_vnc == 0 and ":1" in out_vnc) else "WARN", "vncserver -list", out_vnc.strip() or "no active display")
            rc_pa, out_pa, _ = run_cmd(["pactl", "list", "short", "sinks"], timeout=10)
            has_sink = rc_pa == 0 and "remote_browser_seat_" in out_pa
            _add(checks, "OK" if has_sink else "WARN", "Virtual Audio Sink", "remote_browser_seat_* active (isolated from PC speakers)" if has_sink else "Not loaded yet (starts with seat)")

            logs = sorted(glob.glob(os.path.join(home, ".vnc", "*.log")))
            if logs:
                with open(logs[-1], "r", encoding="utf-8", errors="replace") as fh:
                    tail = " | ".join(ln.strip() for ln in fh.readlines()[-3:] if ln.strip())
                _add(checks, "INFO", "Latest VNC Log", "{} -> {}".format(os.path.basename(logs[-1]), tail))
    else:
        launcher = os.path.join(root_dir, "usr", "local", "bin", "remote-chromium")
        _add(checks, "OK" if os.path.isfile(launcher) else "FAIL", "Client Launcher", launcher)
        conf = _read_shell_conf(client_conf)
        if conf:
            _add(checks, "OK", "Client Config", "host={}@{} (fallback={}), seat=:{}, profile={}, audio={}".format(
                conf.get("HOST_USER", "user"),
                conf.get("PRIMARY_HOST", "?"),
                conf.get("FALLBACK_IP", "none") or "none",
                conf.get("SEAT", "1"),
                conf.get("PROFILE", "fast"),
                conf.get("AUDIO_MODE", "pcm"),
            ))
        else:
            _add(checks, "WARN", "Client Config", "Missing {}".format(client_conf))

        if live:
            for bin_name in ("xtigervncviewer", "ssh", "aplay"):
                found = shutil.which(bin_name)
                _add(checks, "OK" if found else "FAIL", "Binary " + bin_name, str(found or "NOT FOUND"))
            host_user = conf.get("HOST_USER", "user")
            primary = conf.get("PRIMARY_HOST", "")
            fallback = conf.get("FALLBACK_IP", "")
            seat = conf.get("SEAT", "1")

            reachable = ""
            for h in (primary, fallback):
                if h and tcp_port_reachable(h, port=22, timeout=2.0):
                    reachable = h
                    _add(checks, "OK", "Host SSH Port 22", "{} reachable".format(h))
                    break
                elif h:
                    _add(checks, "WARN", "Host SSH Port 22", "{} unreachable".format(h))

            if reachable:
                target = "{}@{}".format(host_user, reachable)
                rc_ssh, out_ssh, err_ssh = run_cmd(
                    [
                        "ssh",
                        "-o",
                        "BatchMode=yes",
                        "-o",
                        "ConnectTimeout=4",
                        target,
                        "vncserver -list 2>/dev/null; echo '---SINKS---'; pactl list short sinks 2>/dev/null || true",
                    ],
                    timeout=10,
                )
                if rc_ssh == 0:
                    _add(checks, "OK", "Passwordless SSH", "Key auth verified on {}".format(target))
                    has_disp = bool(re.search(r"(?m)^:" + re.escape(seat) + r"\b", out_ssh))
                    _add(checks, "OK" if has_disp else "WARN", "Remote Display :" + seat, "running" if has_disp else "stopped (launcher will auto-start on click)")
                    has_sink = ("remote_browser_seat_" + seat) in out_ssh
                    _add(checks, "OK" if has_sink else "WARN", "Remote Audio Sink", "remote_browser_seat_{} ready".format(seat) if has_sink else "will initialize when display starts")
                else:
                    _add(checks, "FAIL", "Passwordless SSH", "BatchMode SSH failed ({}). Run `ssh-copy-id {}`.".format(err_ssh.strip(), target))

    ok = not any(lvl == "FAIL" for lvl, _, _ in checks)
    return {"ok": ok, "mode": resolved_mode, "checks": checks}
