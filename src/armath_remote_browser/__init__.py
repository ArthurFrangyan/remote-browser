"""Armath Remote Modern Browser Suite — Smooth WebGL Visuals & Isolated Audio for Raspberry Pi."""

import os

# Injected by the single-file release loaders (scripts/build.py); None when running from source.
BUNDLE_PATH = globals().get("__bundle_path__")  # type: ignore
BUNDLE_BUILD = globals().get("__bundle_build__")  # type: ignore
BUNDLE_CLI_BYTES = globals().get("__bundle_cli_bytes__")  # type: ignore


def _read_version():
    # type: () -> str
    bundled = globals().get("__bundle_version__")
    if bundled:
        return str(bundled)
    here = os.path.dirname(os.path.realpath(__file__))
    for rel in (os.path.join("..", "..", "VERSION"), "VERSION"):
        path = os.path.join(here, rel)
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as fh:
                ver = fh.read().strip()
                if ver:
                    return ver
    return "0.0.0"


__version__ = _read_version()
