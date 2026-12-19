# Armath Remote Modern Browser (`armath-remote-browser`)

Standalone, 100% open-source installer and launcher that streams modern **Flatpak Chromium** from a 64-bit Ubuntu PC (`armath-pc`) to one or more older 32-bit Raspberry Pis (`armathpi`) with **smooth WebGL-safe visuals AND isolated per-Pi audio** — adding only **~585 kB** (`tigervnc-viewer`) on the Pi and leaving **native Chromium 78** and **legacy Google Chrome 77** 100% untouched.

- **Dual Single-File Releases (`v0.4.0`, matching `https-time-sync`):**
  - **Double-Click GUI App (`Armath-Remote-Browser-v0.4.0.desktop`):** For regular users (no terminal or English needed!). Includes localized `.desktop` metadata (`EN` / `RU` / `HY`) and a **1-click `EN | RU | HY` switcher** in the header (defaults to English), auto-detects Ubuntu Host vs. Raspberry Pi Client, GTK3 + Tkinter fallback, and passwordless `sudo -n` before `pkexec`.
  - **Automation-First CLI (`armath-remote-browser-v0.4.0.sh`):** Strictly English, `git`-standard (`--help`, `help <cmd>`, `-n`/`-y`/`-q`/`-v`/`-V`, flags before or after subcommands, concise `Did you mean` typo hints), 100% non-blocking when called by other scripts (never hangs on password/SSH prompts when stdin is not a TTY!), runs via `bash`/`sh`/`python3`/`./` from USB/FAT32 without `chmod +x`, SHA-256 verified in-memory loader.
- **Zero `PYTHONPATH` / zero `pip`:** Runs on pure Python 3.6+ stdlib (`Ubuntu 18.04` Python `3.6.9`, `Raspbian 10` Python `3.7.3`) + POSIX/Bash.
- **Best-Practice Terminal UX:** Run `bash armath-remote-browser-v0.3.1.sh` (even **without `sudo`**!) for a looping role-aware Host/Client control panel with live installed status, smart defaults, and automatic `sudo` elevation when needed — or script cleanly with `--json`, `--yes` (`-y`), `-q`/`-v`, `--no-color`/`NO_COLOR`, automatic ASCII fallback, Before→After config diffs, Problem/Why/Fix error cards, semantic exit codes (`0/1/2/3/130`), single-instance seat PID locking + CRLF-safe non-executing `client.conf` parser in `remote-chromium`, and `bash` tab completion for both `armath-remote-browser` and `remote-chromium`.
- **Smooth Visuals:** Smart `fast` (`1280x720` fullscreen, 2.25x faster video) vs. `crisp` (native `1080p`) modes, `chacha20-poly1305` SSH without double-compression, `Tight` L2/Q7 encoding, `--disable-smooth-scrolling` (zero rubbery scroll lag), borderless Openbox, clipboard copy/paste (`vncconfig`), auto-relaunch loop (no empty black screen!), and WebGL SwiftShader (`Tinkercad` & `Scratch 3` work!).
- **Isolated Low-Latency Audio:** Each Pi seat gets a silent virtual PulseAudio sink (`armath_pi_1`, `armath_pi_2`, ...) on Ubuntu so sound NEVER blasts from the Ubuntu PC's speakers, pulled over the existing SSH key connection straight into the Pi's pre-installed ALSA `aplay` (**0 kB extra Pi packages**; optional `96 kbps` `--audio opus` mode for busy Wi-Fi).

---

## Quick Start (Single-File Releases — Recommended)

Build both release files into `dist/v0.4.0/`:
```bash
python3 scripts/build.py
```

| Edition | Best For | Single Release File |
|---|---|---|
| **GUI App (EN / RU / HY)** | Regular users on Ubuntu / Raspberry Pi Desktop (double-click, no terminal) | `dist/v0.4.0/Armath-Remote-Browser-v0.4.0.desktop` |
| **CLI Script (English)** | Automation, other scripts, SSH, headless Pis | `dist/v0.4.0/armath-remote-browser-v0.4.0.sh` |

### Option 1: Double-Click Desktop App (English / Русский / Հայերեն)
1. Copy **`Armath-Remote-Browser-v0.4.0.desktop`** to Desktop, Downloads, or a USB drive (same file works on Ubuntu PC AND Raspberry Pi!).
2. **Double-click** it *(choose **Execute** if asked)*.
3. Default language is **English** — click **`EN`**, **`RU`**, or **`HY`** in the top-right corner anytime to switch instantly!
4. Click **Set Up Ubuntu Browser Host** (on PC) or **Set Up This Raspberry Pi Client** (on Pi).

### Option 2: `git`-Style Scriptable CLI (English, Automation-Ready)

On `armath-pc` (64-bit Ubuntu Host):
```bash
sudo bash armath-remote-browser-v0.4.0.sh install-cli
sudo armath-remote-browser host install --user armath --seats 1 --vnc-password-file /path/to/pw -y
```

On `armathpi` (32-bit Raspberry Pi Client):
```bash
sudo bash armath-remote-browser-v0.4.0.sh install-cli
armath-remote-browser client install --host armath@armath-pc.local --fallback-ip 192.168.1.52 --seat 1 -y
```

Now click **"Modern Chromium (Remote)"** on the Pi Desktop (localized in `EN`/`RU`/`HY`, or run `remote-chromium` — press **`F8`** inside fullscreen for the TigerVNC menu).

---

## Deploying Directly From Source (Developers)

```bash
python3 scripts/build.py          # Builds dist/v<VERSION>/armath-remote-browser-v<VERSION>.sh
sudo ./install.sh                 # Builds the single file & installs it to /usr/local/bin/armath-remote-browser
./uninstall.sh                    # Cleanly removes & restores baseline
```

---

## Everyday Commands, Diagnostics & Safe Uninstall

```bash
# Open guided interactive Terminal Control Panel (auto-detects Host vs Client):
armath-remote-browser

# View or tune Pi client settings permanently (shows Before -> After diff):
armath-remote-browser client config
armath-remote-browser client config --profile crisp --audio pcm
armath-remote-browser client config --json

# Manage Ubuntu Host multi-Pi seats (:1..:8):
sudo armath-remote-browser host seat list
sudo armath-remote-browser host seat restart 1
sudo armath-remote-browser host seat reset-profile 1   # Fresh browser between student groups!

# One-off launcher overrides on Raspberry Pi:
remote-chromium --profile crisp
remote-chromium --audio opus                           # 96 kbps Opus for busy Wi-Fi
remote-chromium --audio off --windowed --quiet

# Check full network, SSH, VNC, isolated audio sink, and legacy browser status:
armath-remote-browser doctor
armath-remote-browser doctor --json

# Print Bash tab-completion script (auto-installed by install-cli / sudo ./install.sh):
armath-remote-browser completion bash

# Cleanly remove without ever touching native Chromium 78 or legacy Chrome 77:
sudo armath-remote-browser uninstall --mode host --remove-cli
armath-remote-browser uninstall --mode client --remove-cli
# (Optional flags: --purge-profiles  --purge-backups  --purge-flatpak  --yes)
```

### Global Flags & Exit Codes

- **Global flags:** `--color {auto,always,never}`, `--no-color` (also respects `NO_COLOR` & `TERM=dumb`), `-q`/`--quiet`, `-v`/`--verbose`, `-y`/`--yes`, `--json` (on `doctor`, `status`, `host seat`, `client config`), `-V`/`--version`, `-h`/`--help`.
- **Exit codes:** `0` Success, `1` Health / Runtime error, `2` Bad arguments, `3` Needs `sudo`, `130` Cancelled (`Ctrl+C`).
