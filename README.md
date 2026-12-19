# Armath Remote Modern Browser (`armath-remote-browser`)

Standalone, 100% open-source installer and launcher that streams modern **Flatpak Chromium** from a 64-bit Ubuntu PC (`armath-pc`) to one or more older 32-bit Raspberry Pis (`armathpi`) with **smooth WebGL-safe visuals AND isolated per-Pi audio** — adding only **~585 kB** (`tigervnc-viewer`) on the Pi and leaving **native Chromium 78** and **legacy Google Chrome 77** 100% untouched.

- **Single-File Release (`v0.3.1`, like `https-time-sync`):** Copy **ONE** self-contained file (`armath-remote-browser-v0.3.1.sh`, pure ASCII, pure LF) via USB or `scp` to either the Ubuntu Host OR any Raspberry Pi and run it directly with `bash`, `sh`, `python3`, or `./` — works on FAT32/exFAT USB drives without `chmod +x`, imports straight from memory (zero temp files, zero SD wear, SHA-256 verified), and installs itself as `/usr/local/bin/armath-remote-browser` with `install-cli`.
- **Zero `PYTHONPATH` / zero `pip`:** Runs on pure Python 3.6+ stdlib (`Ubuntu 18.04` Python `3.6.9`, `Raspbian 10` Python `3.7.3`) + POSIX/Bash.
- **Best-Practice Terminal UX:** Run `bash armath-remote-browser-v0.3.1.sh` (even **without `sudo`**!) for a looping role-aware Host/Client control panel with live installed status, smart defaults, and automatic `sudo` elevation when needed — or script cleanly with `--json`, `--yes` (`-y`), `-q`/`-v`, `--no-color`/`NO_COLOR`, automatic ASCII fallback, Before→After config diffs, Problem/Why/Fix error cards, semantic exit codes (`0/1/2/3/130`), single-instance seat PID locking + CRLF-safe non-executing `client.conf` parser in `remote-chromium`, and `bash` tab completion for both `armath-remote-browser` and `remote-chromium`.
- **Smooth Visuals:** Smart `fast` (`1280x720` fullscreen, 2.25x faster video) vs. `crisp` (native `1080p`) modes, `chacha20-poly1305` SSH without double-compression, `Tight` L2/Q7 encoding, `--disable-smooth-scrolling` (zero rubbery scroll lag), borderless Openbox, clipboard copy/paste (`vncconfig`), auto-relaunch loop (no empty black screen!), and WebGL SwiftShader (`Tinkercad` & `Scratch 3` work!).
- **Isolated Low-Latency Audio:** Each Pi seat gets a silent virtual PulseAudio sink (`armath_pi_1`, `armath_pi_2`, ...) on Ubuntu so sound NEVER blasts from the Ubuntu PC's speakers, pulled over the existing SSH key connection straight into the Pi's pre-installed ALSA `aplay` (**0 kB extra Pi packages**; optional `96 kbps` `--audio opus` mode for busy Wi-Fi).

---

## Quick Start (Single-File Release — Recommended)

Build the single file once (or grab it from `dist/v0.3.1/`):
```bash
python3 scripts/build.py
```

### Step 1: Set Up the Ubuntu 64-bit Host PC (`armath-pc`)

Copy **ONE** file to `armath-pc`:
```powershell
scp apps\armath-remote-browser\dist\v0.3.1\armath-remote-browser-v0.3.1.sh armath@192.168.1.52:~/
```

On `armath-pc` (no `chmod +x` needed!):
```bash
sudo bash armath-remote-browser-v0.3.1.sh install-cli
sudo armath-remote-browser host install --user armath --seats 1
```
*(Or open the looping menu without `sudo`: `bash armath-remote-browser-v0.3.1.sh`. Want 2 or 3 Raspberry Pis to share the same Ubuntu PC simultaneously? Pass `--seats 3` or run `host seat add 2` later!)*

---

### Step 2: Set Up Each Raspberry Pi Thin Client (`armathpi`)

Copy that **same ONE file** to `armathpi`:
```powershell
scp apps\armath-remote-browser\dist\v0.3.1\armath-remote-browser-v0.3.1.sh pi@192.168.1.100:~/
```

On `armathpi`:
```bash
sudo bash armath-remote-browser-v0.3.1.sh install-cli
armath-remote-browser client install --host armath@armath-pc.local --fallback-ip 192.168.1.52 --seat 1
```

Now click **"Modern Chromium (Remote)"** on the Pi Desktop (or run `remote-chromium` — press **`F8`** inside fullscreen for the TigerVNC menu).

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
