"""Python 3.6+ system helpers: OS/arch detection, dpkg lock wait, tolerant APT runner, browser audit."""

import os
import platform
import shutil
import socket
import subprocess
import sys
import time
from typing import Dict, List, Optional, Tuple

APT_LOCK_FILES = (
    "/var/lib/dpkg/lock-frontend",
    "/var/lib/dpkg/lock",
    "/var/lib/apt/lists/lock",
    "/var/cache/apt/archives/lock",
)


def is_live_linux_root(root_dir="/"):
    # type: (str) -> bool
    return os.name == "posix" and os.path.realpath(root_dir) == os.path.realpath("/")


def run_cmd(cmd, timeout=180, input_text=None, env=None):
    # type: (List[str], int, Optional[str], Optional[Dict[str, str]]) -> Tuple[int, str, str]
    try:
        proc = subprocess.run(
            cmd,
            input=input_text,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            timeout=timeout,
            env=env,
        )
        return proc.returncode, (proc.stdout or ""), (proc.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, "", str(exc)


def atomic_write(path, content, mode=None):
    # type: (str, str, Optional[int]) -> None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = path + ".remote-browser-tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content.replace("\r\n", "\n"))
    if mode is not None and os.name == "posix":
        os.chmod(tmp_path, mode)
    os.replace(tmp_path, path)


def parse_os_release(root_dir="/"):
    # type: (str) -> Dict[str, str]
    path = os.path.join(root_dir, "etc", "os-release")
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


def detect_arch():
    # type: () -> str
    return platform.machine().lower()


def resolve_user_home(username, root_dir="/"):
    # type: (str, str) -> str
    if is_live_linux_root(root_dir):
        try:
            import pwd

            return pwd.getpwnam(username).pw_dir
        except Exception:
            pass
    return os.path.join(root_dir, "home", username)


def chown_to_user(path, username, root_dir="/"):
    # type: (str, str, str) -> None
    if not is_live_linux_root(root_dir):
        return
    try:
        import pwd

        pw = pwd.getpwnam(username)
        os.chown(path, pw.pw_uid, pw.pw_gid)
    except Exception:
        pass


def detect_untouched_browsers():
    # type: () -> Dict[str, str]
    """Check installed native browsers so we can confirm we never modify or remove them."""
    found = {}  # type: Dict[str, str]
    if os.name != "posix" or not shutil.which("dpkg-query"):
        return found
    for pkg in ("chromium-browser", "google-chrome-stable"):
        rc, out, _ = run_cmd(["dpkg-query", "-W", "-f=${Status}\t${Version}", pkg], timeout=10)
        if rc == 0 and "\t" in out:
            st, ver = out.split("\t", 1)
            if "install ok installed" in st:
                found[pkg] = ver.strip()
    return found


def wait_for_dpkg_locks(timeout_sec=180, poll_interval=3):
    # type: (int, int) -> bool
    """Wait politely for /var/lib/dpkg/lock-frontend (e.g. unattended-upgrades) without killing dpkg."""
    if os.name != "posix":
        return True
    try:
        import fcntl
    except ImportError:
        return True

    deadline = time.time() + max(0, timeout_sec)
    printed = False
    while True:
        busy_path = None
        for lp in APT_LOCK_FILES:
            if not os.path.exists(lp):
                continue
            fd = None
            try:
                fd = os.open(lp, os.O_RDWR)
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                busy_path = lp
                break
            finally:
                if fd is not None:
                    try:
                        os.close(fd)
                    except OSError:
                        pass
        if busy_path is None:
            return True
        if time.time() >= deadline:
            return False
        if not printed:
            sys.stdout.write("[WAIT] Waiting for dpkg/apt lock ({}) to clear...\n".format(busy_path))
            sys.stdout.flush()
            printed = True
        time.sleep(max(1, poll_interval))


def run_apt_update_tolerant():
    # type: () -> Tuple[int, str]
    """Run apt-get update tolerating non-fatal EOL repo warnings (e.g. archive.canonical.com)."""
    wait_for_dpkg_locks()
    rc, out, err = run_cmd(["apt-get", "update", "--allow-releaseinfo-change"], timeout=120)
    combined = (out + "\n" + err).strip()
    if rc != 0 and "not understood" in combined.lower():
        rc, out, err = run_cmd(["apt-get", "update"], timeout=120)
        combined = (out + "\n" + err).strip()
    return rc, combined


def apt_install_packages(packages):
    # type: (List[str]) -> Tuple[int, str]
    wait_for_dpkg_locks()
    env = dict(os.environ)
    env["DEBIAN_FRONTEND"] = "noninteractive"
    rc, out, err = run_cmd(["apt-get", "install", "-y"] + list(packages), timeout=600, env=env)
    return rc, (out + "\n" + err).strip()


def tcp_port_reachable(host, port=22, timeout=2.0):
    # type: (str, int, float) -> bool
    sock = None
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        return True
    except OSError:
        return False
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
