"""Best-practice POSIX/TUI CLI for remote-browser (Python 3.6+ stdlib, zero PYTHONPATH)."""

import argparse
import difflib
import json
import os
import shlex
import shutil
import subprocess
import sys
from typing import Callable, List, Optional, Tuple

from . import BUNDLE_PATH, __version__
from .client_setup import install_client, read_client_config, update_client_config
from .doctor import run_doctor
from .host_setup import install_host, manage_host_seats
from .i18n import render_menu_desktop_entry
from .options import (
    GEOMETRY_PRESETS,
    HOST_TOGGLE_OPTIONS,
    default_browser_id,
    default_host_options,
    describe_host_options,
    enabled_browser_options,
    host_options_from_meta,
    host_options_to_cli_flags,
    resolve_browser_option,
    should_show_browser_picker,
)
from .peergrid_bridge import discover_host_via_peergrid
from .selfinstall import inspect_installed, install_single_file, version_tuple
from .sysutils import detect_arch, is_live_linux_root, parse_os_release, resolve_user_home
from .tui import (
    EXIT_ERROR,
    EXIT_INTERRUPTED,
    EXIT_OK,
    EXIT_PERMISSION,
    EXIT_USAGE,
    Console,
    bash_completion_script,
)
from .uninstall import run_uninstall


def _build_sudo_cmd(raw_argv=None, fallback_cmd="remote-browser host install"):
    # type: (Optional[List[str]], str) -> Tuple[List[str], str]
    """Return (exec_argv_without_sudo, copy_paste_sudo_display) preserving exact flags."""
    if raw_argv is not None:
        if BUNDLE_PATH and os.path.isfile(str(BUNDLE_PATH)):
            exec_cmd = [sys.executable, "-B", str(BUNDLE_PATH)] + list(raw_argv)
            display = "sudo bash {} {}".format(
                shlex.quote(os.path.basename(str(BUNDLE_PATH))),
                " ".join(shlex.quote(a) for a in raw_argv),
            ).strip()
        else:
            prog = os.path.basename(sys.argv[0]) or "remote-browser"
            exec_cmd = [sys.executable, "-B", os.path.realpath(sys.argv[0])] + list(raw_argv)
            display = "sudo {} {}".format(
                shlex.quote(prog),
                " ".join(shlex.quote(a) for a in raw_argv),
            ).strip()
        return exec_cmd, display
    return [], "sudo {}".format(fallback_cmd)


def _require_sudo_for_live(
    root_dir,
    dry_run,
    cmd_hint,
    why="This operation installs packages or writes systemd/system files under /etc or /usr/local.",
    supports_dry_run=True,
    raw_argv=None,
    force_non_root=False,
):
    # type: (str, bool, str, str, bool, Optional[List[str]], bool) -> Optional[Tuple[str, str, str, List[str]]]
    if dry_run:
        return None
    if not force_non_root:
        if not is_live_linux_root(root_dir):
            return None
        if not (hasattr(os, "geteuid") and os.geteuid() != 0):
            return None
    exec_cmd, display = _build_sudo_cmd(raw_argv=raw_argv, fallback_cmd=cmd_hint)
    fix = display
    if supports_dry_run:
        fix += "\n       (Tip: add -n / --dry-run to preview safely without sudo.)"
    return ("Administrator privileges required (not running as root).", why, fix, exec_cmd)


def _enforce_root_or_elevate(
    args,
    con,
    cmd_hint,
    why="This operation installs packages or writes systemd/system files under /etc or /usr/local.",
    supports_dry_run=True,
    dry_run=False,
    input_fn=None,
    sudo_runner=None,
    force_non_root=False,
):
    # type: (argparse.Namespace, Console, str, str, bool, bool, Optional[Callable[[str], str]], Optional[Callable[[List[str]], int]], bool) -> Optional[int]
    """Fail fast on missing root privileges; offer 1-key sudo re-run on interactive TTY only."""
    raw_argv = getattr(args, "_raw_argv", None)
    perm_err = _require_sudo_for_live(
        args.root,
        dry_run,
        cmd_hint=cmd_hint,
        why=why,
        supports_dry_run=supports_dry_run,
        raw_argv=raw_argv,
        force_non_root=force_non_root,
    )
    if not perm_err:
        return None
    problem, reason, fix, exec_cmd = perm_err
    con.error_box(problem, reason, fix)

    can_prompt = (
        (con.interactive or input_fn is not None)
        and not getattr(args, "yes", False)
        and not getattr(args, "json", False)
        and not getattr(args, "quiet", False)
        and bool(exec_cmd)
    )
    sudo_bin = "sudo" if sudo_runner is not None else shutil.which("sudo")
    if can_prompt and sudo_bin:
        if con.confirm("Re-run this command with sudo now?", default_yes=True, assume_yes=False, input_fn=input_fn):
            full = [sudo_bin] + exec_cmd
            if sudo_runner is not None:
                return int(sudo_runner(full))
            try:
                return int(subprocess.run(full).returncode)
            except OSError as exc:
                con.error_box("Failed to run sudo.", str(exc), fix)
                return EXIT_ERROR
    return EXIT_PERMISSION


def _make_console(args, stdout=None, stderr=None, stdin=None):
    # type: (argparse.Namespace, Optional[object], Optional[object], Optional[object]) -> Console
    color = "never" if getattr(args, "no_color", False) else getattr(args, "color", "auto")
    return Console(
        color_mode=color,
        quiet=getattr(args, "quiet", False),
        verbose=getattr(args, "verbose", False),
        stdout=stdout,
        stderr=stderr,
        stdin=stdin,
    )


def _cmd_host_install(args, con, input_fn=None):
    # type: (argparse.Namespace, Console, Optional[Callable[[str], str]]) -> int
    perm_rc = _enforce_root_or_elevate(
        args,
        con,
        cmd_hint="remote-browser host install",
        why="Host setup installs Flatpak, TigerVNC, Openbox, PulseAudio, and systemd units under /etc/systemd/system.",
        dry_run=args.dry_run,
        input_fn=input_fn,
    )
    if perm_rc is not None:
        return perm_rc

    os_rel = parse_os_release(root_dir=args.root)
    b_opt, b_err = resolve_browser_option(args.browser, os_rel=os_rel)
    if b_opt is None:
        con.error_box(
            b_err,
            why="Only enabled browser strategies can be installed in this release.",
            fix="remote-browser host options",
        )
        return EXIT_USAGE

    autostart = bool(getattr(args, "autostart", True))
    host_audio = bool(getattr(args, "host_audio", True))
    menu_shortcut = bool(getattr(args, "menu_shortcut", True))
    desktop_shortcut = bool(getattr(args, "desktop_shortcut", False))
    update_browser = bool(getattr(args, "update_browser", False))

    con.banner(
        "Remote Browser v{} — Ubuntu Host Setup".format(__version__),
        "64-bit Flatpak Chromium + TigerVNC localhost seats + optional isolated audio",
    )
    con.kv_table(
        [
            ("Desktop User", args.user),
            ("Browser", "{} [{}]".format(b_opt["label"], b_opt["tier_badge"])),
            ("Virtual Seats", "1..{} (127.0.0.1:5901..590{})".format(args.seats, args.seats)),
            ("Geometry", args.geometry),
            ("Auto-start on boot", "ON" if autostart else "OFF (--no-autostart)"),
            ("Stream audio to Pis", "ON (silent on Host PC)" if host_audio else "OFF (--no-host-audio)"),
            ("Applications Menu icon", "ON" if menu_shortcut else "OFF (--no-menu-shortcut)"),
            ("Host Desktop icon", "ON (--desktop-shortcut)" if desktop_shortcut else "OFF"),
            ("Update existing Flatpak", "ON (--update-browser)" if update_browser else "OFF"),
            ("Mode", "DRY-RUN (no files changed)" if args.dry_run else "APPLY"),
        ]
    )

    if not args.dry_run:
        if not con.confirm(
            "\nProceed with Ubuntu Host setup (existing browsers on this PC stay untouched)?",
            default_yes=True,
            assume_yes=getattr(args, "yes", False),
            input_fn=input_fn,
        ):
            con.write_out("{} Cancelled — zero files were modified.".format(con.badge("SKIP", "CANCELLED")))
            return EXIT_OK

    res = install_host(
        host_user=args.user,
        seats=args.seats,
        browser=str(b_opt["id"]),
        geometry=args.geometry,
        vnc_password_file=args.vnc_password_file,
        root_dir=args.root,
        dry_run=args.dry_run,
        autostart=autostart,
        host_audio=host_audio,
        menu_shortcut=menu_shortcut,
        desktop_shortcut=desktop_shortcut,
        update_browser=update_browser,
    )
    if not res.get("ok"):
        con.error_box(
            str(res.get("error", "Host setup failed.")),
            why="Check network connectivity, architecture (x86_64 required), and APT health.",
            fix="sudo apt-repo-guard diagnose && sudo remote-browser doctor --mode host",
        )
        return EXIT_ERROR

    con.section("Summary")
    for note in res.get("notes", []):
        con.write_out("  {} {}".format(con.badge("OK" if not args.dry_run else "INFO", "STEP"), note))
    con.write_out("")
    con.write_out(
        "{} Host setup complete for seat(s) {}.".format(
            con.badge("OK", "READY"), res.get("seats")
        )
    )
    return EXIT_OK


