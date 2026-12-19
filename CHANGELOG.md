# Changelog

All notable changes to **Remote Browser (`remote-browser`)** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [0.7.1] - 2026-12-20

### Added
- **Optional Zero-Typing PeerGrid Integration (`peergrid_bridge.py`, `host_setup.py`, `cli.py`):**
  - Ubuntu Host (`host install`) automatically registers `remote-browser-host` (with seat count) into `peergrid` if `peergrid` is installed — completely skipped with zero error if `peergrid` is absent.
  - Added `remote-browser client discover [--json]` and `remote-browser client install --auto` to auto-select the healthiest, least-loaded Ubuntu Browser Host PC via `peergrid find --service remote-browser-host --best-idle --json`.

## [0.7.0] - 2026-12-19

### Added
- **Declarative Host Option Registry & OS-Aware Tiers (`options.py`, `host_setup.py`, `templates.py`, `cli.py`, `gui.py`, `i18n.py`):**
  - Added single-source-of-truth `options.py` cataloging Host browser strategies with `default`, `recommended`, and `not_recommended` tiers (evaluated OS-aware across EOL Ubuntu 18.04 vs. newer distros). Only `flatpak-chromium` (`default`) is enabled right now, so the GUI **automatically hides** the browser picker until 2+ choices are enabled, while CLI & architecture remain resilient for future browser strategies.
  - Added `remote-browser host options [--json]` to inspect active & planned browser strategies and all Host setup checkboxes.
  - Added 5 paired Host setup flags (`--autostart/--no-autostart`, `--host-audio/--no-host-audio`, `--menu-shortcut/--no-menu-shortcut`, `--desktop-shortcut/--no-desktop-shortcut`, `--update-browser/--no-update-browser`), wired into `host_setup.py`, `templates.py`, `uninstall.py`, Bash completion, collapsible trilingual (`EN`/`RU`/`HY`) GUI **Advanced Host Options**, and a dedicated **`[a] Advanced install options`** submenu in the interactive terminal menu (with `[x]`/`[ ]` toggles and `[r]` Reset to defaults).

## [0.6.2] - 2026-12-19

### Improved
- **Interactive Menu Help & Exit Ergonomics (`tui.py`, `cli.py`):**
  - Added `[h/?]  Help (CLI commands, flags & examples)` directly to both Host and Client interactive menus (supports `h`, `?`, `help`, plus focused `h <command>` topic lookup and a Menu Keys legend).
  - Updated the exit row to `[0/q]  Exit` so both numbered-menu (`0`) and Unix-terminal (`q`) users see their preferred exit key upfront.

## [0.6.1] - 2026-12-19

### Improved
- **Best-Practice `sudo` Permission UX (`cli.py`):**
  - Added upfront permission guards to `uninstall` (host mode / `--remove-cli` / `--purge-flatpak`) and `client install` (when `tigervnc-viewer` needs APT install) in addition to `host install`, `host seat`, and `install-cli`.
  - Prints exact flag-preserving `sudo ...` copy-paste fix commands + `-n` (`--dry-run`) preview tip on `stderr` with semantic exit code `3`.
  - Offers a 1-keystroke `Re-run this command with sudo now? [Y/n]` prompt when run interactively on a TTY; stays 100% non-blocking when invoked by scripts (`-y`, `--json`, or non-TTY).

## [0.6.0] - 2026-12-19

### Added
- **Native `.deb` Installer Package (`scripts/build.py`, `selfinstall.py`, `client_setup.py`):**
  - `python3 scripts/build.py` now also builds a deterministic, `Architecture: all` Debian/Ubuntu/Raspberry Pi OS package (`dist/v0.6.0/remote-browser_0.6.0_all.deb`) using pure Python stdlib. Double-clicking it in `Downloads` installs `/usr/bin/remote-browser`, `/usr/share/applications/remote-browser.desktop` (trusted automatically in Applications Menu — zero Ubuntu "Untrusted application" popup!), and Bash completion.
  - Built `.desktop` bundles now have `0755` permissions, and `client install` automatically calls `gio set ... metadata::trusted true` on the Pi's `Modern-Chromium-Remote.desktop` icon when `gio` is available.
