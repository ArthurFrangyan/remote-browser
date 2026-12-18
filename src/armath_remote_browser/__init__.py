"""Armath Remote Modern Browser Suite — Smooth WebGL Visuals & Isolated Audio for Raspberry Pi."""

import os


def _read_version():
    # type: () -> str
    here = os.path.dirname(os.path.realpath(__file__))
    for rel in (os.path.join("..", "..", "VERSION"), "VERSION"):
        path = os.path.join(here, rel)
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as fh:
                ver = fh.read().strip()
                if ver:
                    return ver
    return "0.1.0"


__version__ = _read_version()