def _cmd_host_options(args, con):
    # type: (argparse.Namespace, Console) -> int
    os_rel = parse_os_release(root_dir=args.root)
    info = describe_host_options(os_rel=os_rel)
    if getattr(args, "json", False):
        con.stdout.write(json.dumps(info, indent=2, sort_keys=True) + "\n")  # type: ignore
        return EXIT_OK

    con.banner(
        "Remote Browser v{} — Host Installation Options".format(__version__),
        "Declarative catalog (tiers: default | recommended | not_recommended)",
    )
    picker_note = (
        "visible ({} enabled options)".format(info["enabled_browser_count"])
        if info["show_browser_picker_in_gui"]
        else "hidden automatically (only 1 enabled option: {})".format(info["default_browser"])
    )
    con.write_out("  GUI browser picker: {}".format(picker_note))

    con.section("Browser Engine Strategies (--browser)")
    for opt in info["browser_options"]:  # type: ignore
        status = con.badge("OK", "ACTIVE") if opt["enabled"] else con.badge("SKIP", "PLANNED")
        tier = str(opt["tier_badge"])
        con.write_out("  {}  {}  [{}]".format(status, con.style(str(opt["id"]), con.ANSI_BOLD), tier))
        con.write_out("       {}".format(opt["description"]))
        if opt.get("warning") and opt.get("effective_tier") == "not_recommended":
            con.write_out("       Note: {}".format(opt["warning"]))

    con.section("Host Setup Checkboxes (CLI flags & Advanced Options)")
    for t in info["toggle_options"]:  # type: ignore
        mark = "[x]" if t["default"] else "[ ]"
        con.write_out(
            "  {}  {}  ({} / {})".format(
                con.style(mark, con.ANSI_CYAN, con.ANSI_BOLD),
                t["label"],
                t["flag_on"],
                t["flag_off"],
            )
        )
        con.write_out("       {}".format(t["description"]))
    return EXIT_OK


def _cmd_host_seat(args, con, input_fn=None):
    # type: (argparse.Namespace, Console, Optional[Callable[[str], str]]) -> int
    as_json = getattr(args, "json", False)

    if args.action in ("add", "remove", "restart", "reset-profile"):
        perm_rc = _enforce_root_or_elevate(
            args,
            con,
            cmd_hint="remote-browser host seat {} {}".format(args.action, args.seat_num or 1),
            why="Managing host seats starts/stops remote-browser@.service systemd units.",
            supports_dry_run=False,
            dry_run=False,
            input_fn=input_fn,
        )
        if perm_rc is not None:
            return perm_rc

    if args.action == "reset-profile" and args.seat_num is not None:
        if not con.confirm(
            "Reset browser profile for seat :{} (clears tabs, history & sign-ins for that seat)?".format(args.seat_num),
            default_yes=False,
            assume_yes=getattr(args, "yes", False),
            input_fn=input_fn,
        ):
            con.write_out("{} Cancelled — seat :{} profile was kept intact.".format(con.badge("SKIP", "CANCELLED"), args.seat_num))
            return EXIT_OK

    res = manage_host_seats(args.action, seat_num=args.seat_num, host_user=args.user, root_dir=args.root)
    if not res.get("ok"):
        con.error_box(
            str(res.get("error", "Seat action failed.")),
            fix="sudo remote-browser host seat list",
        )
        return EXIT_ERROR

    if as_json:
        con.stdout.write(json.dumps(res, indent=2, sort_keys=True) + "\n")  # type: ignore
        return EXIT_OK

    if args.action == "list":
        con.banner(
            "Remote Browser v{} — Virtual Seats".format(__version__),
            "Host user: {} | Browser: {} | Geometry: {}".format(
                res.get("host_user"), res.get("app_id"), res.get("geometry")
            ),
        )
        details = res.get("seat_details", [])
        if not details:
            con.write_out("  {} No seats configured yet.".format(con.badge("WARN", "EMPTY")))
        else:
            for item in details:
                prof_tag = con.badge("OK", "PROFILE") if item["profile_exists"] else con.badge("INFO", "FRESH")
                con.write_out(
                    "  Seat {:<2}  Display {:<4}  VNC 127.0.0.1:{:<5}  Sink {:<12}  {}".format(
                        item["seat"], item["display"], item["vnc_port"], item["audio_sink"], prof_tag
                    )
                )
        return EXIT_OK

    if args.action == "restart":
        con.write_out(
            "{} Restarted seat :{} ({}).".format(con.badge("OK", "RESTARTED"), res.get("seat"), res.get("unit"))
        )
        return EXIT_OK

    if args.action == "reset-profile":
        con.write_out(
            "{} Reset Chromium profile for seat :{} ({}).".format(
                con.badge("OK", "RESET"), res.get("seat"), res.get("profile_dir")
            )
        )
        return EXIT_OK

    con.write_out(
        "{} Seat {} complete. Active seats for {}: {}".format(
            con.badge("OK", args.action.upper()), args.seat_num, res.get("host_user", args.user), res.get("seats")
        )
    )
    return EXIT_OK


def _cmd_client_discover(args, con):
    # type: (argparse.Namespace, Console) -> int
    as_json = getattr(args, "json", False)
    res = discover_host_via_peergrid(default_host_user=args.host_user)
    if as_json:
        con.stdout.write(json.dumps(res, indent=2, sort_keys=True) + "\n")  # type: ignore
        return EXIT_OK if res.get("found") else EXIT_ERROR
    if not res.get("found"):
        con.error_box(
            "No PeerGrid remote-browser-host found.",
            why="Reason: {}.".format(res.get("reason", "unknown")),
            fix="Pass `--host user@browser-host.local` manually, or install & start PeerGrid on your Ubuntu Host PC.",
        )
        return EXIT_ERROR
    con.banner("Remote Browser v{} — PeerGrid Auto-Discovery".format(__version__), "Best idle Browser Host PC found")
    con.kv_table(
        [
            ("Host Spec", str(res["host_spec"])),
            ("Fallback IP", str(res["fallback_ip"] or "(none)")),
            ("Desk / Hardware", "{} ({})".format(res["desk_name"], res["hardware_id"])),
            ("Helper Load", "{} (idle_score={}/100)".format(res["helper_state"], res["idle_score"])),
        ]
    )
    con.write_out("\nQuick install: remote-browser client install --auto -y")
    return EXIT_OK