- **Guided Step 1 → Step 2 UX & Pi Terminal Setup Wizard (`gui.py`, `i18n.py`, `cli.py`):**
  - Redesigned the trilingual GUI (`EN` / `RU` / `HY`) with a Role Switcher (`1. Browser Host (Ubuntu / Linux PC)` | `2. Client (Raspberry Pi)`), a selectable **"What To Do"** guide card showing copy-ready `Host Address (user@hostname.local)` + `Backup IP` once the Host is configured, plain helper hints under every input field, ONE clear primary button, and collapsed **More options**.
  - Added an interactive guided **Client Setup Wizard** to `remote-browser`'s terminal menu so Raspberry Pi users can connect end-to-end without typing CLI flags.

## [0.5.0] - 2026-12-19

### Changed
- **General Open-Source Project Rename (`armath-remote-browser` → `remote-browser`):**
  - Renamed CLI command, Python package, desktop entries (`remote-browser.desktop`, `remote-chromium.desktop`), systemd template unit (`remote-browser@.service`), PulseAudio virtual sinks (`remote_browser_seat_N`), environment variables (`REMOTE_BROWSER_VNC_PASSWORD`, `REMOTE_BROWSER_SEAT`), config/cache/backup paths (`~/.config/remote-browser`, `~/.cache/remote-browser`, `~/.vnc/.remote-browser-baseline`), default host placeholder (`user@browser-host.local`), and single-file release deliverables (`dist/v0.5.0/remote-browser-v0.5.0.sh` & `dist/v0.5.0/Remote-Browser-v0.5.0.desktop`) to general-purpose names for any Linux host + thin client pair.

## [0.4.0] - 2026-12-19

