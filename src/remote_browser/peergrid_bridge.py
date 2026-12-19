"""Optional, zero-coupling PeerGrid integration bridge for remote-browser.

- If `peergrid` is NOT installed, every function degrades cleanly with zero errors so
  `remote-browser` stays 100% standalone.
- When `peergrid` IS installed:
  - Ubuntu Host (`host install`) advertises `remote-browser-host` with its free seat count.
  - Raspberry Pi Client (`client discover` / `client install --auto`) queries
    `peergrid find --service remote-browser-host --best-idle --json` to pick the healthiest,
    least-loaded Ubuntu Browser Host PC automatically with zero typing!

Pure Python 3.6.9+ stdlib only.
"""

import json
import shutil
import subprocess
from typing import Callable, Dict, List, Optional, Tuple


def _default_runner(cmd, timeout=5):
    # type: (List[str], int) -> Tuple[int, str, str]
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, "", str(exc)


def register_host_with_peergrid(host_user, seats=1, port=5901, runner=None, peergrid_bin=None):
    # type: (str, int, int, Optional[Callable[[List[str]], Tuple[int, str, str]]], Optional[str]) -> Dict[str, object]
    """Best-effort advertise `remote-browser-host` into PeerGrid if installed."""
    exe = peergrid_bin if peergrid_bin is not None else (shutil.which("peergrid") or "")
    if not exe and runner is None:
        return {"ok": False, "skipped": True, "reason": "peergrid_not_installed"}

    cmd = [
        exe or "peergrid",
        "service",
        "register",
        "remote-browser-host",
        "--provider",
        "remote-browser",
        "--port",
        str(int(port)),
        "--free-seats",
        str(max(1, int(seats))),
        "--json",
    ]
    fn = runner if runner is not None else _default_runner
    rc, out, err = fn(cmd)
    if rc != 0:
        return {"ok": False, "skipped": False, "reason": (err or out or "peergrid_error").strip()}
    try:
        parsed = json.loads(out) if out.strip() else {"ok": True}
    except ValueError:
        parsed = {"ok": True}
    return {
        "ok": bool(parsed.get("ok", True)),
        "skipped": False,
        "host_user": host_user,
        "free_seats": int(seats),
        "port": int(port),
    }


def discover_host_via_peergrid(default_host_user="user", runner=None, peergrid_bin=None):
    # type: (str, Optional[Callable[[List[str]], Tuple[int, str, str]]], Optional[str]) -> Dict[str, object]
    """Query PeerGrid for the healthiest, least-loaded `remote-browser-host` PC."""
    exe = peergrid_bin if peergrid_bin is not None else (shutil.which("peergrid") or "")
    if not exe and runner is None:
        return {"found": False, "reason": "peergrid_not_installed"}

    cmd = [exe or "peergrid", "find", "--service", "remote-browser-host", "--best-idle", "--json"]
    fn = runner if runner is not None else _default_runner
    rc, out, err = fn(cmd)
    if rc != 0 or not out.strip():
        return {"found": False, "reason": (err or out or "no_host_found").strip()}
    try:
        data = json.loads(out)
    except ValueError:
        return {"found": False, "reason": "invalid_peergrid_json"}

    best = data.get("best")
    if not isinstance(best, dict):
        return {"found": False, "reason": "no_online_host"}

    hostname = str(best.get("hostname") or "").strip()
    primary_ip = str(best.get("primary_ip") or "").strip()
    desk_name = str(best.get("desk_name") or hostname or best.get("hardware_id") or "").strip()
    svcs = best.get("services", {}) if isinstance(best.get("services"), dict) else {}
    svc_meta = svcs.get("remote-browser-host", {}).get("metadata", {}) if isinstance(svcs.get("remote-browser-host"), dict) else {}
    host_user = str(svc_meta.get("host_user") or default_host_user or "user").strip()

    primary_host = (hostname + ".local") if (hostname and "." not in hostname) else (hostname or primary_ip)
    host_spec = "{}@{}".format(host_user, primary_host) if primary_host else ""
    return {
        "found": bool(host_spec),
        "host_spec": host_spec,
        "host_user": host_user,
        "primary_host": primary_host,
        "fallback_ip": primary_ip if primary_ip != primary_host else "",
        "desk_name": desk_name,
        "hardware_id": str(best.get("hardware_id", "")),
        "idle_score": int(best.get("idle_score", 0) or 0),
        "helper_state": str(best.get("helper_state", "unknown")),
        "candidates_count": len(data.get("candidates", [])) if isinstance(data.get("candidates"), list) else 1,
    }
