"""Pure-Unix-LF template generators for Ubuntu Host (:N VNC + isolated audio) & Raspberry Pi Client."""

from typing import Dict

SUPPORTED_BROWSERS = {
    "flatpak-chromium": "org.chromium.Chromium",
    "chromium": "org.chromium.Chromium",
    "flatpak-chrome": "com.google.Chrome",
    "chrome": "com.google.Chrome",
}


def render_openbox_kiosk_xml():
    # type: () -> str
    """Borderless maximized single-app Openbox config inside virtual display :N."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<openbox_config xmlns="http://openbox.org/3.4/rc">
  <desktops>
    <number>1</number>
    <firstdesk>1</firstdesk>
  </desktops>
  <applications>
    <application class="*">
      <decor>no</decor>
      <maximized>true</maximized>
      <focus>yes</focus>
    </application>
  </applications>
</openbox_config>
"""


def render_xstartup_seat_sh(
    browser_key="flatpak-chromium",
    openbox_cfg_path="$HOME/.config/remote-browser/openbox-kiosk-rc.xml",
    host_audio=True,
):
    # type: (str, str, bool) -> str
    """Resilient Xvnc startup script: optional isolated virtual audio sink, clipboard, borderless Openbox & WebGL-safe auto-relaunch."""
    app_id = SUPPORTED_BROWSERS.get(browser_key, SUPPORTED_BROWSERS["flatpak-chromium"])
    if host_audio:
        audio_setup = """SINK_NAME="remote_browser_seat_${SEAT}"
# Ensure user PulseAudio is running even on headless boot before physical :0 login
if command -v pulseaudio >/dev/null 2>&1; then
  pulseaudio --check 2>/dev/null || pulseaudio -D --exit-idle-time=-1 2>/dev/null || true
fi

# Create silent per-Pi virtual sink so browser audio NEVER blasts out of the Host PC's speakers!
if command -v pactl >/dev/null 2>&1; then
  if ! pactl list short sinks 2>/dev/null | awk '{print $2}' | grep -qx "$SINK_NAME"; then
    pactl load-module module-null-sink \
      sink_name="$SINK_NAME" \
      sink_properties="device.description=Remote_Browser_Seat_${SEAT}_Browser" >/dev/null 2>&1 || true
  fi
fi

export PULSE_SINK="$SINK_NAME"
"""
        launch_prefix = """    PULSE_SINK="'"$SINK_NAME"'" flatpak run \
      --socket=pulseaudio \
      --env="PULSE_SINK='"$SINK_NAME"'" \
"""
    else:
        audio_setup = "# Host audio streaming disabled (--no-host-audio)\n"
        launch_prefix = "    flatpak run "

    return """#!/bin/sh
# Managed by remote-browser — resilient VNC seat startup with WebGL-safe auto-relaunch loop
unset SESSION_MANAGER
unset DBUS_SESSION_BUS_ADDRESS

SEAT="${{REMOTE_BROWSER_SEAT:-$(printf '%s' "${{DISPLAY:-:1}}" | sed 's/^://; s/\\..*$//')}}"
[ -n "$SEAT" ] || SEAT="1"
APP_ID="{app_id}"
PROFILE_DIR="$HOME/.var/app/{app_id}/config/chromium-pi-${{SEAT}}"
mkdir -p "$PROFILE_DIR"

{audio_setup}export REMOTE_BROWSER_SEAT="$SEAT"

exec dbus-run-session -- sh -c '
  if [ -f "{openbox_cfg}" ]; then
    openbox --config-file "{openbox_cfg}" &
  else
    openbox &
  fi
  if command -v vncconfig >/dev/null 2>&1; then
    vncconfig -nowin &
  fi
  sleep 1
  while true; do
{launch_prefix}      "'"$APP_ID"'" \
      --user-data-dir="'"$PROFILE_DIR"'" \
      --use-gl=angle \
      --use-angle=swiftshader \
      --enable-unsafe-swiftshader \
      --disable-smooth-scrolling \
      --disable-dev-shm-usage \
      --disk-cache-size=104857600 \
      --no-first-run \
      --no-default-browser-check \
      --start-maximized
    sleep 1
  done
'
""".format(
        app_id=app_id,
        openbox_cfg=openbox_cfg_path,
        audio_setup=audio_setup,
        launch_prefix=launch_prefix,
    )