def _cmd_client_install(args, con, input_fn=None):
    # type: (argparse.Namespace, Console, Optional[Callable[[str], str]]) -> int
    if getattr(args, "auto", False):
        disc = discover_host_via_peergrid()
        if not disc.get("found"):
            con.error_box(
                "Could not auto-discover a Browser Host PC via PeerGrid.",
                why="Reason: {}.".format(disc.get("reason", "peergrid_not_installed")),
                fix="Run `remote-browser client install --host user@browser-host.local --fallback-ip 192.168.1.52` instead.",
            )
            return EXIT_ERROR
        args.host = str(disc["host_spec"])
        if not args.fallback_ip and disc.get("fallback_ip"):
            args.fallback_ip = str(disc["fallback_ip"])
        con.write_out(
            "{} Auto-discovered least-loaded Host via PeerGrid: {} (score {}/100)".format(
                con.badge("OK", "PEERGRID"), args.host, disc.get("idle_score", 0)
            )
        )

    if is_live_linux_root(args.root) and not args.dry_run and not shutil.which("xtigervncviewer"):
        perm_rc = _enforce_root_or_elevate(
            args,
            con,
            cmd_hint="remote-browser client install --host {}".format(args.host),
            why="tigervnc-viewer is not installed yet; installing it via apt-get requires administrator privileges.",
            dry_run=args.dry_run,
            input_fn=input_fn,
        )
        if perm_rc is not None:
            return perm_rc

    con.banner(
        "Remote Browser v{} — Raspberry Pi Client Setup".format(__version__),
        "~585 kB tigervnc-viewer + 1-click remote-chromium launcher + isolated audio",
    )
    con.kv_table(
        [
            ("Ubuntu Host", args.host),
            ("Fallback IP", args.fallback_ip or "(none)"),
            ("Seat", ":{}".format(args.seat)),
            ("Visual Profile", "{} (quality={}, compress={})".format(args.profile, args.quality, args.compress)),
            ("Audio Mode", args.audio),
            ("Window Mode", "windowed" if args.windowed else "fullscreen (F8 for VNC menu)"),
            ("Mode", "DRY-RUN (no files changed)" if args.dry_run else "APPLY"),
        ]
    )

    if not args.dry_run:
        if not con.confirm(
            "\nInstall Raspberry Pi thin client (native Chromium 78 will NOT be modified)?",
            default_yes=True,
            assume_yes=getattr(args, "yes", False),
            input_fn=input_fn,
        ):
            con.write_out("{} Cancelled — zero files were modified.".format(con.badge("SKIP", "CANCELLED")))
            return EXIT_OK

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
        non_interactive=bool(getattr(args, "yes", False) or (not con.interactive and input_fn is None)),
    )
    if not res.get("ok"):
        con.error_box(
            str(res.get("error", "Client setup failed.")),
            why="Ensure the Pi has network access or run `sudo apt-repo-guard apply` if APT returned 404.",
            fix="remote-browser doctor --mode client",
        )
        return EXIT_ERROR

    con.section("Summary")
    for note in res.get("notes", []):
        con.write_out("  {} {}".format(con.badge("OK" if not args.dry_run else "INFO", "STEP"), note))
    con.write_out("")
    con.write_out(
        "{} Raspberry Pi client ready! Click 'Modern Chromium (Remote)' or run: remote-chromium".format(
            con.badge("OK", "READY")
        )
    )
    return EXIT_OK


def _cmd_client_config(args, con, input_fn=None):
    # type: (argparse.Namespace, Console, Optional[Callable[[str], str]]) -> int
    as_json = getattr(args, "json", False)
    wants_edit = any(
        val is not None
        for val in (
            args.host,
            args.fallback_ip,
            args.seat,
            args.profile,
            args.audio,
            args.quality,
            args.compress,
            args.fullscreen,
        )
    )

    # First preview changes cleanly without writing yet
    preview = update_client_config(
        host_spec=args.host,
        fallback_ip=args.fallback_ip,
        seat=args.seat,
        profile=args.profile,
        audio_mode=args.audio,
        quality=args.quality,
        compress=args.compress,
        fullscreen=args.fullscreen,
        client_user=args.user,
        root_dir=args.root,
        dry_run=True,
    )
    if not preview.get("ok"):
        con.error_box(
            str(preview.get("error", "Cannot read client configuration.")),
            fix=str(preview.get("fix", "remote-browser client install --host user@browser-host.local")),
        )
        return EXIT_ERROR

    if not wants_edit:
        if as_json:
            payload = {
                "ok": True,
                "config_path": preview["config_path"],
                "config": preview["config"],
            }
            con.stdout.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")  # type: ignore
            return EXIT_OK
        cfg = preview["config"]
        con.banner("Remote Browser v{} — Pi Client Config".format(__version__), str(preview["config_path"]))
        con.kv_table(
            [
                ("Host", "{}@{}".format(cfg.get("HOST_USER", "user"), cfg.get("PRIMARY_HOST", "?"))),
                ("Fallback IP", cfg.get("FALLBACK_IP", "") or "(none)"),
                ("Seat", ":{}".format(cfg.get("SEAT", "1"))),
                ("Visual Profile", cfg.get("PROFILE", "fast")),
                ("Audio Mode", cfg.get("AUDIO_MODE", "pcm")),
                ("Tight Quality / Compress", "{} / {}".format(cfg.get("QUALITY_LEVEL", "7"), cfg.get("COMPRESS_LEVEL", "2"))),
                ("Fullscreen", "yes" if cfg.get("FULLSCREEN", "1") == "1" else "no (windowed)"),
            ]
        )
        return EXIT_OK

    changes = preview.get("changes", [])
    if not changes:
        if as_json:
            con.stdout.write(json.dumps(preview, indent=2, sort_keys=True) + "\n")  # type: ignore
        else:
            con.write_out("{} Client configuration already matches requested settings.".format(con.badge("OK", "UNCHANGED")))
        return EXIT_OK

    if not as_json:
        con.diff_box(
            "Client Config Changes ({})".format(preview["config_path"]),
            [(k, "{}={}".format(k, old_v), "{}={}".format(k, new_v)) for k, old_v, new_v in changes],
        )

    if args.dry_run:
        if as_json:
            con.stdout.write(json.dumps(preview, indent=2, sort_keys=True) + "\n")  # type: ignore
        else:
            con.write_out("\n{} Dry-run complete — zero files were modified.".format(con.badge("INFO", "DRY-RUN")))
        return EXIT_OK

    if not as_json and not con.confirm(
        "\nSave these client settings?",
        default_yes=True,
        assume_yes=getattr(args, "yes", False),
        input_fn=input_fn,
    ):
        con.write_out("{} Cancelled — client.conf was not modified.".format(con.badge("SKIP", "CANCELLED")))
        return EXIT_OK

    applied = update_client_config(
        host_spec=args.host,
        fallback_ip=args.fallback_ip,
        seat=args.seat,
        profile=args.profile,
        audio_mode=args.audio,
        quality=args.quality,
        compress=args.compress,
        fullscreen=args.fullscreen,
        client_user=args.user,
        root_dir=args.root,
        dry_run=False,
    )
    if as_json:
        con.stdout.write(json.dumps(applied, indent=2, sort_keys=True) + "\n")  # type: ignore
        return EXIT_OK

    con.write_out(
        "{} Updated {} ({} setting(s) changed).".format(
            con.badge("OK", "SAVED"), applied["config_path"], len(changes)
        )
    )
    return EXIT_OK


def _cmd_doctor(args, con):
    # type: (argparse.Namespace, Console) -> int
    res = run_doctor(mode=args.mode, user=args.user, root_dir=args.root)
    if getattr(args, "json", False):
        payload = {
            "version": __version__,
            "ok": res["ok"],
            "mode": res["mode"],
            "checks": [
                {"level": lvl, "name": name, "detail": detail}
                for lvl, name, detail in res["checks"]
            ],
        }
        con.stdout.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")  # type: ignore
        return EXIT_OK if res["ok"] else EXIT_ERROR

    con.banner(
        "Remote Browser v{} — Health Doctor".format(__version__),
        "Mode: {}".format(res["mode"]),
    )
    con.section("Checks")
    for lvl, name, detail in res["checks"]:
        con.write_out("  {} {:<20} {}".format(con.badge(lvl), name, detail))

    con.write_out("")
    if res["ok"]:
        con.write_out("{} All critical checks passed.".format(con.badge("OK", "HEALTHY")))
        return EXIT_OK
    con.error_box(
        "One or more critical checks failed.",
        why="Inspect the [FAIL] rows above (missing package, stopped host, or SSH key not copied).",
        fix=(
            "sudo remote-browser host install"
            if res["mode"] == "host"
            else "remote-browser client install --host user@browser-host.local"
        ),
    )
    return EXIT_ERROR


