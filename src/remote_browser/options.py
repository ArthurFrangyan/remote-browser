"""Declarative Host installation option registry (single source of truth for CLI, menu, and GUI).

Design rules:
- Every browser strategy carries an explicit tier: 'default', 'recommended', or 'not_recommended',
  plus an OS-aware evaluator so the architecture stays resilient across EOL Ubuntu 18.04 and newer distros.
- Right now ONLY the default browser strategy ('flatpak-chromium') is enabled (`enabled=True`).
  Because only 1 browser option is enabled, `should_show_browser_picker()` returns False and the GUI
  hides the browser selector automatically (zero UI clutter). Enabling a second strategy in this
  catalog automatically reveals it in both the GUI and the terminal Advanced Options menu.
- Host setup checkboxes (autostart, host audio streaming, menu shortcut, host desktop shortcut,
  Flatpak browser update) are defined once here and generate CLI flags, GUI checkboxes, and
  interactive terminal Advanced Options toggles from the exact same spec.
- Pure Python 3.6+ stdlib only.
"""

from typing import Dict, List, Optional, Tuple

TIER_DEFAULT = "default"
TIER_RECOMMENDED = "recommended"
TIER_NOT_RECOMMENDED = "not_recommended"
VALID_TIERS = (TIER_DEFAULT, TIER_RECOMMENDED, TIER_NOT_RECOMMENDED)

TIER_BADGES = {
    TIER_DEFAULT: "Default",
    TIER_RECOMMENDED: "Recommended",
    TIER_NOT_RECOMMENDED: "Not recommended",
}

# Canonical browser strategy registry.
# Only `enabled=True` entries are selectable right now; planned entries stay in the schema so
# CLI architecture, `--json` inspection, and future expansion require zero breaking changes.
BROWSER_OPTIONS = (
    {
        "id": "flatpak-chromium",
        "aliases": ("chromium", "default"),
        "app_id": "org.chromium.Chromium",
        "provider": "flatpak",
        "tier": TIER_DEFAULT,
        "enabled": True,
        "label": "Flatpak Chromium (open-source, isolated)",
        "description": "Installs modern open-source Chromium side-by-side via Flatpak without touching existing browsers.",
        "warning": "",
        "i18n_label": "browser_flatpak_chromium",
        "i18n_hint": "browser_flatpak_chromium_hint",
    },
    {
        "id": "system-existing",
        "aliases": ("existing", "reuse"),
        "app_id": "",
        "provider": "system",
        "tier": TIER_RECOMMENDED,
        "enabled": False,
        "label": "Reuse existing system browser (planned)",
        "description": "Reuses an up-to-date Chromium/Chrome already installed on the Host PC with 0 MB extra download.",
        "warning": "Older pre-installed browsers (e.g. Chrome 77 on Ubuntu 18.04) lack modern WebGL/JS support.",
        "i18n_label": "browser_system_existing",
        "i18n_hint": "browser_system_existing_hint",
    },
    {
        "id": "update-existing",
        "aliases": ("upgrade-existing",),
        "app_id": "",
        "provider": "system-upgrade",
        "tier": TIER_NOT_RECOMMENDED,
        "enabled": False,
        "label": "Upgrade existing system browser (planned)",
        "description": "Upgrades the Host PC's existing .deb browser in place before streaming it.",
        "warning": "Modifies the Host PC's existing browser and can break older OS installations.",
        "i18n_label": "browser_update_existing",
        "i18n_hint": "browser_update_existing_hint",
    },
    {
        "id": "flatpak-chrome",
        "aliases": ("chrome",),
        "app_id": "com.google.Chrome",
        "provider": "flatpak",
        "tier": TIER_NOT_RECOMMENDED,
        "enabled": False,
        "label": "Flatpak Google Chrome (proprietary, planned)",
        "description": "Installs proprietary Google Chrome via Flatpak instead of open-source Chromium.",
        "warning": "Proprietary build; open-source Flatpak Chromium is preferred.",
        "i18n_label": "browser_flatpak_chrome",
        "i18n_hint": "browser_flatpak_chrome_hint",
    },
)  # type: Tuple[Dict[str, object], ...]