def render_host_browser_desktop_entry(app_id="org.chromium.Chromium"):
    # type: (str) -> str
    """Clean desktop shortcut for the Host PC's ~/Desktop pointing to the installed Flatpak browser."""
    label = "Google Chrome (Flatpak)" if app_id == "com.google.Chrome" else "Chromium (Modern Flatpak)"
    return """[Desktop Entry]
Version=1.0
Type=Application
Name={label}
Comment=Modern isolated Flatpak browser installed by remote-browser
Exec=flatpak run {app_id}
Icon=web-browser
Terminal=false
Categories=Network;WebBrowser;
StartupNotify=true
""".format(label=label, app_id=app_id)


def render_systemd_unit(host_user, host_home, geometry="1280x720"):
    # type: (str, str, str) -> str
    """Templated systemd unit remote-browser@.service for seats :1, :2, ... with stale lock recovery."""
    xstartup = "{}/.config/remote-browser/xstartup-seat.sh".format(host_home.rstrip("/"))
    return """[Unit]
Description=Remote Modern Browser Virtual Seat :%i (%s)
After=network-online.target sound.target avahi-daemon.service
Wants=network-online.target

[Service]
Type=simple
User={user}
WorkingDirectory={home}
Environment="HOME={home}"
Environment="USER={user}"
Environment="REMOTE_BROWSER_SEAT=%i"
ExecStartPre=/bin/sh -c 'if ! pgrep -f "Xtigervnc :%i\\\\b" >/dev/null 2>&1; then rm -f /tmp/.X%i-lock /tmp/.X11-unix/X%i; fi'
ExecStart=/usr/bin/vncserver :%i -fg -localhost yes -geometry {geometry} -depth 24 -xstartup {xstartup}
ExecStop=/usr/bin/vncserver -kill :%i
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
""".format(user=host_user, home=host_home.rstrip("/"), geometry=geometry, xstartup=xstartup)


def render_client_conf(config):
    # type: (Dict[str, str]) -> str
    lines = [
        "# Managed by remote-browser — Raspberry Pi thin-client config",
        'HOST_USER="{}"'.format(config.get("HOST_USER", "user")),
        'PRIMARY_HOST="{}"'.format(config.get("PRIMARY_HOST", "browser-host.local")),
        'FALLBACK_IP="{}"'.format(config.get("FALLBACK_IP", "")),
        'SEAT="{}"'.format(config.get("SEAT", "1")),
        'PROFILE="{}"'.format(config.get("PROFILE", "fast")),
        'AUDIO_MODE="{}"'.format(config.get("AUDIO_MODE", "pcm")),
        'QUALITY_LEVEL="{}"'.format(config.get("QUALITY_LEVEL", "7")),
        'COMPRESS_LEVEL="{}"'.format(config.get("COMPRESS_LEVEL", "2")),
        'FULLSCREEN="{}"'.format(config.get("FULLSCREEN", "1")),
        'PASSWD_FILE="{}"'.format(config.get("PASSWD_FILE", "$HOME/.config/remote-browser/passwd")),
    ]
    return "\n".join(lines) + "\n"