def _cmd_uninstall(args, con, input_fn=None):
    # type: (argparse.Namespace, Console, Optional[Callable[[str], str]]) -> int
    effective_mode = args.mode
    if effective_mode == "auto":
        uname = args.user or os.environ.get("SUDO_USER") or os.environ.get("USER") or "user"
        home = resolve_user_home(uname, root_dir=args.root)
        effective_mode = "host" if os.path.isfile(os.path.join(home, ".config", "remote-browser", "host.json")) else "client"
    needs_root = bool(effective_mode == "host" or args.remove_cli or args.purge_flatpak)
    if needs_root:
        perm_rc = _enforce_root_or_elevate(
            args,
            con,
            cmd_hint="remote-browser uninstall --mode {}".format(effective_mode),
            why="Uninstalling host services or removing /usr/local/bin/remote-browser requires administrator privileges.",
            dry_run=args.dry_run,
            input_fn=input_fn,
        )
        if perm_rc is not None:
            return perm_rc

    destructive = bool(args.purge_flatpak or args.purge_profiles or args.purge_backups or args.remove_cli)
    if not args.dry_run:
        prompt = (
            "Uninstall remote-browser AND purge requested data/CLI?"
            if destructive
            else "Uninstall remote-browser and restore original baseline (Chromium 78 / Chrome 77 stay untouched)?"
        )
        if not con.confirm(
            prompt,
            default_yes=not destructive,
            assume_yes=getattr(args, "yes", False),
            input_fn=input_fn,
        ):
            con.write_out("{} Cancelled — nothing was removed.".format(con.badge("SKIP", "CANCELLED")))
            return EXIT_OK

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
    con.banner(
        "Remote Browser v{} — Uninstall ({})".format(__version__, res["mode"]),
        "DRY-RUN preview" if args.dry_run else "Baseline restored & cleanup complete",
    )
    for p in res.get("restored", []):
        con.write_out("  {} restored: {}".format(con.badge("OK", "RESTORED"), p))
    for p in res.get("removed", []):
        con.write_out("  {} removed:  {}".format(con.badge("INFO", "REMOVED"), p))
    for n in res.get("notes", []):
        con.write_out("  {} {}".format(con.badge("INFO", "NOTE"), n))
    con.write_out("")
    con.write_out("{} Uninstall ({}) complete.".format(con.badge("OK", "DONE"), res["mode"]))
    return EXIT_OK


def _cmd_install_cli(args, con, input_fn=None, bundle_path=None):
    # type: (argparse.Namespace, Console, Optional[Callable[[str], str]], Optional[str]) -> int
    bundle = bundle_path or BUNDLE_PATH
    if not bundle:
        con.error_box(
            "`install-cli` works from the single-file release only.",
            "You are running from the source tree, so there is no single file to install yet.",
            "sudo ./install.sh   (builds the single file and installs it)",
        )
        return EXIT_USAGE

    perm_rc = _enforce_root_or_elevate(
        args,
        con,
        cmd_hint="bash {} install-cli".format(os.path.basename(str(bundle))),
        why="Installing writes /usr/local/bin/remote-browser, menu launcher, and /etc/bash_completion.d/.",
        dry_run=args.dry_run,
        input_fn=input_fn,
    )
    if perm_rc is not None:
        return perm_rc

    menu_desktop = render_menu_desktop_entry(__version__)
    preview = install_single_file(
        "remote-browser",
        "remote_browser",
        str(bundle),
        bash_completion_script(),
        root_dir=args.root,
        dry_run=True,
        desktop_entry_text=menu_desktop,
    )
    if not preview.get("ok"):
        con.error_box(str(preview.get("error")), fix="Copy the original remote-browser-v*.sh release file again.")
        return EXIT_ERROR

    con.banner(
        "Remote Browser v{} — Install System Command".format(__version__),
        "Copies this single file to /usr/local/bin so you can type `remote-browser` anywhere.",
    )
    current = "not installed"
    if preview["old_layout"] == "single-file":
        current = "v{} (single file)".format(preview["old_version"])
    elif preview["old_layout"] == "legacy":
        current = "v{} (old /opt layout — will be migrated)".format(preview["old_version"] or "?")
    elif preview["old_layout"] == "foreign":
        current = "unknown file (will be replaced)"
    con.kv_table(
        [
            ("Source file", str(bundle)),
            ("Target", str(preview["target"])),
            ("Currently installed", current),
            ("This release", "v{} (build {})".format(preview["new_version"], preview["build"])),
            ("Action", str(preview["action"])),
        ]
    )

    if preview["action"] == "downgraded" and not args.dry_run:
        if not getattr(args, "yes", False) and input_fn is None and not con.interactive:
            con.error_box(
                "Refusing to downgrade v{} -> v{} without confirmation.".format(preview["old_version"], preview["new_version"]),
                "The installed command is newer than this file and no terminal is available to ask.",
                "Re-run with --yes if you really want the older version.",
            )
            return EXIT_ERROR
        if not con.confirm(
            "\nThe installed v{} is NEWER than this v{}. Downgrade anyway?".format(preview["old_version"], preview["new_version"]),
            default_yes=False,
            assume_yes=getattr(args, "yes", False),
            input_fn=input_fn,
        ):
            con.write_out("{} Cancelled — kept the newer installed version.".format(con.badge("SKIP", "CANCELLED")))
            return EXIT_OK

    if args.dry_run:
        for note in preview.get("notes", []):
            con.write_out("  {} {}".format(con.badge("INFO", "PLAN"), note))
        con.write_out("\n{} Dry-run complete — zero files were modified.".format(con.badge("INFO", "DRY-RUN")))
        return EXIT_OK

    res = install_single_file(
        "remote-browser",
        "remote_browser",
        str(bundle),
        bash_completion_script(),
        root_dir=args.root,
        dry_run=False,
        desktop_entry_text=menu_desktop,
    )
    con.write_out("")
    if res["action"] == "unchanged":
        con.write_out("  {} {} is already this exact build.".format(con.badge("OK", "UP-TO-DATE"), res["target"]))
    else:
        con.write_out("  {} {} (0755)".format(con.badge("OK", str(res["action"]).upper()), res["target"]))
    for path in res.get("removed", []):
        con.write_out("  {} Removed legacy {}".format(con.badge("OK", "CLEANED"), path))
    for note in res.get("notes", []):
        con.write_out("  {} {}".format(con.badge("OK", "DONE"), note))
    con.write_out("\nNext: remote-browser                   (interactive menu)")
    con.write_out("      sudo remote-browser host install (on Ubuntu 64-bit PC)")
    con.write_out("      remote-browser client install    (on Raspberry Pi)")
    return EXIT_OK


def _installed_cli_status(root_dir):
    # type: (str) -> Tuple[str, str, bool]
    """Return (status_line, install_menu_label, recommend_install) based on /usr/local/bin state."""
    info = inspect_installed("remote-browser", "remote_browser", root_dir=root_dir)
    layout = str(info.get("layout", "none"))
    old_ver = str(info.get("version", ""))
    if layout == "deb":
        return (
            "Installed via .deb package (v{})".format(old_ver or __version__),
            "Install standalone copy to /usr/local/bin (optional)",
            False,
        )
    if layout == "none":
        return (
            "Not installed",
            "Install `remote-browser` v{} system command (recommended)".format(__version__),
            True,
        )
    if layout == "legacy":
        return (
            "Installed (legacy /opt -> v{} available)".format(__version__),
            "Migrate /opt -> single-file v{} (recommended)".format(__version__),
            True,
        )
    if layout == "single-file":
        cmp_old, cmp_new = version_tuple(old_ver), version_tuple(__version__)
        if cmp_new > cmp_old:
            return (
                "Installed v{} (v{} available)".format(old_ver, __version__),
                "Update v{} -> v{} (recommended)".format(old_ver, __version__),
                True,
            )
        if cmp_new == cmp_old:
            return (
                "Installed & up to date (v{})".format(__version__),
                "Reinstall / Repair system command (v{})".format(__version__),
                False,
            )
        return (
            "Installed v{} (newer than this v{})".format(old_ver, __version__),
            "Install this v{} (downgrade)".format(__version__),
            False,
        )
    return (
        "Other file at /usr/local/bin/remote-browser",
        "Replace with single-file v{}".format(__version__),
        False,
    )


def _needs_sudo_elevation(root_dir, needs_root, force_non_root=False):
    # type: (str, bool, bool) -> bool
    if not needs_root:
        return False
    if force_non_root:
        return True
    if not is_live_linux_root(root_dir):
        return False
    return hasattr(os, "geteuid") and os.geteuid() != 0


