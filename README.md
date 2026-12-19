# Remote Modern Browser (`remote-browser`)

Standalone, 100% open-source installer and launcher that streams modern **Flatpak Chromium** from a 64-bit Ubuntu PC (`browser-host`) to one or more older 32-bit Raspberry Pis (`pi-client`) with **smooth WebGL-safe visuals AND isolated per-Pi audio** — adding only **~585 kB** (`tigervnc-viewer`) on the Pi and leaving **native Chromium 78** and **legacy Google Chrome 77** 100% untouched.

- **Triple Single-File Releases (`v0.7.1`):**
  - **Native `.deb` Installer (`remote-browser_0.7.1_all.deb` — Recommended for Ubuntu & Raspberry Pi Desktop):** Double-click straight in `Downloads` or USB → click **Install** → **100% trusted icon in the Applications Menu** (zero "Untrusted application" popup, zero `chmod +x`, zero terminal!).
  - **Portable Double-Click GUI (`Remote-Browser-v0.7.1.desktop`):** Portable USB run-without-install for Raspberry Pi OS (`pcmanfm`); trilingual `EN` (default) / `RU` / `HY` with guided **Step 1 (Host PC) → Step 2 (Raspberry Pi)** cards, collapsible **Advanced Host Options** checkboxes (auto-hiding browser picker when only 1 browser engine is enabled), plain helper hints, and copy-ready Host Address + LAN IP display.
  - **Automation-First CLI (`remote-browser-v0.7.1.sh`):** Strictly English, `git`-standard (`--help`, `help <cmd>`, `-n`/`-y`/`-q`/`-v`/`-V`, flags before or after subcommands, `host options [--json]`, `client discover [--json]`, `client install --auto`, concise `Did you mean` typo hints), guided Host & Client terminal menus with **`[a]` Advanced Options** (`[x]`/`[ ]` checkboxes), **`[h/?]` Help**, and **`[0/q]` Exit**, 100% non-blocking when scripted, and launches the GUI anytime with `bash remote-browser-v0.7.1.sh gui`.
- **Zero `PYTHONPATH` / zero `pip`:** Runs on pure Python 3.6+ stdlib (`Ubuntu 18.04` Python `3.6.9`, `Raspbian 10` Python `3.7.3`) + POSIX/Bash.
- **Best-Practice Terminal UX:** Run `bash remote-browser-v0.7.0.sh` (even **without `sudo`**!) for a looping role-aware Host/Client control panel with built-in `[a]` Advanced Options, `[h/?]` Help (`h <cmd>`), `[0/q]` Exit, live installed status, smart defaults, and automatic `sudo` elevation when needed — or script cleanly with `--json`, `--yes` (`-y`), `-q`/`-v`, `--no-color`/`NO_COLOR`, automatic ASCII fallback, Before→After config diffs, Problem/Why/Fix error cards, semantic exit codes (`0/1/2/3/130`), single-instance seat PID locking + CRLF-safe non-executing `client.conf` parser in `remote-chromium`, and `bash` tab completion for both `remote-browser` and `remote-chromium`.
- **Smooth Visuals:** Smart `fast` (`1280x720` fullscreen, 2.25x faster video) vs. `crisp` (native `1080p`) modes, `chacha20-poly1305` SSH without double-compression, `Tight` L2/Q7 encoding, `--disable-smooth-scrolling` (zero rubbery scroll lag), borderless Openbox, clipboard copy/paste (`vncconfig`), auto-relaunch loop (no empty black screen!), and WebGL SwiftShader (`Tinkercad` & `Scratch 3` work!).
- **Isolated Low-Latency Audio:** Each Pi seat gets a silent virtual PulseAudio sink (`remote_browser_seat_1`, `remote_browser_seat_2`, ...) on Ubuntu so sound NEVER blasts from the Ubuntu PC's speakers, pulled over the existing SSH key connection straight into the Pi's pre-installed ALSA `aplay` (**0 kB extra Pi packages**; optional `96 kbps` `--audio opus` mode for busy Wi-Fi).

---

## Quick Start (Single-File Releases — Recommended)

Build all 3 release files into `dist/v0.7.1/`:
```bash
python3 scripts/build.py
```

| Edition | Best For | Release File |
|---|---|---|
| **`.deb` Package (Recommended)** | **Ubuntu Desktop & Raspberry Pi Desktop** (double-click in `Downloads`, zero trust prompt!) | `dist/v0.7.1/remote-browser_0.7.1_all.deb` |
| **Portable `.desktop` (EN / RU / HY)** | Raspberry Pi OS USB drive (`pcmanfm`, no install) | `dist/v0.7.1/Remote-Browser-v0.7.1.desktop` |
| **CLI Script (English)** | Automation, other scripts, SSH, headless Pis (or `bash ... gui`) | `dist/v0.7.1/remote-browser-v0.7.1.sh` |

