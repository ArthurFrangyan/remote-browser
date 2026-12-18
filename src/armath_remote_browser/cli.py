"""Command-line interface for armath-remote-browser (Python 3.6+ stdlib, zero PYTHONPATH)."""

import argparse
import os
import sys
from typing import List, Optional

from . import __version__
from .client_setup import install_client
from .doctor import run_doctor
from .host_setup import install_host, manage_host_seats
from .sysutils import is_live_linux_root
from .uninstall import run_uninstall


def _require_sudo_for_live(root_dir, dry_run, label):
    # type: (str, bool, str) -> Optional[str]
    if dry_run or not is_live_linux_root(root_dir):
        return None
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        return "{} requires root privileges on Linux. Please re-run with sudo.".format(label)
    return None


def build_parser():
    # type: () -> argparse.ArgumentParser
    parser = argparse.ArgumentParser(
        prog="armath-remote-browser",
        description="Remote Modern Browser for Raspberry Pi (Ubuntu 64-bit Host + 32-bit Pi Client, smooth WebGL visuals + isolated audio).",
    )
    parser.add_argument("--version", action="version", version="armath-remote-browser {}".format(__version__))
    sub = parser.add_subparsers(dest="command")

    # HOST subcommands
    p_host = sub.add_parser("host", help="Configure and manage the 64-bit Ubuntu Browser Host PC.")
    host_sub = p_host.add_subparsers(dest="host_action")

    p_h_inst = host_sub.add_parser("install", help="Install Flatpak Chromium, TigerVNC, Openbox, isolated PulseAudio & systemd seats.")
    p_h_inst.add_argument("--user", default=os.environ.get("SUDO_USER") or "armath", help="Desktop username owning VNC seats (default: armath).")
    p_h_inst.add_argument("--seats", type=int, default=1, help="Number of isolated Pi seats :1..:N to enable (default: 1).")
    p_h_inst.add_argument("--browser", choices=["chromium", "chrome"], default="chromium", help="Flatpak browser (default: chromium, 100%% open-source).")
    p_h_inst.add_argument("--geometry", default="1280x720", help="Default seat geometry (default: 1280x720).")
    p_h_inst.add_argument("--vnc-password-file", default=None, help="Optional plaintext password file for non-interactive setup.")
    p_h_inst.add_argument("--root", default="/", help="System root directory (for testing).")
    p_h_inst.add_argument("--dry-run", action="store_true", help="Preview changes without modifying the machine.")

    p_h_seat = host_sub.add_parser("seat", help="List, add, or remove virtual Raspberry Pi seats (:1..:8).")
    p_h_seat.add_argument("action", choices=["list", "add", "remove"])
    p_h_seat.add_argument("seat_num", nargs="?", type=int, default=None, help="Seat number (1..8).")
    p_h_seat.add_argument("--user", default=os.environ.get("SUDO_USER") or "armath")
    p_h_seat.add_argument("--root", default="/")

    # CLIENT subcommands
    p_client = sub.add_parser("client", help="Configure a 32-bit Raspberry Pi thin client (~585 kB).")
    client_sub = p_client.add_subparsers(dest="client_action")

    p_c_inst = client_sub.add_parser("install", help="Install tigervnc-viewer, SSH keys, and 1-click remote-chromium launcher.")
    p_c_inst.add_argument("--host", default="armath@armath-pc.local", help="Host spec user@hostname (default: armath@armath-pc.local).")
    p_c_inst.add_argument("--fallback-ip", default="", help="Optional fallback LAN IP if mDNS (.local) is blocked (e.g. 192.168.1.52).")
    p_c_inst.add_argument("--seat", type=int, default=1, help="Seat number on Ubuntu Host (:1, :2, ... default: 1).")
    p_c_inst.add_argument("--profile", choices=["fast", "crisp"], default="fast", help="fast=720p smooth video (default), crisp=native 1080p.")
    p_c_inst.add_argument("--audio", choices=["pcm", "opus", "off"], default="pcm", help="Isolated audio stream mode (default: pcm via pre-installed ALSA aplay).")
    p_c_inst.add_argument("--quality", type=int, default=7, help="Tight JPEG quality 1..9 (default: 7).")
    p_c_inst.add_argument("--compress", type=int, default=2, help="Tight zlib compression 0..9 (default: 2).")
    p_c_inst.add_argument("--windowed", action="store_true", help="Start windowed instead of fullscreen.")
    p_c_inst.add_argument("--no-passwd-sync", action="store_true", help="Do not copy ~/.vnc/passwd from host.")
    p_c_inst.add_argument("--user", default=None, help="Local Pi username (default: current user).")
    p_c_inst.add_argument("--root", default="/")
    p_c_inst.add_argument("--dry-run", action="store_true", help="Preview changes without modifying the Pi.")

    # DOCTOR / STATUS
    for cmd_name in ("doctor", "status"):
        p_doc = sub.add_parser(cmd_name, help="Run end-to-end health checks for network, SSH, VNC, audio sink, and legacy browsers.")
        p_doc.add_argument("--mode", choices=["auto", "host", "client"], default="auto")
        p_doc.add_argument("--user", default=None)
        p_doc.add_argument("--root", default="/")

    # UNINSTALL
    p_un = sub.add_parser("uninstall", help="Cleanly remove armath-remote-browser without touching Chromium 78 or Chrome 77.")
    p_un.add_argument("--mode", choices=["auto", "host", "client"], default="auto")
    p_un.add_argument("--user", default=None)
    p_un.add_argument("--purge-flatpak", action="store_true", help="(Host only) Also uninstall Flatpak Chromium.")
    p_un.add_argument("--purge-profiles", action="store_true", help="(Host only) Also delete isolated chromium-pi-* browser profiles.")
    p_un.add_argument("--purge-backups", action="store_true", help="Also delete archived baseline backup folders.")
    p_un.add_argument("--remove-cli", action="store_true", help="Also remove /opt/armath-remote-browser & /usr/local/bin/armath-remote-browser.")
    p_un.add_argument("--root", default="/")
    p_un.add_argument("--dry-run", action="store_true")

    return parser