# Declarative Host setup checkboxes shared across CLI flags, terminal Advanced Options, and GUI.
HOST_TOGGLE_OPTIONS = (
    {
        "key": "autostart",
        "default": True,
        "tier": TIER_DEFAULT,
        "enabled": True,
        "flag_on": "--autostart",
        "flag_off": "--no-autostart",
        "label": "Auto-start seats on boot",
        "description": "Enable systemd linger & seat units so Pi browsers start automatically after PC reboot.",
        "i18n_label": "opt_autostart",
        "i18n_hint": "opt_autostart_hint",
    },
    {
        "key": "host_audio",
        "default": True,
        "tier": TIER_DEFAULT,
        "enabled": True,
        "flag_on": "--host-audio",
        "flag_off": "--no-host-audio",
        "label": "Stream browser audio to Pis (silent on Host PC)",
        "description": "Create silent virtual audio sinks so sound plays on each Pi and never on the Host PC speakers.",
        "i18n_label": "opt_host_audio",
        "i18n_hint": "opt_host_audio_hint",
    },
    {
        "key": "menu_shortcut",
        "default": True,
        "tier": TIER_DEFAULT,
        "enabled": True,
        "flag_on": "--menu-shortcut",
        "flag_off": "--no-menu-shortcut",
        "label": "Show browser in Host Applications Menu",
        "description": "Link Flatpak Chromium into Ubuntu's app menu immediately without logging out.",
        "i18n_label": "opt_menu_shortcut",
        "i18n_hint": "opt_menu_shortcut_hint",
    },
    {
        "key": "desktop_shortcut",
        "default": False,
        "tier": TIER_RECOMMENDED,
        "enabled": True,
        "flag_on": "--desktop-shortcut",
        "flag_off": "--no-desktop-shortcut",
        "label": "Add browser icon to Host Desktop",
        "description": "Also create a trusted clickable Flatpak Chromium shortcut on the Host PC's ~/Desktop.",
        "i18n_label": "opt_desktop_shortcut",
        "i18n_hint": "opt_desktop_shortcut_hint",
    },
    {
        "key": "update_browser",
        "default": False,
        "tier": TIER_RECOMMENDED,
        "enabled": True,
        "flag_on": "--update-browser",
        "flag_off": "--no-update-browser",
        "label": "Update Flatpak browser if already installed",
        "description": "Run `flatpak update` on re-install instead of keeping the installed Flatpak version as-is.",
        "i18n_label": "opt_update_browser",
        "i18n_hint": "opt_update_browser_hint",
    },
)  # type: Tuple[Dict[str, object], ...]

GEOMETRY_PRESETS = ("1280x720", "1366x768", "1600x900", "1920x1080")


def _is_eol_ubuntu(os_rel):
    # type: (Optional[Dict[str, str]]) -> bool
    if not os_rel:
        return False
    if str(os_rel.get("ID", "")).lower() != "ubuntu":
        return False
    ver = str(os_rel.get("VERSION_ID", ""))
    try:
        return int(ver.split(".", 1)[0]) < 20
    except ValueError:
        return False


def evaluate_browser_options(os_rel=None, catalog=None):
    # type: (Optional[Dict[str, str]], Optional[Tuple[Dict[str, object], ...]]) -> List[Dict[str, object]]
    """Return a copy of the browser catalog with OS-aware effective tiers."""
    source = BROWSER_OPTIONS if catalog is None else catalog
    eol = _is_eol_ubuntu(os_rel)
    items = []  # type: List[Dict[str, object]]
    for raw in source:
        entry = dict(raw)
        opt_id = str(entry["id"])
        tier = str(entry["tier"])
        if opt_id == "system-existing":
            tier = TIER_NOT_RECOMMENDED if eol else TIER_RECOMMENDED
        elif opt_id == "update-existing":
            tier = TIER_NOT_RECOMMENDED if eol else TIER_RECOMMENDED
        entry["effective_tier"] = tier
        entry["tier_badge"] = TIER_BADGES.get(tier, tier)
        items.append(entry)
    return items


def enabled_browser_options(os_rel=None, catalog=None):
    # type: (Optional[Dict[str, str]], Optional[Tuple[Dict[str, object], ...]]) -> List[Dict[str, object]]
    """Return only currently enabled browser options."""
    return [opt for opt in evaluate_browser_options(os_rel=os_rel, catalog=catalog) if bool(opt.get("enabled"))]


def should_show_browser_picker(os_rel=None, catalog=None):
    # type: (Optional[Dict[str, str]], Optional[Tuple[Dict[str, object], ...]]) -> bool
    """GUI/menu visibility rule: hide single-choice pickers until 2+ browser options are enabled."""
    return len(enabled_browser_options(os_rel=os_rel, catalog=catalog)) >= 2


def default_browser_id(catalog=None):
    # type: (Optional[Tuple[Dict[str, object], ...]]) -> str
    enabled = enabled_browser_options(catalog=catalog)
    for opt in enabled:
        if opt.get("tier") == TIER_DEFAULT:
            return str(opt["id"])
    return str(enabled[0]["id"]) if enabled else "flatpak-chromium"


