# Armath Remote Modern Browser (`armath-remote-browser`)

Standalone, 100% open-source installer and launcher that streams modern **Flatpak Chromium** from a 64-bit Ubuntu PC (`armath-pc`) to one or more older 32-bit Raspberry Pis (`armathpi`) with **smooth WebGL-safe visuals AND isolated per-Pi audio** — adding only **~585 kB** (`tigervnc-viewer`) on the Pi and leaving **native Chromium 78** and **legacy Google Chrome 77** 100% untouched.

- **Zero `PYTHONPATH` / zero `pip`:** Runs on pure Python 3.6+ stdlib (`Ubuntu 18.04` Python `3.6.9`, `Raspbian 10` Python `3.7.3`) + POSIX/Bash.
- **Smooth Visuals:** Smart `fast` (`1280x720` fullscreen, 2.25x faster video) vs. `crisp` (native `1080p`) modes, `chacha20-poly1305` SSH without double-compression, `Tight` L2/Q7 encoding, `--disable-smooth-scrolling` (zero rubbery scroll lag), borderless Openbox, clipboard copy/paste (`vncconfig`), auto-relaunch loop (no empty black screen!), and WebGL SwiftShader (`Tinkercad` & `Scratch 3` work!).
- **Isolated Low-Latency Audio:** Each Pi seat gets a silent virtual PulseAudio sink (`armath_pi_1`, `armath_pi_2`, ...) on Ubuntu so sound NEVER blasts from the Ubuntu PC's speakers, pulled over the existing SSH key connection straight into the Pi's pre-installed ALSA `aplay` (**0 kB extra Pi packages**; optional `96 kbps` `--audio opus` mode for busy Wi-Fi).

---

## Step 1: Set Up the Ubuntu 64-bit Host PC (`armath-pc`)

Copy the folder to `armath-pc` (or run directly after copying):
```powershell
scp -r apps\armath-remote-browser armath@192.168.1.52:~/
```

On `armath-pc`:
```bash
cd ~/armath-remote-browser
chmod +x armath-remote-browser install.sh
sudo ./install.sh
sudo armath-remote-browser host install --user armath --seats 1
```
*(Want 2 or 3 Raspberry Pis to share the same Ubuntu PC simultaneously with separate profiles and audio? Pass `--seats 3` or run `sudo armath-remote-browser host seat add 2` later!)*

---

## Step 2: Set Up Each Raspberry Pi Thin Client (`armathpi`)

Copy the folder to `armathpi`:
```powershell
scp -r apps\armath-remote-browser pi@192.168.1.100:~/
```

On `armathpi`:
```bash
cd ~/armath-remote-browser
chmod +x armath-remote-browser install.sh
sudo ./install.sh
armath-remote-browser client install --host armath@armath-pc.local --fallback-ip 192.168.1.52 --seat 1
```

Now click **"Modern Chromium (Remote)"** on the Pi Desktop (or run `remote-chromium` — press **`F8`** inside fullscreen for the TigerVNC menu).

---

## Everyday Options, Diagnostics & Safe Uninstall

```bash
# Crisp 1080p reading / CAD mode on Ethernet:
remote-chromium --profile crisp

# Weak classroom Wi-Fi (96 kbps Opus audio — requires `opus-tools` on host & Pi):
remote-chromium --audio opus

# Mute audio or open in a window instead of fullscreen:
remote-chromium --audio off --windowed

# Check full network, SSH, VNC, isolated audio sink, and legacy browser status:
armath-remote-browser doctor

# Cleanly remove without ever touching native Chromium 78 or legacy Chrome 77:
sudo armath-remote-browser uninstall --mode host --remove-cli
armath-remote-browser uninstall --mode client --remove-cli
# (Optional flags: --purge-profiles  --purge-backups  --purge-flatpak; or run ./uninstall.sh)
```