def main(argv=None):
    # type: (Optional[List[str]]) -> int
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "host":
        if args.host_action == "install":
            err = _require_sudo_for_live(args.root, args.dry_run, "host install")
            if err:
                sys.stderr.write("ERROR: {}\n".format(err))
                return 1
            res = install_host(
                host_user=args.user,
                seats=args.seats,
                browser=args.browser,
                geometry=args.geometry,
                vnc_password_file=args.vnc_password_file,
                root_dir=args.root,
                dry_run=args.dry_run,
            )
            if not res.get("ok"):
                sys.stderr.write("ERROR: {}\n".format(res.get("error")))
                return 1
            for n in res.get("notes", []):
                print("  * {}".format(n))
            print("OK: Host setup complete for seat(s) {}.".format(res.get("seats")))
            return 0
        if args.host_action == "seat":
            res = manage_host_seats(args.action, seat_num=args.seat_num, host_user=args.user, root_dir=args.root)
            if not res.get("ok"):
                sys.stderr.write("ERROR: {}\n".format(res.get("error")))
                return 1
            print("Configured seats for {}: {}".format(res.get("host_user", args.user), res.get("seats")))
            return 0
        parser.parse_args(["host", "--help"])
        return 0

    if args.command == "client":
        if args.client_action == "install":
            res = install_client(
                host_spec=args.host,
                fallback_ip=args.fallback_ip,
                seat=args.seat,
                profile=args.profile,
                audio_mode=args.audio,
                quality=args.quality,
                compress=args.compress,
                fullscreen=not args.windowed,
                sync_vnc_passwd=not args.no_passwd_sync,
                client_user=args.user,
                root_dir=args.root,
                dry_run=args.dry_run,
            )
            if not res.get("ok"):
                sys.stderr.write("ERROR: {}\n".format(res.get("error")))
                return 1
            for n in res.get("notes", []):
                print("  * {}".format(n))
            print("OK: Raspberry Pi client ready! Click 'Modern Chromium (Remote)' or run: remote-chromium")
            return 0
        parser.parse_args(["client", "--help"])
        return 0

    if args.command in ("doctor", "status"):
        res = run_doctor(mode=args.mode, user=args.user, root_dir=args.root)
        print("=== Armath Remote Browser v{} Doctor ({}) ===".format(__version__, res["mode"]))
        for lvl, name, detail in res["checks"]:
            print("[{:4s}] {:20s}: {}".format(lvl, name, detail))
        return 0 if res["ok"] else 1

    if args.command == "uninstall":
        res = run_uninstall(
            mode=args.mode,
            user=args.user,
            purge_flatpak=args.purge_flatpak,
            purge_profiles=args.purge_profiles,
            purge_backups=args.purge_backups,
            remove_cli=args.remove_cli,
            root_dir=args.root,
            dry_run=args.dry_run,
        )
        for p in res.get("removed", []):
            print("  removed: {}".format(p))
        for n in res.get("notes", []):
            print("  * {}".format(n))
        print("OK: Uninstall ({}) complete.".format(res["mode"]))
        return 0

    parser.print_help()
    return 0