def resolve_browser_option(raw_value, os_rel=None, catalog=None, allow_disabled=False):
    # type: (str, Optional[Dict[str, str]], Optional[Tuple[Dict[str, object], ...]], bool) -> Tuple[Optional[Dict[str, object]], str]
    """Resolve canonical ID or alias to a browser option dict, returning (option, error_msg)."""
    needle = (raw_value or "").strip().lower() or default_browser_id(catalog=catalog)
    items = evaluate_browser_options(os_rel=os_rel, catalog=catalog)
    match = None  # type: Optional[Dict[str, object]]
    for opt in items:
        aliases = tuple(str(a).lower() for a in opt.get("aliases", ()))  # type: ignore
        if needle == str(opt["id"]).lower() or needle in aliases:
            match = opt
            break
    if match is None:
        enabled_ids = ", ".join(str(o["id"]) for o in items if o.get("enabled"))
        return None, "Unknown browser option '{}'. Active option(s): {}.".format(raw_value, enabled_ids)
    if not match.get("enabled") and not allow_disabled:
        enabled_ids = ", ".join(str(o["id"]) for o in items if o.get("enabled"))
        return (
            None,
            "Browser option '{}' ({}) is not enabled in this release yet. Active option(s): {}.".format(
                match["id"], match["tier_badge"], enabled_ids
            ),
        )
    return match, ""


def default_host_options():
    # type: () -> Dict[str, object]
    """Return a fresh dict of default Host setup options (including all 5 toggle checkboxes)."""
    opts = {
        "browser": default_browser_id(),
        "seats": 1,
        "geometry": "1280x720",
    }  # type: Dict[str, object]
    for item in HOST_TOGGLE_OPTIONS:
        opts[str(item["key"])] = bool(item["default"])
    return opts


def host_options_from_meta(meta):
    # type: (Optional[Dict[str, object]]) -> Dict[str, object]
    """Hydrate Host options from a saved host.json dict, filling missing keys from defaults."""
    opts = default_host_options()
    if not isinstance(meta, dict):
        return opts
    raw_browser = str(meta.get("browser", "") or "")
    if raw_browser:
        resolved, _ = resolve_browser_option(raw_browser)
        if resolved is not None:
            opts["browser"] = str(resolved["id"])
    seats = meta.get("seats")
    if isinstance(seats, list) and seats:
        opts["seats"] = max(1, min(8, len(seats)))
    elif isinstance(seats, int) and 1 <= seats <= 8:
        opts["seats"] = seats
    geom = str(meta.get("geometry", "") or "").strip()
    if geom:
        opts["geometry"] = geom
    saved_toggles = meta.get("options") if isinstance(meta.get("options"), dict) else {}
    for item in HOST_TOGGLE_OPTIONS:
        key = str(item["key"])
        if key in saved_toggles:
            opts[key] = bool(saved_toggles[key])
        elif key in meta:
            opts[key] = bool(meta[key])
    return opts


def host_options_to_cli_flags(opts):
    # type: (Dict[str, object]) -> List[str]
    """Serialize a Host options dict into explicit scriptable `remote-browser host install` flags."""
    defaults = default_host_options()
    flags = [
        "--browser",
        str(opts.get("browser", defaults["browser"])),
        "--seats",
        str(int(opts.get("seats", defaults["seats"]))),  # type: ignore
        "--geometry",
        str(opts.get("geometry", defaults["geometry"])),
    ]
    for item in HOST_TOGGLE_OPTIONS:
        key = str(item["key"])
        val = bool(opts.get(key, item["default"]))
        flags.append(str(item["flag_on"] if val else item["flag_off"]))
    return flags


def describe_host_options(os_rel=None, catalog=None):
    # type: (Optional[Dict[str, str]], Optional[Tuple[Dict[str, object], ...]]) -> Dict[str, object]
    """Return full machine-readable Host option catalog for `remote-browser host options [--json]`."""
    browsers = evaluate_browser_options(os_rel=os_rel, catalog=catalog)
    enabled_b = [b for b in browsers if bool(b.get("enabled"))]
    toggles = [dict(t) for t in HOST_TOGGLE_OPTIONS]
    return {
        "default_browser": default_browser_id(catalog=catalog),
        "enabled_browser_count": len(enabled_b),
        "show_browser_picker_in_gui": len(enabled_b) >= 2,
        "tiers": list(VALID_TIERS),
        "browser_options": browsers,
        "toggle_options": toggles,
        "geometry_presets": list(GEOMETRY_PRESETS),
        "defaults": default_host_options(),
    }
