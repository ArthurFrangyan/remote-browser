# Changelog

All notable changes to **Armath Remote Modern Browser (`armath-remote-browser`)** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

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
