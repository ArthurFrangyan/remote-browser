#!/usr/bin/env bash
set -euo pipefail

if [ "${EUID:-$(id -u)}" -ne 0 ]; then
  echo "Please run with sudo: sudo ./install.sh" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="/opt/armath-remote-browser"
BIN_LINK="/usr/local/bin/armath-remote-browser"

mkdir -p "$INSTALL_DIR"
rm -rf "$INSTALL_DIR/src"
cp -a "$SCRIPT_DIR/VERSION" "$SCRIPT_DIR/armath-remote-browser" "$SCRIPT_DIR/README.md" "$SCRIPT_DIR/CHANGELOG.md" "$INSTALL_DIR/"
cp -a "$SCRIPT_DIR/src" "$INSTALL_DIR/src"
chmod 755 "$INSTALL_DIR/armath-remote-browser"
ln -sf "$INSTALL_DIR/armath-remote-browser" "$BIN_LINK"

if [ -d "/etc/bash_completion.d" ]; then
  "$BIN_LINK" completion bash > /etc/bash_completion.d/armath-remote-browser || true
fi

echo "Installed armath-remote-browser ($(cat "$INSTALL_DIR/VERSION")) to $BIN_LINK"
echo "Interactive terminal menu: armath-remote-browser"
echo "Host PC (Ubuntu 64-bit): sudo armath-remote-browser host install"
echo "Thin Client (Raspberry Pi): armath-remote-browser client install --host armath@armath-pc.local --fallback-ip 192.168.1.52"