### Added
- **Trilingual Double-Click `.desktop` GUI App (`i18n.py`, `gui.py`, `scripts/build.py`, `templates.py`):**
  - `scripts/build.py` now outputs both `dist/v0.4.0/armath-remote-browser-v0.4.0.sh` (CLI) and `dist/v0.4.0/Armath-Remote-Browser-v0.4.0.desktop` (single-file double-click GUI app, Raspbian 10 `pcmanfm` BFS-compatible, SHA-256 verified in-memory loader — same file works on Ubuntu Host AND Raspberry Pi Client!).
  - Full **English (default), Russian (`RU`), and Armenian (`HY`)** support in all `.desktop` files (`Armath-Remote-Browser-v0.4.0.desktop`, Applications Menu launcher, AND the Pi's `Modern-Chromium-Remote.desktop` icon!) plus a 1-click live `EN | RU | HY` switcher in the GUI header.
  - Native GTK3 GUI with automatic Tkinter fallback, passwordless `sudo -n` before `pkexec`, role-aware Host/Client panels, and collapsible Technical Details log.
- **`git`-Standard, Automation-First English CLI (`cli.py`, `host_setup.py`, `client_setup.py`, `tui.py`):**
  - Added `help [command]`, `gui [--lang en|ru|hy]`, standard `-n` short alias for `--dry-run`, and concise `git`-style `Did you mean:` suggestions on command typos (exit `2`).
  - Hardened non-interactive script execution: `host install` accepts `ARMATH_VNC_PASSWORD` or `--vnc-password-file` and refuses to hang on `getpass` when stdin is not a TTY; `client install` never hangs on interactive `ssh-copy-id` prompts when run non-interactively / with `-y`.

## [0.3.1] - 2026-12-19

### Improved (Adopted Best Practices From `https-time-sync`)
- **Looping Interactive Control Panel With Live Status & Smart Default (`tui.py`, `cli.py`):** The Host/Client menu now loops cleanly with `"Press Enter to return to the menu..."` and `[0] Exit`, displays live installed CLI version status on every turn, and auto-selects the smartest default (`install-cli` when running from an uninstalled/newer bundle, `doctor` once up to date).
- **Automatic `sudo` Elevation Inside Menu (`cli.py`):** Open `bash armath-remote-browser-v0.3.1.sh` without `sudo`; read-only checks (`doctor`, `host seat list`, `client config`) run unprivileged while privileged actions (`host install`, `host uninstall`, `install-cli`) automatically elevate via `sudo`.
- **Safe `KEY=VALUE` Config Parser in `remote-chromium` (`templates.py`):** Replaced `. "$CONF_FILE"` shell sourcing with a CRLF-safe, whitelisted `load_client_conf()` parser that never executes arbitrary shell code even if `client.conf` is edited on Windows.
- **Clean Systemd & Desktop Database Refresh (`host_setup.py`, `client_setup.py`, `uninstall.py`):** Runs `systemctl reset-failed` after `daemon-reload` on host uninstall and refreshes `update-desktop-database` on `.desktop` install/uninstall.

## [0.3.0] - 2026-12-19

### Added
- **Single-File Release Distribution (`scripts/build.py`, `selfinstall.py`, `cli.py`, `install.sh`):**
  - Added pure Python 3.6+ stdlib build script (`python3 scripts/build.py`) that compiles the modular `src/armath_remote_browser/` tree into **ONE** versioned, reproducible, pure-ASCII, pure-LF file: `dist/v<VERSION>/armath-remote-browser-v<VERSION>.sh` (same file works for both the 64-bit Ubuntu Host AND 32-bit Raspberry Pi Client!).
  - Polyglot `sh`/`bash`/`python3`/`./` header works directly from FAT32/exFAT USB drives without `chmod +x`, tolerates Windows CRLF damage, verifies its embedded zlib payload with SHA-256 before executing, and imports all modules straight from memory via a PEP 451 `sys.meta_path` loader (zero temp files, zero SD-card writes, zero `__pycache__`).
  - Added `install-cli [--dry-run] [--yes]` subcommand (and interactive menu option when running from an uninstalled bundle) to install that single file atomically to `/usr/local/bin/armath-remote-browser` + `/etc/bash_completion.d/armath-remote-browser`, automatically migrate legacy `/opt/armath-remote-browser` installs, skip no-op reinstalls (`UP-TO-DATE`), and guard against accidental downgrades.
  - Updated `install.sh` to build the single-file release and install it via `install-cli`, so there is only one installed layout (`/usr/local/bin/armath-remote-browser`, zero `/opt` folder needed).
  - Added `tests/test_single_file_release.py` verifying reproducible builds, in-memory execution, CRLF resilience, SHA-256 tamper rejection, legacy migration, downgrade protection, and zero-leftover self-uninstall.

## [0.2.0] - 2026-12-19

### Added
- **Best-Practice Terminal UI/UX (`tui.py`, `cli.py`):**
  - Zero-dependency Python 3.6+ terminal renderer respecting `NO_COLOR`, `TERM=dumb`, `FORCE_COLOR`, `--color`/`--no-color`, non-TTY piping, and automatic UTF-8 vs. `LC_ALL=C` ASCII symbol fallback.
  - Guided interactive **Terminal Control Panel** when invoked with no arguments on a TTY (auto-detects Ubuntu Host vs. Raspberry Pi Client; falls back to `--help` when non-interactive).
  - Global flags `-q`/`--quiet`, `-v`/`--verbose`, `-y`/`--yes`, `-V`/`--version`, plus machine-readable `--json` output on `doctor`, `status`, `host seat`, and `client config`.
  - Actionable **Problem / Why / Fix** error cards on stderr, semantic exit codes (`0`, `1`, `2`, `3`, `130`), and clean `Ctrl+C` (`KeyboardInterrupt` → `130`) & `BrokenPipeError` handling.
- **New Operational Commands (`client_setup.py`, `host_setup.py`, `cli.py`):**
  - `client config` — inspect or atomically update `client.conf` (`--profile`, `--audio`, `--seat`, `--host`, `--fallback-ip`, `--windowed`/`--fullscreen`, `--quality`, `--compress`) with a Before→After diff preview and confirmation prompt.
  - `host seat restart <N>` & `host seat reset-profile <N>` — restart a single virtual seat or cleanly wipe a student seat's Chromium profile between classes (with destructive `[y/N]` prompt unless `--yes`).
- **Upgraded `remote-chromium` Launcher (`templates.py`):**
  - Clear `[1/4]..[4/4]` startup progress steps on stderr (with `--quiet`, `--no-color`, and `NO_COLOR` support).
  - Single-instance per-seat PID lock (`~/.cache/armath-remote-browser/seat-N.pid`, cleaned automatically on exit and uninstall) to prevent accidental double-click duplicate tunnels/audio streams.
- **Bash Tab Completion (`tui.py`, `install.sh`, `uninstall.py`):**
  - Added `completion bash` covering both `armath-remote-browser` AND `remote-chromium`; auto-installed to `/etc/bash_completion.d/armath-remote-browser` by `install.sh` and cleanly deleted on `uninstall --remove-cli`.

## [0.1.2] - 2026-12-18

### Fixed
- **Zero Runtime & Uninstall Leftovers (`templates.py`, `host_setup.py`, `uninstall.py`, `uninstall.sh`):**
  - Fixed `remote-chromium` exit `cleanup()` order to run `pkill -P "$AUDIO_PID"` *before* `kill "$AUDIO_PID"`, preventing orphan `ssh`/`aplay` children when closing the window.
  - Host `uninstall` now unloads `armath_pi_*` PulseAudio sinks inside `<host_user>`'s session (`XDG_RUNTIME_DIR`), stops SSH-launched `vncserver :N` + cleans stale `/tmp/.X{N}-lock`, reverses `loginctl disable-linger` if we enabled it, and runs `systemctl daemon-reload` *after* deleting `armath-browser@.service`.
  - Client `uninstall` stops active `127.0.0.1:1590*` SSH tunnels and handles root-owned `/usr/local/bin/remote-chromium` cleanly even when run as non-root `pi`.
  - Added `--remove-cli`, `--purge-profiles`, `--purge-backups`, and `uninstall.sh` for complete clean removal while still leaving Chromium 78 & Chrome 77 untouched.

## [0.1.1] - 2026-12-18

### Fixed
- **Twice-Installation Immutable Baseline Backup (`baseline.py`, `host_setup.py`, `client_setup.py`, `uninstall.py`):**
  - Captures and seals original pre-1st-install files ONCE (Host: `~/.vnc/.armath-baseline`; Client: `~/.local/share/armath-remote-browser-backups/baseline`) with SHA-256 verification and read-only permissions on POSIX.
  - Re-running `host install` or `client install` 2, 3, or 10 times (even after manual edits) NEVER overwrites or deletes the original baseline backup, and `uninstall` restores original pre-1st-install files while archiving the baseline directory instead of deleting it.

## [0.1.0] - 2026-12-18

### Added
- **Standalone Zero-Dependency Suite (`apps/armath-remote-browser`):** Pure Python 3.6+ stdlib + POSIX/Bash with pure Unix `LF` line endings and 1-word `./armath-remote-browser` CLI (no `PYTHONPATH`, `venv`, or `pip` required).
- **Ubuntu 64-bit Host Mode (`host install`, `host seat`):**
  - Verifies `x86_64`, waits for dpkg locks, tolerates non-fatal EOL repo warnings, installs `ppa:flatpak/stable` (on Ubuntu `< 20.04`), Flathub `org.chromium.Chromium` (optional `com.google.Chrome`), TigerVNC, Openbox, PulseAudio, OpenSSH, and Avahi mDNS (`<hostname>.local`), and allows `22/tcp` when `ufw` is active.
  - Preserves existing legacy `.deb` Google Chrome `77.0.3865.90` completely untouched and symlinks Flatpak Chromium into `~/.local/share/applications/` for immediate desktop search.
  - Installs borderless Openbox kiosk rule, clipboard sharing (`vncconfig -nowin`), per-seat isolated `--user-data-dir`, WebGL-safe SwiftShader Chromium flags (`--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader` + `--disable-smooth-scrolling`), `while true` auto-relaunch loop, headless-safe per-seat silent virtual PulseAudio sink (`armath_pi_N`), and templated systemd service `armath-browser@.service` (`-localhost yes`, stale lock cleanup).
- **Raspberry Pi 32-bit Thin-Client Mode (`client install`):**
  - Minimal footprint (`tigervnc-viewer` ~585 kB only; leaves native Chromium `78.0.3904.108` untouched).
  - Automates SSH key setup, `known_hosts` pre-population (mDNS + fallback IP), `ssh-copy-id`, and optional VNC password sync (`chmod 600`).
  - Installs `/usr/local/bin/remote-chromium` with `armath-pc.local` → fallback IP auto-resolution, stale tunnel cleanup, automatic remote `:N` wake-up, `fast` (`720p`) vs `crisp` (native) profiles, tuned `Tight` L2/Q7 + `chacha20-poly1305` (no double-compression), isolated low-latency SSH audio (`parec` → Pi `aplay`/`pacat` or optional `96 kbps` Opus) with `trap cleanup`, and one-click `.desktop` icon.
- **Diagnostics & Safe Uninstall (`doctor` / `status`, `uninstall`):** Verifies end-to-end SSH, VNC `:N`, isolated audio sink, and legacy browsers; uninstalls cleanly without touching Chromium 78 or Chrome 77.