def _run_menu_subcommand(
    sub_argv,
    needs_root,
    root_dir,
    con,
    input_fn=None,
    sudo_runner=None,
    force_non_root=False,
    bundle_path=None,
):
    # type: (List[str], bool, str, Console, Optional[Callable[[str], str]], Optional[Callable[[List[str]], int]], bool, Optional[str]) -> int
    """Run a menu subcommand in-process, or auto-elevate via sudo only when root is needed."""
    if _needs_sudo_elevation(root_dir, needs_root, force_non_root=force_non_root):
        entry = str(bundle_path or BUNDLE_PATH or os.path.realpath(sys.argv[0]))
        sudo_bin = shutil.which("sudo") if sudo_runner is None else "sudo"
        if not sudo_bin:
            con.error_box(
                "Administrator privileges required (sudo not found).",
                "This action modifies files under /etc or /usr/local.",
                "Run as root: python3 -B {} {}".format(entry, " ".join(sub_argv)),
            )
            return EXIT_PERMISSION
        cmd = [sudo_bin, sys.executable, "-B", entry] + sub_argv
        if sudo_runner is not None:
            return int(sudo_runner(cmd))
        try:
            return int(subprocess.run(cmd).returncode)
        except OSError as exc:
            con.error_box("Failed to run sudo.", str(exc), "sudo " + " ".join(cmd[1:]))
            return EXIT_ERROR
    return main(sub_argv, stdout=con.stdout, stderr=con.stderr, stdin=con.stdin, input_fn=input_fn)


def _show_menu_help(choice, num_options, extra, con):
    # type: (str, int, List[str], Console) -> None
    topic = choice[2:].strip() if choice.startswith("h:") else ""
    if topic:
        main(["help", topic] + extra, stdout=con.stdout, stderr=con.stderr, stdin=con.stdin)
        return
    con.section("Help & Command Reference")
    build_parser().print_help(con.stdout)  # type: ignore
    con.write_out("\nMenu Keys:")
    con.write_out(
        "  Enter = default action   1-{} = run action   h / ? (or 'h <cmd>') = help   0 / q = exit   Ctrl+C = cancel".format(
            num_options
        )
    )


def _host_advanced_options_menu(host_opts, root_dir, con, input_fn=None):
    # type: (dict, str, Console, Optional[Callable[[str], str]]) -> None
    """Interactive checklist submenu for Host Advanced Options (keeps main 0-9 menu compact)."""
    os_rel = parse_os_release(root_dir=root_dir)
    ask = input_fn if input_fn is not None else input

    while True:
        con.banner(
            "Remote Browser v{} — Host Advanced Options".format(__version__),
            "Toggle checkboxes [1-5], adjust seats/resolution, or press [b] to return",
        )
        menu_items = []  # type: List[Tuple[str, str]]
        for idx, item in enumerate(HOST_TOGGLE_OPTIONS, 1):
            key = str(item["key"])
            on = bool(host_opts.get(key, item["default"]))
            mark = "[x]" if on else "[ ]"
            flag = str(item["flag_on"] if on else item["flag_off"])
            menu_items.append((str(idx), "{} {} ({})".format(mark, item["label"], flag)))

        menu_items.append(("6", "Virtual Pi seats: {} (1-8)".format(host_opts.get("seats", 1))))
        menu_items.append(("7", "Screen resolution: {}".format(host_opts.get("geometry", "1280x720"))))

        if should_show_browser_picker(os_rel=os_rel):
            menu_items.append(("8", "Browser engine: {} (choose default/recommended)".format(host_opts.get("browser", default_browser_id()))))
        else:
            menu_items.append(("8", "View browser engine catalog & tiers (active: {} [Default])".format(host_opts.get("browser", default_browser_id()))))

        menu_items.append(("r", "Reset all options to defaults"))
        menu_items.append(("b", "Back to Host menu"))

        choice = con.menu_prompt("Toggle or Edit Option", menu_items, default_choice="b", input_fn=input_fn, show_help=False)
        if choice in ("q", "b"):
            return
        if choice == "r":
            host_opts.clear()
            host_opts.update(default_host_options())
            con.write_out("  {} Reset all Host options to defaults.".format(con.badge("OK", "RESET")))
            continue
        if choice in ("1", "2", "3", "4", "5"):
            item = HOST_TOGGLE_OPTIONS[int(choice) - 1]
            key = str(item["key"])
            host_opts[key] = not bool(host_opts.get(key, item["default"]))
            continue
        if choice == "6":
            try:
                raw_s = ask("  Virtual Pi seats (1-8) [{}]: ".format(host_opts.get("seats", 1))).strip()
            except (EOFError, StopIteration):
                return
            if raw_s:
                try:
                    n = int(raw_s)
                    if 1 <= n <= 8:
                        host_opts["seats"] = n
                    else:
                        con.write_err("  Seats must be between 1 and 8.")
                except ValueError:
                    con.write_err("  Please enter a number from 1 to 8.")
            continue
        if choice == "7":
            cur_g = str(host_opts.get("geometry", "1280x720"))
            presets_str = ", ".join(GEOMETRY_PRESETS)
            try:
                raw_g = ask("  Resolution ({}) [{}]: ".format(presets_str, cur_g)).strip()
            except (EOFError, StopIteration):
                return
            if raw_g:
                host_opts["geometry"] = raw_g
            continue
        if choice == "8":
            enabled_b = enabled_browser_options(os_rel=os_rel)
            if len(enabled_b) >= 2:
                b_items = [
                    (str(i), "{} [{}] — {}".format(b["label"], b["tier_badge"], b["description"]))
                    for i, b in enumerate(enabled_b, 1)
                ]
                b_pick = con.menu_prompt("Browser Engine", b_items, default_choice="1", input_fn=input_fn, show_help=False)
                if b_pick.isdigit() and 1 <= int(b_pick) <= len(enabled_b):
                    host_opts["browser"] = str(enabled_b[int(b_pick) - 1]["id"])
            else:
                _cmd_host_options(argparse.Namespace(root=root_dir, json=False), con)
                if not con.pause(input_fn=input_fn):
                    return


def _summarize_custom_host_options(host_opts):
    # type: (dict) -> str
    defaults = default_host_options()
    diffs = []  # type: List[str]
    if host_opts.get("seats", 1) != defaults["seats"]:
        diffs.append("seats={}".format(host_opts["seats"]))
    if host_opts.get("geometry", "1280x720") != defaults["geometry"]:
        diffs.append("geometry={}".format(host_opts["geometry"]))
    if host_opts.get("browser", defaults["browser"]) != defaults["browser"]:
        diffs.append("browser={}".format(host_opts["browser"]))
    for item in HOST_TOGGLE_OPTIONS:
        key = str(item["key"])
        val = bool(host_opts.get(key, item["default"]))
        if val != bool(item["default"]):
            diffs.append(str(item["flag_on"] if val else item["flag_off"]))
    return ", ".join(diffs)