### Option 1: Double-Click `.deb` Installer (Zero Trust Errors on Ubuntu & Pi OS)
1. Double-click **`remote-browser_0.7.0_all.deb`** right in `Downloads` or on a USB drive *(same file works on Ubuntu PC AND Raspberry Pi! Or run `sudo dpkg -i remote-browser_0.7.0_all.deb`)*.
2. Click **Install** and enter your password once.
3. Open **Remote Browser Setup** from your **Applications Menu** (trusted automatically!), switch `EN` / `RU` / `HY` in the top-right corner anytime, and follow the built-in **Step 1 (Ubuntu PC) → Step 2 (Raspberry Pi)** guide!

### Option 2: Portable GUI Without Installing
- **On Raspberry Pi OS:** Double-click **`Remote-Browser-v0.7.0.desktop`** *(choose Execute)*.
- **On Ubuntu (without moving/trusting `.desktop`):** Run `bash remote-browser-v0.7.0.sh gui` from any folder.

### Option 3: `git`-Style Scriptable CLI (English, Automation-Ready)

On `browser-host` (64-bit Ubuntu Host):
```bash
sudo bash remote-browser-v0.7.0.sh install-cli
remote-browser host options                         # Inspect browser tiers & setup checkboxes
sudo remote-browser host install --user ubuntu --seats 1 --vnc-password-file /path/to/pw -y
```

On `pi-client` (32-bit Raspberry Pi Client):
```bash
sudo bash remote-browser-v0.7.1.sh install-cli
remote-browser client install --auto -y                                            # Zero-typing via optional PeerGrid!
# Or manually without PeerGrid:
remote-browser client install --host user@browser-host.local --fallback-ip 192.168.1.52 --seat 1 -y
```

Now click **"Modern Chromium (Remote)"** on the Pi Desktop (localized in `EN`/`RU`/`HY`, or run `remote-chromium` — press **`F8`** inside fullscreen for the TigerVNC menu).

---

## Deploying Directly From Source (Developers)

```bash
python3 scripts/build.py          # Builds dist/v<VERSION>/remote-browser-v<VERSION>.sh
sudo ./install.sh                 # Builds the single file & installs it to /usr/local/bin/remote-browser
./uninstall.sh                    # Cleanly removes & restores baseline
```

---

## Everyday Commands, Diagnostics & Safe Uninstall

```bash
# Open guided interactive Terminal Control Panel (auto-detects Host vs Client):
remote-browser

# View or tune Pi client settings permanently (shows Before -> After diff):
remote-browser client config
remote-browser client config --profile crisp --audio pcm
remote-browser client config --json

# Manage Ubuntu Host multi-Pi seats (:1..:8):
sudo remote-browser host seat list
sudo remote-browser host seat restart 1
sudo remote-browser host seat reset-profile 1   # Fresh browser between student groups!

# One-off launcher overrides on Raspberry Pi:
remote-chromium --profile crisp
remote-chromium --audio opus                           # 96 kbps Opus for busy Wi-Fi
remote-chromium --audio off --windowed --quiet

# Check full network, SSH, VNC, isolated audio sink, and legacy browser status:
remote-browser doctor
remote-browser doctor --json

# Print Bash tab-completion script (auto-installed by install-cli / sudo ./install.sh):
remote-browser completion bash

# Cleanly remove without ever touching native Chromium 78 or legacy Chrome 77:
sudo remote-browser uninstall --mode host --remove-cli
remote-browser uninstall --mode client --remove-cli
# (Optional flags: --purge-profiles  --purge-backups  --purge-flatpak  --yes)
```

### Global Flags & Exit Codes

- **Global flags:** `--color {auto,always,never}`, `--no-color` (also respects `NO_COLOR` & `TERM=dumb`), `-q`/`--quiet`, `-v`/`--verbose`, `-y`/`--yes`, `--json` (on `doctor`, `status`, `host seat`, `client config`), `-V`/`--version`, `-h`/`--help`.
- **Exit codes:** `0` Success, `1` Health / Runtime error, `2` Bad arguments, `3` Needs `sudo`, `130` Cancelled (`Ctrl+C`).

---

## License

MIT License — see [LICENSE](LICENSE).