def render_remote_chromium_launcher():
    # type: () -> str
    """One-click Pi launcher (/usr/local/bin/remote-chromium): mDNS->IP resolve, smooth Tight VNC + isolated SSH audio."""
    return r"""#!/usr/bin/env bash
# Managed by remote-browser — Smooth WebGL Visuals + Isolated Audio Remote Browser Launcher
set -u

CONF_FILE="$HOME/.config/remote-browser/client.conf"
HOST_USER="user"
PRIMARY_HOST="browser-host.local"
FALLBACK_IP=""
SEAT="1"
PROFILE="fast"
AUDIO_MODE="pcm"
QUALITY_LEVEL="7"
COMPRESS_LEVEL="2"
FULLSCREEN="1"
PASSWD_FILE="$HOME/.config/remote-browser/passwd"
OPEN_URL=""
QUIET="0"
USE_COLOR="1"
if [ -n "${NO_COLOR:-}" ] || [ "${TERM:-}" = "dumb" ] || [ ! -t 2 ]; then
  USE_COLOR="0"
fi

# Parse KEY=VALUE client.conf safely without sourcing/executing arbitrary shell code (CRLF-safe)
load_client_conf() {
  local cfg="$1" line key val
  [ -r "$cfg" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    line="${line#"${line%%[![:space:]]*}"}"
    line="${line%"${line##*[![:space:]]}"}"
    case "$line" in
      ""|\#*) continue ;;
      *=*) ;;
      *) continue ;;
    esac
    key="${line%%=*}"
    val="${line#*=}"
    key="${key%"${key##*[![:space:]]}"}"
    val="${val#"${val%%[![:space:]]*}"}"
    if [ "${#val}" -ge 2 ]; then
      case "$val" in
        \"*\") val="${val#\"}"; val="${val%\"}" ;;
        \'*\') val="${val#\'}"; val="${val%\'}" ;;
        *) val="${val%%#*}"; val="${val%"${val##*[![:space:]]}"}" ;;
      esac
    else
      val="${val%%#*}"
      val="${val%"${val##*[![:space:]]}"}"
    fi
    case "$key" in
      HOST_USER) HOST_USER="$val" ;;
      PRIMARY_HOST) PRIMARY_HOST="$val" ;;
      FALLBACK_IP) FALLBACK_IP="$val" ;;
      SEAT) SEAT="$val" ;;
      PROFILE) PROFILE="$val" ;;
      AUDIO_MODE) AUDIO_MODE="$val" ;;
      QUALITY_LEVEL) QUALITY_LEVEL="$val" ;;
      COMPRESS_LEVEL) COMPRESS_LEVEL="$val" ;;
      FULLSCREEN) FULLSCREEN="$val" ;;
      PASSWD_FILE) PASSWD_FILE="${val/\$HOME/$HOME}" ;;
    esac
  done < "$cfg"
}
load_client_conf "$CONF_FILE"

while [ $# -gt 0 ]; do
  case "$1" in
    --seat) SEAT="$2"; shift 2 ;;
    --profile) PROFILE="$2"; shift 2 ;;
    --audio) AUDIO_MODE="$2"; shift 2 ;;
    --windowed) FULLSCREEN="0"; shift ;;
    --fullscreen) FULLSCREEN="1"; shift ;;
    --host) PRIMARY_HOST="$2"; shift 2 ;;
    --fallback-ip) FALLBACK_IP="$2"; shift 2 ;;
    --url) OPEN_URL="$2"; shift 2 ;;
    -q|--quiet) QUIET="1"; shift ;;
    --no-color) USE_COLOR="0"; shift ;;
    http://*|https://*) OPEN_URL="$1"; shift ;;
    -h|--help)
      echo "Usage: remote-chromium [--seat N] [--profile fast|crisp] [--audio pcm|opus|off] [--windowed] [--quiet] [--no-color] [URL]"
      exit 0
      ;;
    *) shift ;;
  esac
done

log_step() {
  [ "$QUIET" = "1" ] && return 0
  local tag="$1"
  local msg="$2"
  if [ "$USE_COLOR" = "1" ]; then
    printf '\033[1;36m%s\033[0m %s\n' "$tag" "$msg" >&2
  else
    printf '%s %s\n' "$tag" "$msg" >&2
  fi
}

show_err() {
  local msg="$1"
  echo "ERROR: $msg" >&2
  if [ ! -t 1 ] && [ -n "${DISPLAY:-}" ] && command -v zenity >/dev/null 2>&1; then
    zenity --error --title="Modern Chromium (Remote)" --text="$msg" --width=420 >/dev/null 2>&1 || true
  fi
}

# Prevent duplicate concurrent launcher instances for the same seat
LOCK_DIR="$HOME/.cache/remote-browser"
LOCK_FILE="$LOCK_DIR/seat-${SEAT}.pid"
mkdir -p "$LOCK_DIR"
if [ -f "$LOCK_FILE" ]; then
  OLD_PID="$(cat "$LOCK_FILE" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
    log_step "[OK]" "Modern Chromium (seat :${SEAT}) is already running (PID ${OLD_PID})."
    exit 0
  fi
  rm -f "$LOCK_FILE"
fi
echo "$$" > "$LOCK_FILE"

TUNNEL_PID=""
AUDIO_PID=""

cleanup() {
  if [ -n "$AUDIO_PID" ]; then
    # Kill child ssh/parec/aplay processes BEFORE killing subshell so they never re-parent to PID 1!
    pkill -P "$AUDIO_PID" 2>/dev/null || true
    kill "$AUDIO_PID" 2>/dev/null || true
  fi
  if [ -n "$TUNNEL_PID" ]; then
    kill "$TUNNEL_PID" 2>/dev/null || true
  fi
  rm -f "$LOCK_FILE" 2>/dev/null || true
  rmdir "$LOCK_DIR" 2>/dev/null || true
}
trap cleanup EXIT INT TERM HUP

probe_tcp22() {
  local h="$1"
  [ -n "$h" ] || return 1
  python3 -c '
import socket, sys
try:
    s = socket.create_connection((sys.argv[1], 22), timeout=2.0)
    s.close()
    sys.exit(0)
except OSError:
    sys.exit(1)
' "$h"
}

log_step "[1/4]" "Finding Ubuntu host ($PRIMARY_HOST${FALLBACK_IP:+ / $FALLBACK_IP})..."
TARGET_HOST=""
if probe_tcp22 "$PRIMARY_HOST"; then
  TARGET_HOST="$PRIMARY_HOST"
elif [ -n "$FALLBACK_IP" ] && probe_tcp22 "$FALLBACK_IP"; then
  TARGET_HOST="$FALLBACK_IP"
else
  show_err "Cannot reach Ubuntu Browser Host ($PRIMARY_HOST${FALLBACK_IP:+ or $FALLBACK_IP}) on SSH port 22. Check that the Ubuntu PC is powered on and connected to the same local network."
  exit 1
fi

REMOTE_PORT=$((5900 + SEAT))
LOCAL_PORT=$((15900 + SEAT))
TARGET="${HOST_USER}@${TARGET_HOST}"
SSH_OPTS=(
  -o BatchMode=yes
  -o ConnectTimeout=5
  -o StrictHostKeyChecking=accept-new
  -o Compression=no
  -o IPQoS=lowdelay
  -o ServerAliveInterval=15
  -o ServerAliveCountMax=3
  -c chacha20-poly1305@openssh.com
)

# Detect Pi monitor resolution for smart fast (720p) vs crisp (native) geometry
detect_geometry() {
  local native="1280x720"
  if command -v xrandr >/dev/null 2>&1 && [ -n "${DISPLAY:-}" ]; then
    local det
    det="$(xrandr 2>/dev/null | awk '/\*/ {print $1; exit}')"
    [ -n "$det" ] && native="$det"
  fi
  if [ "$PROFILE" = "crisp" ]; then
    echo "$native"
    return
  fi
  # Fast video profile: cap at 1280x720 (2.25x fewer pixels than 1080p) or keep 1024x768 on 4:3 screens
  case "$native" in
    1024x768|800x600|1280x720|1366x768) echo "$native" ;;
    *) echo "1280x720" ;;
  esac
}

GEOM="$(detect_geometry)"

# Clean any stale local SSH tunnel left bound to this seat's local port
if command -v pkill >/dev/null 2>&1; then
  pkill -f "ssh .*127\.0\.0\.1:${LOCAL_PORT}:127\.0\.0\.1:${REMOTE_PORT}" 2>/dev/null || true
fi

# Verify SSH key auth & ensure virtual display :SEAT + virtual audio sink exist on Ubuntu Host
REMOTE_BOOT_CMD="
SEAT=${SEAT}
GEOM=${GEOM}
if ! vncserver -list 2>/dev/null | grep -q \"^:\${SEAT}[[:space:]]\"; then
  if ! pgrep -f \"Xtigervnc :\${SEAT}\\b\" >/dev/null 2>&1; then
    rm -f \"/tmp/.X\${SEAT}-lock\" \"/tmp/.X11-unix/X\${SEAT}\" 2>/dev/null || true
  fi
  XSTART=\"\$HOME/.config/remote-browser/xstartup-seat.sh\"
  if [ -x \"\$XSTART\" ]; then
    REMOTE_BROWSER_SEAT=\"\${SEAT}\" vncserver \":\${SEAT}\" -localhost yes -geometry \"\${GEOM}\" -depth 24 -xstartup \"\$XSTART\" >/dev/null 2>&1
  else
    vncserver \":\${SEAT}\" -localhost yes -geometry \"\${GEOM}\" -depth 24 >/dev/null 2>&1
  fi
  sleep 1
fi
if command -v pulseaudio >/dev/null 2>&1; then
  pulseaudio --check 2>/dev/null || pulseaudio -D --exit-idle-time=-1 2>/dev/null || true
fi
if command -v pactl >/dev/null 2>&1; then
  SINK=\"remote_browser_seat_\${SEAT}\"
  pactl list short sinks 2>/dev/null | awk '{print \$2}' | grep -qx \"\$SINK\" || pactl load-module module-null-sink sink_name=\"\$SINK\" sink_properties=\"device.description=Remote_Browser_Seat_\${SEAT}_Browser\" >/dev/null 2>&1 || true
fi
"

log_step "[2/4]" "Checking virtual display :${SEAT} and isolated audio sink on ${TARGET}..."
if ! ssh "${SSH_OPTS[@]}" "$TARGET" "$REMOTE_BOOT_CMD"; then
  show_err "SSH login to $TARGET failed or remote display :$SEAT could not start. Run: remote-browser doctor"
  exit 1
fi

# Optional URL forwarding into running remote browser seat
if [ -n "$OPEN_URL" ]; then
  ssh "${SSH_OPTS[@]}" "$TARGET" "DISPLAY=:${SEAT} PULSE_SINK=remote_browser_seat_${SEAT} flatpak run --socket=pulseaudio --env=PULSE_SINK=remote_browser_seat_${SEAT} org.chromium.Chromium --user-data-dir=\"\$HOME/.var/app/org.chromium.Chromium/config/chromium-pi-${SEAT}\" $(printf '%q' "$OPEN_URL") >/dev/null 2>&1 &" || true
fi

# Open fast, no-double-compression SSH tunnel for VNC
log_step "[3/4]" "Opening fast SSH tunnel (chacha20-poly1305, seat :${SEAT}, ${GEOM})..."
ssh "${SSH_OPTS[@]}" -N -o ExitOnForwardFailure=yes -L "127.0.0.1:${LOCAL_PORT}:127.0.0.1:${REMOTE_PORT}" "$TARGET" &
TUNNEL_PID=$!

# Wait up to 5 seconds for local forwarded VNC port
READY=0
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
  if python3 -c '
import socket, sys
try:
    s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=0.25)
    s.close()
    sys.exit(0)
except OSError:
    sys.exit(1)
' "$LOCAL_PORT"; then
    READY=1
    break
  fi
  sleep 0.25
done

if [ "$READY" -ne 1 ]; then
  show_err "SSH tunnel to ${TARGET} (seat :${SEAT}) did not become ready. Run: remote-browser doctor"
  exit 1
fi

# Start isolated low-latency per-Pi audio receiver in background (0 kB extra Pi packages via ALSA aplay!)
start_audio_stream() {
  local sink_mon="remote_browser_seat_${SEAT}.monitor"
  if [ "$AUDIO_MODE" = "off" ]; then
    return
  fi
  if [ "$AUDIO_MODE" = "opus" ] && command -v opusdec >/dev/null 2>&1 && command -v aplay >/dev/null 2>&1; then
    (
      ssh "${SSH_OPTS[@]}" "$TARGET" \
        "parec -d '${sink_mon}' --format=s16le --rate=48000 --channels=2 --latency-msec=20 2>/dev/null | opusenc --quiet --raw --raw-rate 48000 --bitrate 96 - - 2>/dev/null" \
        | opusdec --quiet --rate 48000 - - 2>/dev/null \
        | aplay -q -D default -f dat -t raw --buffer-size=2048 2>/dev/null
    ) &
    AUDIO_PID=$!
    return
  fi
  if command -v pacat >/dev/null 2>&1 && command -v pactl >/dev/null 2>&1 && pactl info >/dev/null 2>&1; then
    (
      ssh "${SSH_OPTS[@]}" "$TARGET" \
        "parec -d '${sink_mon}' --format=s16le --rate=44100 --channels=2 --latency-msec=30 2>/dev/null" \
        | pacat --playback --format=s16le --rate=44100 --channels=2 --latency-msec=30 2>/dev/null
    ) &
    AUDIO_PID=$!
  elif command -v aplay >/dev/null 2>&1; then
    (
      ssh "${SSH_OPTS[@]}" "$TARGET" \
        "parec -d '${sink_mon}' --format=s16le --rate=44100 --channels=2 --latency-msec=30 2>/dev/null" \
        | aplay -q -D default -f cd -t raw --buffer-size=2048 2>/dev/null
    ) &
    AUDIO_PID=$!
  fi
}

start_audio_stream

log_step "[4/4]" "Launching Modern Chromium (seat :${SEAT}, profile=${PROFILE}, audio=${AUDIO_MODE}) — press F8 for VNC menu."
VIEWER_ARGS=(
  -AutoSelect=0
  -PreferredEncoding=Tight
  -CompressLevel="$COMPRESS_LEVEL"
  -QualityLevel="$QUALITY_LEVEL"
  -RemoteResize=1
)
if [ "$FULLSCREEN" = "1" ]; then
  VIEWER_ARGS+=(-FullScreen=1)
fi
if [ -n "$PASSWD_FILE" ] && [ -f "$PASSWD_FILE" ]; then
  VIEWER_ARGS+=(-passwd "$PASSWD_FILE")
fi

xtigervncviewer "${VIEWER_ARGS[@]}" "127.0.0.1::${LOCAL_PORT}"
"""


def render_pi_desktop_entry(launcher_path="/usr/local/bin/remote-chromium"):
    # type: (str) -> str
    return """[Desktop Entry]
Version=1.0
Type=Application
Name=Modern Chromium (Remote)
Name[ru]=Современный Chromium (Удалённый)
Name[hy]=Ժամանակակից Chromium (Հեռակա)
GenericName=Remote Modern Web Browser
GenericName[ru]=Удалённый современный веб-браузер
GenericName[hy]=Հեռակա ժամանակակից վեբ բրաուզեր
Comment=Fast modern browser streamed from a Linux host PC with isolated audio (Press F8 for VNC menu)
Comment[ru]=Быстрый современный браузер с ПК Linux с изолированным звуком (F8 — меню VNC)
Comment[hy]=Արագ ժամանակակից բրաուզեր Linux հոսթ համակարգչից՝ առանձին ձայնով (F8 — VNC մենյու)
Exec={launcher} %U
Icon=chromium-browser
Terminal=false
Categories=Network;WebBrowser;
StartupNotify=true
""".format(launcher=launcher_path)