def _interactive_menu(args, con, input_fn=None, sudo_runner=None, bundle_path=None):
    # type: (argparse.Namespace, Console, Optional[Callable[[str], str]], Optional[Callable[[List[str]], int]], Optional[str]) -> int
    extra = []  # type: List[str]
    if getattr(args, "no_color", False):
        extra.append("--no-color")
    elif getattr(args, "color", "auto") != "auto":
        extra.extend(["--color", args.color])
    if getattr(args, "quiet", False):
        extra.append("--quiet")
    if getattr(args, "verbose", False):
        extra.append("--verbose")

    active_bundle = bundle_path if bundle_path is not None else BUNDLE_PATH
    host_opts = None  # type: Optional[dict]

    while True:
        uname = os.environ.get("SUDO_USER") or os.environ.get("USER") or "pi"
        home = resolve_user_home(uname, root_dir=args.root)
        cfg_dir = os.path.join(home, ".config", "remote-browser")
        host_json = os.path.join(cfg_dir, "host.json")
        is_host = os.path.isfile(host_json) or (
            not os.path.isfile(os.path.join(cfg_dir, "client.conf")) and detect_arch() in ("x86_64", "amd64")
        )
        role_label = "Ubuntu 64-bit Host" if is_host else "Raspberry Pi Thin Client"
        cli_status, install_label, recommend_install = _installed_cli_status(args.root)

        if host_opts is None:
            saved_meta = None
            if os.path.isfile(host_json):
                try:
                    with open(host_json, "r", encoding="utf-8") as fh:
                        saved_meta = json.load(fh)
                except (OSError, ValueError):
                    saved_meta = None
            host_opts = host_options_from_meta(saved_meta)

        con.banner(
            "Remote Browser v{} — Terminal Control Panel".format(__version__),
            "Role: {} | CLI: {}".format(role_label, cli_status),
        )

        if is_host:
            if os.path.isfile(host_json):
                from .gui import detect_host_address

                h_addr, h_ip = detect_host_address(uname)
                con.write_out("  Host Ready! On each Raspberry Pi, connect to: {}  (Backup IP: {})".format(h_addr, h_ip))
            else:
                con.write_out("  Step 1 of 2: Pick [3] to set up this PC as the Browser Host (or [a] for advanced options).")
            custom_summary = _summarize_custom_host_options(host_opts)
            if custom_summary:
                con.write_out("  Active custom options: {}".format(custom_summary))
            options = [
                ("1", "Run Health Doctor (read-only: systemd, VNC, audio, existing browsers)"),
                ("2", "List virtual Pi seats (:1..:8)"),
                ("3", "Step 1: Install / Repair Ubuntu Host (Flatpak Chromium + TigerVNC)"),
                ("4", "Uninstall cleanly (restores original baseline)"),
            ]
            if active_bundle:
                options.append(("5", install_label))
                options.append(("6", "Print Bash tab-completion script"))
                default_choice = "5" if recommend_install else "1"
            else:
                options.append(("5", "Print Bash tab-completion script"))
                default_choice = "1"
            options.append(("a", "Advanced install options (seats, resolution, checkboxes)"))

            choice = con.menu_prompt("Host Actions", options, default_choice=default_choice, input_fn=input_fn)
            if choice == "q":
                return EXIT_OK
            if choice == "a":
                _host_advanced_options_menu(host_opts, args.root, con, input_fn=input_fn)
                continue
            if choice == "h" or choice.startswith("h:"):
                _show_menu_help(choice, len(options), extra, con)
            elif choice == "1":
                _run_menu_subcommand(
                    ["doctor", "--mode", "host", "--root", args.root] + extra,
                    needs_root=False,
                    root_dir=args.root,
                    con=con,
                    input_fn=input_fn,
                    sudo_runner=sudo_runner,
                    bundle_path=active_bundle,
                )
            elif choice == "2":
                _run_menu_subcommand(
                    ["host", "seat", "list", "--root", args.root] + extra,
                    needs_root=False,
                    root_dir=args.root,
                    con=con,
                    input_fn=input_fn,
                    sudo_runner=sudo_runner,
                    bundle_path=active_bundle,
                )
            elif choice == "3":
                _run_menu_subcommand(
                    ["host", "install"] + host_options_to_cli_flags(host_opts) + ["--root", args.root] + extra,
                    needs_root=True,
                    root_dir=args.root,
                    con=con,
                    input_fn=input_fn,
                    sudo_runner=sudo_runner,
                    bundle_path=active_bundle,
                )
            elif choice == "4":
                _run_menu_subcommand(
                    ["uninstall", "--mode", "host", "--root", args.root] + extra,
                    needs_root=True,
                    root_dir=args.root,
                    con=con,
                    input_fn=input_fn,
                    sudo_runner=sudo_runner,
                    bundle_path=active_bundle,
                )
            elif active_bundle and choice == "5":
                _run_menu_subcommand(
                    ["install-cli", "--root", args.root] + extra,
                    needs_root=True,
                    root_dir=args.root,
                    con=con,
                    input_fn=input_fn,
                    sudo_runner=sudo_runner,
                    bundle_path=active_bundle,
                )
            elif (active_bundle and choice == "6") or (not active_bundle and choice == "5"):
                con.stdout.write(bash_completion_script())  # type: ignore
        else:
            client_conf = os.path.join(cfg_dir, "client.conf")
            if os.path.isfile(client_conf):
                con.write_out("  Ready! Run `remote-chromium` or click 'Modern Chromium (Remote)' on your Desktop.")
            else:
                con.write_out("  Step 2 of 2: First run Step 1 on your Ubuntu PC, then pick [1] below to connect this Pi.")
            options = [
                ("1", "Step 2: Connect & Set Up This Raspberry Pi (guided prompts)"),
                ("2", "Run Health Doctor (read-only: host reachability, SSH, VNC, audio, Chromium 78)"),
                ("3", "View current Raspberry Pi client settings (profile, audio, seat)"),
                ("4", "Switch visual profile to crisp (1080p) or fast (720p)"),
                ("5", "Uninstall cleanly (restores original baseline)"),
            ]
            if active_bundle:
                options.append(("6", install_label))
                options.append(("7", "Print Bash tab-completion script"))
                default_choice = "6" if recommend_install else ("2" if os.path.isfile(client_conf) else "1")
            else:
                options.append(("6", "Print Bash tab-completion script"))
                default_choice = "2" if os.path.isfile(client_conf) else "1"

            choice = con.menu_prompt("Client Actions", options, default_choice=default_choice, input_fn=input_fn)
            if choice == "q":
                return EXIT_OK
            if choice == "h" or choice.startswith("h:"):
                _show_menu_help(choice, len(options), extra, con)
            elif choice == "1":
                ask = input_fn if input_fn is not None else input
                _, cur = read_client_config(root_dir=args.root)
                def_host = "{}@{}".format(cur.get("HOST_USER", "user"), cur.get("PRIMARY_HOST", "browser-host.local"))
                def_fb = cur.get("FALLBACK_IP", "")
                def_seat = str(cur.get("SEAT", "1") or "1")
                def_prof = cur.get("PROFILE", "fast")
                def_aud = cur.get("AUDIO_MODE", "pcm")
                con.write_out("\n  Enter the Host PC details shown after Step 1 on Ubuntu (press Enter to keep default):")
                try:
                    h_in = ask("  Host Address [{}]: ".format(def_host)).strip() or def_host
                    fb_in = ask("  Backup LAN IP (optional) [{}]: ".format(def_fb or "none")).strip()
                    if fb_in.lower() == "none":
                        fb_in = ""
                    elif not fb_in:
                        fb_in = def_fb
                    s_in = ask("  Seat number 1-8 [{}]: ".format(def_seat)).strip() or def_seat
                    p_in = ask("  Picture quality fast|crisp [{}]: ".format(def_prof)).strip() or def_prof
                    a_in = ask("  Audio pcm|opus|off [{}]: ".format(def_aud)).strip() or def_aud
                except EOFError:
                    return EXIT_OK
                sub_c = ["client", "install", "--host", h_in, "--seat", s_in, "--profile", p_in, "--audio", a_in, "--root", args.root]
                if fb_in:
                    sub_c.extend(["--fallback-ip", fb_in])
                _run_menu_subcommand(
                    sub_c + extra,
                    needs_root=False,
                    root_dir=args.root,
                    con=con,
                    input_fn=input_fn,
                    sudo_runner=sudo_runner,
                    bundle_path=active_bundle,
                )
            elif choice == "2":
                _run_menu_subcommand(
                    ["doctor", "--mode", "client", "--root", args.root] + extra,
                    needs_root=False,
                    root_dir=args.root,
                    con=con,
                    input_fn=input_fn,
                    sudo_runner=sudo_runner,
                    bundle_path=active_bundle,
                )
            elif choice == "3":
                _run_menu_subcommand(
                    ["client", "config", "--root", args.root] + extra,
                    needs_root=False,
                    root_dir=args.root,
                    con=con,
                    input_fn=input_fn,
                    sudo_runner=sudo_runner,
                    bundle_path=active_bundle,
                )
            elif choice == "4":
                _, cur = read_client_config(root_dir=args.root)
                next_prof = "crisp" if cur.get("PROFILE", "fast") == "fast" else "fast"
                _run_menu_subcommand(
                    ["client", "config", "--profile", next_prof, "--root", args.root] + extra,
                    needs_root=False,
                    root_dir=args.root,
                    con=con,
                    input_fn=input_fn,
                    sudo_runner=sudo_runner,
                    bundle_path=active_bundle,
                )
            elif choice == "5":
                _run_menu_subcommand(
                    ["uninstall", "--mode", "client", "--root", args.root] + extra,
                    needs_root=False,
                    root_dir=args.root,
                    con=con,
                    input_fn=input_fn,
                    sudo_runner=sudo_runner,
                    bundle_path=active_bundle,
                )
            elif active_bundle and choice == "6":
                _run_menu_subcommand(
                    ["install-cli", "--root", args.root] + extra,
                    needs_root=True,
                    root_dir=args.root,
                    con=con,
                    input_fn=input_fn,
                    sudo_runner=sudo_runner,
                    bundle_path=active_bundle,
                )
            elif (active_bundle and choice == "7") or (not active_bundle and choice == "6"):
                con.stdout.write(bash_completion_script())  # type: ignore

        if not con.pause(input_fn=input_fn):
            return EXIT_OK


KNOWN_COMMANDS = (
    "host",
    "client",
    "doctor",
    "status",
    "install-cli",
    "uninstall",
    "gui",
    "help",
    "completion",
)


def _check_unknown_command(argv, stderr_stream):
    # type: (List[str], object) -> Optional[int]
    """Git-style concise typo suggestion when the first positional command is unrecognized."""
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok in ("--color", "--root"):
            i += 2
            continue
        if tok.startswith("-"):
            if tok in ("-h", "--help", "-V", "--version"):
                return None
            i += 1
            continue
        if tok in KNOWN_COMMANDS:
            return None
        matches = difflib.get_close_matches(tok, KNOWN_COMMANDS, n=3, cutoff=0.5)
        stderr_stream.write(  # type: ignore
            "remote-browser: '{}' is not a command. See 'remote-browser --help'.\n".format(tok)
        )
        if matches:
            stderr_stream.write("\nDid you mean:\n")  # type: ignore
            for m in matches:
                stderr_stream.write("  {}\n".format(m))  # type: ignore
        return EXIT_USAGE
    return None


def build_parser():
    # type: () -> argparse.ArgumentParser
    def _make_shared(suppress_defaults):
        # type: (bool) -> argparse.ArgumentParser
        p = argparse.ArgumentParser(add_help=False)
        d_col = argparse.SUPPRESS if suppress_defaults else "auto"
        d_bool = argparse.SUPPRESS if suppress_defaults else False
        p.add_argument("--color", choices=["auto", "always", "never"], default=d_col, help="ANSI color output (respects NO_COLOR).")
        p.add_argument("--no-color", action="store_true", default=d_bool, help="Disable ANSI colors (same as --color never / NO_COLOR=1).")
        p.add_argument("-q", "--quiet", action="store_true", default=d_bool, help="Suppress non-essential output.")
        p.add_argument("-v", "--verbose", action="store_true", default=d_bool, help="Show detailed logs.")
        p.add_argument("-y", "--yes", action="store_true", default=d_bool, help="Skip interactive confirmation prompts (for scripts/automation).")
        return p

    shared_root = _make_shared(suppress_defaults=False)
    shared_sub = _make_shared(suppress_defaults=True)

    epilog = (
        "Examples:\n"
        "  remote-browser                                     Interactive control panel (auto-sudo)\n"
        "  sudo remote-browser host install --seats 2 -y      Set up Ubuntu Host non-interactively\n"
        "  sudo remote-browser host seat list --json          List seats & audio sinks as JSON\n"
        "  remote-browser client install --host user@browser-host.local --fallback-ip 192.168.1.52 -y\n"
        "  remote-browser client config --profile crisp -n    Preview profile switch (dry-run)\n"
        "  remote-browser doctor --json                       Machine-readable JSON health report\n"
        "  remote-browser help host                           Show help for a specific command\n"
        "  remote-browser gui [--lang en|ru|hy]               Open trilingual desktop GUI (default: en)\n\n"
        "Exit Codes:\n"
        "  0 = OK   1 = Error   2 = Usage   3 = Needs sudo   130 = Ctrl+C\n"
    )
    parser = argparse.ArgumentParser(
        prog="remote-browser",
        parents=[shared_root],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Remote Modern Browser for Raspberry Pi (Ubuntu 64-bit Host + 32-bit Pi Client, smooth WebGL visuals + isolated audio).",
        epilog=epilog,
    )
    parser.add_argument("-V", "--version", action="version", version="remote-browser {}".format(__version__))
    parser.add_argument("--root", default="/", help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command")

    # HOST subcommands
    p_host = sub.add_parser("host", parents=[shared_sub], help="Configure and manage the 64-bit Ubuntu Browser Host PC.")
    host_sub = p_host.add_subparsers(dest="host_action")

    p_h_inst = host_sub.add_parser("install", parents=[shared_sub], help="Install Flatpak Chromium, TigerVNC, Openbox, optional isolated audio & systemd seats.")
    p_h_inst.add_argument("--user", default=os.environ.get("SUDO_USER") or os.environ.get("USER") or "user", help="Desktop username owning VNC seats (default: current user).")
    p_h_inst.add_argument("--seats", type=int, default=1, help="Number of isolated Pi seats :1..:N to enable (default: 1).")
    p_h_inst.add_argument("--browser", default=default_browser_id(), help="Browser strategy ID (run `remote-browser host options` to see active & planned tiers; default: flatpak-chromium).")
    p_h_inst.add_argument("--geometry", default="1280x720", help="Default seat geometry (default: 1280x720).")
    p_h_inst.add_argument("--vnc-password-file", default=None, help="Optional plaintext password file for non-interactive setup.")
    for t_opt in HOST_TOGGLE_OPTIONS:
        t_grp = p_h_inst.add_mutually_exclusive_group()
        t_key = str(t_opt["key"])
        t_def = bool(t_opt["default"])
        t_grp.add_argument(
            str(t_opt["flag_on"]),
            dest=t_key,
            action="store_true",
            default=t_def,
            help="{} (default: {}).".format(t_opt["label"], "ON" if t_def else "OFF"),
        )
        t_grp.add_argument(
            str(t_opt["flag_off"]),
            dest=t_key,
            action="store_false",
            default=t_def,
            help="Disable: {}.".format(t_opt["label"]),
        )
    p_h_inst.add_argument("--root", default=argparse.SUPPRESS, help="System root directory (for testing).")
    p_h_inst.add_argument("-n", "--dry-run", action="store_true", help="Preview changes without modifying the machine.")

    p_h_opt = host_sub.add_parser("options", parents=[shared_sub], help="List Host browser engine tiers (default/recommended/not_recommended) and setup checkboxes.")
    p_h_opt.add_argument("--json", action="store_true", help="Emit machine-readable JSON on stdout.")
    p_h_opt.add_argument("--root", default=argparse.SUPPRESS)

    p_h_seat = host_sub.add_parser("seat", parents=[shared_sub], help="List, add, remove, restart, or reset-profile on virtual Pi seats (:1..:8).")
    p_h_seat.add_argument("action", choices=["list", "add", "remove", "restart", "reset-profile"])
    p_h_seat.add_argument("seat_num", nargs="?", type=int, default=None, help="Seat number (1..8).")
    p_h_seat.add_argument("--user", default=os.environ.get("SUDO_USER") or os.environ.get("USER") or "user")
    p_h_seat.add_argument("--json", action="store_true", help="Emit machine-readable JSON on stdout.")
    p_h_seat.add_argument("--root", default=argparse.SUPPRESS)

    # CLIENT subcommands
    p_client = sub.add_parser("client", parents=[shared_sub], help="Configure and tune a 32-bit Raspberry Pi thin client (~585 kB).")
    client_sub = p_client.add_subparsers(dest="client_action")

    p_c_inst = client_sub.add_parser("install", parents=[shared_sub], help="Install tigervnc-viewer, SSH keys, and 1-click remote-chromium launcher.")
    p_c_inst.add_argument("--auto", action="store_true", help="Auto-discover the best idle Browser Host PC via PeerGrid (optional; falls back cleanly if unused).")
    p_c_inst.add_argument("--host", default="user@browser-host.local", help="Host spec user@hostname (default: user@browser-host.local).")
    p_c_inst.add_argument("--fallback-ip", default="", help="Optional fallback LAN IP if mDNS (.local) is blocked (e.g. 192.168.1.52).")
    p_c_inst.add_argument("--seat", type=int, default=1, help="Seat number on Ubuntu Host (:1, :2, ... default: 1).")
    p_c_inst.add_argument("--profile", choices=["fast", "crisp"], default="fast", help="fast=720p smooth video (default), crisp=native 1080p.")
    p_c_inst.add_argument("--audio", choices=["pcm", "opus", "off"], default="pcm", help="Isolated audio stream mode (default: pcm via pre-installed ALSA aplay).")
    p_c_inst.add_argument("--quality", type=int, default=7, help="Tight JPEG quality 1..9 (default: 7).")
    p_c_inst.add_argument("--compress", type=int, default=2, help="Tight zlib compression 0..9 (default: 2).")
    p_c_inst.add_argument("--windowed", action="store_true", help="Start windowed instead of fullscreen.")
    p_c_inst.add_argument("--no-passwd-sync", action="store_true", help="Do not copy ~/.vnc/passwd from host.")
    p_c_inst.add_argument("--user", default=None, help="Local Pi username (default: current user).")
    p_c_inst.add_argument("--root", default=argparse.SUPPRESS)
    p_c_inst.add_argument("-n", "--dry-run", action="store_true", help="Preview changes without modifying the Pi.")

    p_c_cfg = client_sub.add_parser("config", parents=[shared_sub], help="Inspect or update Pi client settings (profile, audio, seat, host) with live diff.")
    p_c_cfg.add_argument("--host", default=None, help="Update host spec user@hostname.")
    p_c_cfg.add_argument("--fallback-ip", default=None, help="Update fallback LAN IP.")
    p_c_cfg.add_argument("--seat", type=int, default=None, help="Update seat number (1..8).")
    p_c_cfg.add_argument("--profile", choices=["fast", "crisp"], default=None, help="Switch visual profile (fast=720p, crisp=native).")
    p_c_cfg.add_argument("--audio", choices=["pcm", "opus", "off"], default=None, help="Switch isolated audio mode.")
    p_c_cfg.add_argument("--quality", type=int, default=None, help="Update Tight JPEG quality 1..9.")
    p_c_cfg.add_argument("--compress", type=int, default=None, help="Update Tight zlib compression 0..9.")
    win_grp = p_c_cfg.add_mutually_exclusive_group()
    win_grp.add_argument("--fullscreen", dest="fullscreen", action="store_true", default=None, help="Launch fullscreen.")
    win_grp.add_argument("--windowed", dest="fullscreen", action="store_false", default=None, help="Launch windowed.")
    p_c_cfg.add_argument("--json", action="store_true", help="Emit machine-readable JSON on stdout.")
    p_c_cfg.add_argument("-n", "--dry-run", action="store_true", help="Preview diff without saving.")
    p_c_cfg.add_argument("--user", default=None)
    p_c_cfg.add_argument("--root", default=argparse.SUPPRESS)

    p_c_disc = client_sub.add_parser("discover", parents=[shared_sub], help="Query optional PeerGrid for the least-loaded Browser Host PC on the LAN.")
    p_c_disc.add_argument("--host-user", default="user", help="Default SSH username on the Host PC if not advertised (default: user).")
    p_c_disc.add_argument("--json", action="store_true", help="Emit machine-readable JSON on stdout.")
    p_c_disc.add_argument("--root", default=argparse.SUPPRESS)

    # DOCTOR / STATUS
    for cmd_name in ("doctor", "status"):
        p_doc = sub.add_parser(cmd_name, parents=[shared_sub], help="Run end-to-end health checks for network, SSH, VNC, audio sink, and legacy browsers.")
        p_doc.add_argument("--mode", choices=["auto", "host", "client"], default="auto")
        p_doc.add_argument("--user", default=None)
        p_doc.add_argument("--json", action="store_true", help="Emit machine-readable JSON on stdout.")
        p_doc.add_argument("--root", default=argparse.SUPPRESS)

    # INSTALL-CLI
    p_ic = sub.add_parser("install-cli", parents=[shared_sub], help="Install this single-file release as the `remote-browser` system command.")
    p_ic.add_argument("-n", "--dry-run", action="store_true", help="Show what would be installed without writing anything.")
    p_ic.add_argument("--root", default=argparse.SUPPRESS, help=argparse.SUPPRESS)

    # UNINSTALL
    p_un = sub.add_parser("uninstall", parents=[shared_sub], help="Cleanly remove remote-browser without touching Chromium 78 or Chrome 77.")
    p_un.add_argument("--mode", choices=["auto", "host", "client"], default="auto")
    p_un.add_argument("--user", default=None)
    p_un.add_argument("--purge-flatpak", action="store_true", help="(Host only) Also uninstall Flatpak Chromium.")
    p_un.add_argument("--purge-profiles", action="store_true", help="(Host only) Also delete isolated chromium-pi-* browser profiles.")
    p_un.add_argument("--purge-backups", action="store_true", help="Also delete archived baseline backup folders.")
    p_un.add_argument("--remove-cli", action="store_true", help="Also remove CLI, menu icon, /opt & bash completion.")
    p_un.add_argument("--root", default=argparse.SUPPRESS)
    p_un.add_argument("-n", "--dry-run", action="store_true")

    # GUI
    p_gui = sub.add_parser("gui", parents=[shared_sub], help="Open the trilingual desktop GUI (default: English; switchable to RU / HY).")
    p_gui.add_argument("--lang", choices=["en", "ru", "hy"], default=None, help="Initial UI language (default: en).")
    p_gui.add_argument("--root", default=argparse.SUPPRESS)

    # HELP
    p_help = sub.add_parser("help", parents=[shared_sub], help="Show help for remote-browser or a specific command.")
    p_help.add_argument("topic", nargs="?", default=None, help="Command name (e.g. host, client, doctor, uninstall).")

    # COMPLETION
    p_comp = sub.add_parser("completion", parents=[shared_sub], help="Print shell tab-completion script (e.g. `completion bash`).")
    p_comp.add_argument("shell", choices=["bash"], help="Target shell (bash).")

    return parser


def main(argv=None, stdout=None, stderr=None, stdin=None, input_fn=None):
    # type: (Optional[List[str]], Optional[object], Optional[object], Optional[object], Optional[Callable[[str], str]]) -> int
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    err_stream = stderr if stderr is not None else sys.stderr
    out_stream = stdout if stdout is not None else sys.stdout

    typo_rc = _check_unknown_command(raw_argv, err_stream)
    if typo_rc is not None:
        return typo_rc

    parser = build_parser()
    args = parser.parse_args(raw_argv)
    args._raw_argv = list(raw_argv)
    con = _make_console(args, stdout=out_stream, stderr=err_stream, stdin=stdin)

    try:
        if args.command == "help":
            if args.topic:
                if args.topic not in KNOWN_COMMANDS:
                    return _check_unknown_command([args.topic], err_stream) or EXIT_USAGE
                sub_actions = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
                if sub_actions and args.topic in sub_actions[0].choices:
                    sub_actions[0].choices[args.topic].print_help(con.stdout)  # type: ignore
                    return EXIT_OK
            parser.print_help(con.stdout)  # type: ignore
            return EXIT_OK

        if args.command == "gui":
            from .gui import launch_gui

            return launch_gui(lang=args.lang, root_dir=args.root)

        if args.command is None:
            if con.interactive or input_fn is not None:
                return _interactive_menu(args, con, input_fn=input_fn)
            parser.print_help(con.stdout)  # type: ignore
            return EXIT_OK

        if args.command == "completion":
            con.stdout.write(bash_completion_script())  # type: ignore
            return EXIT_OK

        if args.command == "install-cli":
            return _cmd_install_cli(args, con, input_fn=input_fn)

        if args.command == "host":
            if args.host_action == "install":
                return _cmd_host_install(args, con, input_fn=input_fn)
            if args.host_action == "options":
                return _cmd_host_options(args, con)
            if args.host_action == "seat":
                return _cmd_host_seat(args, con, input_fn=input_fn)
            parser.parse_args(["host", "--help"])
            return EXIT_OK

        if args.command == "client":
            if args.client_action == "install":
                return _cmd_client_install(args, con, input_fn=input_fn)
            if args.client_action == "config":
                return _cmd_client_config(args, con, input_fn=input_fn)
            if args.client_action == "discover":
                return _cmd_client_discover(args, con)
            parser.parse_args(["client", "--help"])
            return EXIT_OK

        if args.command in ("doctor", "status"):
            return _cmd_doctor(args, con)

        if args.command == "uninstall":
            return _cmd_uninstall(args, con, input_fn=input_fn)

        parser.print_help(con.stdout)  # type: ignore
        return EXIT_OK
    except KeyboardInterrupt:
        con.clear_progress()
        con.write_err("\nCancelled by user (Ctrl+C).")
        return EXIT_INTERRUPTED
    except BrokenPipeError:
        return EXIT_OK
