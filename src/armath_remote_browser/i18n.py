"""Trilingual (English default, Russian, Armenian) UI strings & desktop metadata for armath-remote-browser.

Used strictly by the desktop GUI and .desktop files; shell CLI output remains English-only.
Python 3.6+ stdlib only.
"""

import os
from typing import Dict

DEFAULT_LANG = "en"
SUPPORTED_LANGS = ("en", "ru", "hy")

LANG_BUTTON_LABELS = {
    "en": "EN · English",
    "ru": "RU · Русский",
    "hy": "HY · Հայերեն",
}

STRINGS = {
    "en": {
        "app_title": "Armath Remote Browser",
        "app_subtitle": "Modern Chromium streamed from an Ubuntu 64-bit PC to Raspberry Pis (smooth WebGL + isolated audio)",
        "status_heading": "Status & Role",
        "lbl_role": "This Machine",
        "lbl_cli": "Installed CLI",
        "lbl_setup": "Setup Status",
        "role_host": "Ubuntu 64-bit Host PC (Browser Server)",
        "role_client": "Raspberry Pi Thin Client (~585 kB)",
        "val_not_installed": "Not installed",
        "val_installed_v": "Installed (v{ver})",
        "val_outdated_v": "Installed v{old} -> v{new} available",
        "val_legacy": "Old /opt install -> v{new} available",
        "val_configured_host": "Configured ({seats} seat(s) ready)",
        "val_configured_client": "Configured (Host: {host}, Seat :{seat})",
        "val_not_configured": "Not configured yet",
        "settings_heading": "Setup Options",
        "lbl_host_seats": "Number of Pi Seats (1-8)",
        "lbl_host_passwd": "VNC Password (min 6 chars, leave blank to keep existing)",
        "lbl_client_host": "Ubuntu Host (user@host)",
        "lbl_client_fallback": "Fallback LAN IP (optional)",
        "lbl_client_seat": "Seat Number (1-8)",
        "lbl_client_profile": "Visual Quality",
        "lbl_client_audio": "Audio Mode",
        "prof_fast": "Fast 720p (smooth video)",
        "prof_crisp": "Crisp 1080p (sharp text/CAD)",
        "aud_pcm": "On (ALSA PCM — 0 kB extra)",
        "aud_opus": "Wi-Fi Compressed (Opus)",
        "aud_off": "Off (Muted)",
        "btn_setup_host": "Set Up Ubuntu Browser Host",
        "btn_setup_client": "Set Up This Raspberry Pi Client",
        "btn_launch": "Open Modern Chromium",
        "btn_doctor": "Check Health (Doctor)",
        "btn_install": "Install App & Command (v{ver})",
        "btn_update": "Update App & Command (v{ver})",
        "btn_uninstall": "Uninstall",
        "btn_refresh": "Refresh",
        "details_title": "Technical Details / Log",
        "ready_hint": "Native Chromium 78 (Pi) and legacy Chrome 77 (PC) are never modified.",
        "working": "Working... please wait.",
        "done_ok": "Done! Operation completed successfully.",
        "done_err": "Finished with an error. Open Technical Details below for info.",
        "auth_cancelled": "Cancelled — administrator password dialog was closed. Nothing was changed.",
        "err_short_passwd": "VNC password must be at least 6 characters (or leave blank if already set).",
        "confirm_host_title": "Set Up Ubuntu Browser Host?",
        "confirm_host_msg": "Install Flatpak Chromium, TigerVNC, Openbox, and isolated virtual audio seats on this PC?\nYour existing legacy Chrome and physical desktop stay untouched.",
        "confirm_uninstall_title": "Uninstall Armath Remote Browser?",
        "confirm_uninstall_msg": "Restore your original baseline and remove Armath Remote Browser?\nNative Chromium 78 and legacy Chrome 77 are never touched.",
        "btn_yes": "Continue",
        "btn_cancel": "Cancel",
    },
    "ru": {
        "app_title": "Armath Remote Browser",
        "app_subtitle": "Современный Chromium с ПК Ubuntu 64-bit на Raspberry Pi (плавный WebGL + изолированный звук)",
        "status_heading": "Состояние и роль",
        "lbl_role": "Этот компьютер",
        "lbl_cli": "Команда в системе",
        "lbl_setup": "Настройка",
        "role_host": "Хост-ПК Ubuntu 64-bit (сервер браузера)",
        "role_client": "Тонкий клиент Raspberry Pi (~585 КБ)",
        "val_not_installed": "Не установлено",
        "val_installed_v": "Установлено (v{ver})",
        "val_outdated_v": "Установлена v{old} -> доступна v{new}",
        "val_legacy": "Старая установка /opt -> доступна v{new}",
        "val_configured_host": "Настроен (мест: {seats})",
        "val_configured_client": "Настроен (Хост: {host}, Место :{seat})",
        "val_not_configured": "Ещё не настроено",
        "settings_heading": "Параметры настройки",
        "lbl_host_seats": "Количество мест Pi (1-8)",
        "lbl_host_passwd": "Пароль VNC (мин. 6 симв., пусто — оставить текущий)",
        "lbl_client_host": "Хост Ubuntu (user@host)",
        "lbl_client_fallback": "Резервный IP в сети (необязательно)",
        "lbl_client_seat": "Номер места (1-8)",
        "lbl_client_profile": "Качество видео",
        "lbl_client_audio": "Звук",
        "prof_fast": "Быстрый 720p (плавное видео)",
        "prof_crisp": "Чёткий 1080p (текст / 3D CAD)",
        "aud_pcm": "Вкл. (ALSA PCM — 0 КБ сверху)",
        "aud_opus": "Сжатый для Wi-Fi (Opus)",
        "aud_off": "Выкл. (без звука)",
        "btn_setup_host": "Настроить хост-ПК Ubuntu",
        "btn_setup_client": "Настроить этот Raspberry Pi",
        "btn_launch": "Открыть современный Chromium",
        "btn_doctor": "Проверить работу (Doctor)",
        "btn_install": "Установить программу и команду (v{ver})",
        "btn_update": "Обновить программу и команду (v{ver})",
        "btn_uninstall": "Удалить",
        "btn_refresh": "Обновить",
        "details_title": "Технические подробности / Журнал",
        "ready_hint": "Встроенный Chromium 78 (Pi) и старый Chrome 77 (ПК) никогда не изменяются.",
        "working": "Выполняется... пожалуйста, подождите.",
        "done_ok": "Готово! Операция успешно завершена.",
        "done_err": "Завершено с ошибкой. Откройте «Технические подробности» ниже.",
        "auth_cancelled": "Отменено — окно ввода пароля закрыто. Ничего не изменено.",
        "err_short_passwd": "Пароль VNC должен быть не короче 6 символов (или оставьте пустым, если уже задан).",
        "confirm_host_title": "Настроить хост-ПК Ubuntu?",
        "confirm_host_msg": "Установить Flatpak Chromium, TigerVNC, Openbox и изолированные аудио-места на этом ПК?\nСуществующий Chrome и локальный рабочий стол не затрагиваются.",
        "confirm_uninstall_title": "Удалить Armath Remote Browser?",
        "confirm_uninstall_msg": "Восстановить исходную копию и удалить Armath Remote Browser?\nВстроенные Chromium 78 и Chrome 77 не затрагиваются.",
        "btn_yes": "Продолжить",
        "btn_cancel": "Отмена",
    },
    "hy": {
        "app_title": "Armath Remote Browser",
        "app_subtitle": "Ժամանակակից Chromium՝ 64-բիթ Ubuntu համակարգչից դեպի Raspberry Pi (WebGL + առանձին ձայն)",
        "status_heading": "Վիճակ և դեր",
        "lbl_role": "Այս համակարգիչը",
        "lbl_cli": "Տեղադրված հրաման",
        "lbl_setup": "Կարգավորում",
        "role_host": "Ubuntu 64-բիթ գլխավոր համակարգիչ (Սերվեր)",
        "role_client": "Raspberry Pi թեթև հաճախորդ (~585 ԿԲ)",
        "val_not_installed": "Տեղադրված չէ",
        "val_installed_v": "Տեղադրված է (v{ver})",
        "val_outdated_v": "Տեղադրված է v{old} -> հասանելի է v{new}",
        "val_legacy": "Հին /opt տեղադրում -> հասանելի է v{new}",
        "val_configured_host": "Կարգավորված է ({seats} աշխատատեղ)",
        "val_configured_client": "Կարգավորված է (Հոսթ՝ {host}, տեղ :{seat})",
        "val_not_configured": "Դեռ կարգավորված չէ",
        "settings_heading": "Կարգավորման ընտրանքներ",
        "lbl_host_seats": "Pi աշխատատեղերի քանակը (1-8)",
        "lbl_host_passwd": "VNC գաղտնաբառ (առնվ. 6 նիշ, դատարկ՝ պահել հինը)",
        "lbl_client_host": "Ubuntu հոսթ (user@host)",
        "lbl_client_fallback": "Պահեստային LAN IP (ըստ ցանկության)",
        "lbl_client_seat": "Աշխատատեղի համարը (1-8)",
        "lbl_client_profile": "Պատկերի որակը",
        "lbl_client_audio": "Ձայնի ռեժիմը",
        "prof_fast": "Արագ 720p (սահուն վիդեո)",
        "prof_crisp": "Հստակ 1080p (տեքստ / 3D CAD)",
        "aud_pcm": "Միացված (ALSA PCM — 0 ԿԲ ավել)",
        "aud_opus": "Սեղմված Wi-Fi-ի համար (Opus)",
        "aud_off": "Անջատված (առանց ձայնի)",
        "btn_setup_host": "Կարգավորել Ubuntu գլխավոր համակարգիչը",
        "btn_setup_client": "Կարգավորել այս Raspberry Pi-ը",
        "btn_launch": "Բացել ժամանակակից Chromium-ը",
        "btn_doctor": "Ստուգել վիճակը (Doctor)",
        "btn_install": "Տեղադրել ծրագիրը և հրամանը (v{ver})",
        "btn_update": "Թարմացնել ծրագիրը և հրամանը (v{ver})",
        "btn_uninstall": "Հեռացնել",
        "btn_refresh": "Թարմացնել",
        "details_title": "Տեխնիկական մանրամասներ / Գրանցամատյան",
        "ready_hint": "Տեղադրված Chromium 78-ը (Pi) և հին Chrome 77-ը (PC) երբեք չեն փոխվում։",
        "working": "Կատարվում է... խնդրում ենք սպասել։",
        "done_ok": "Պատրաստ է։ Գործողությունը հաջողությամբ ավարտվեց։",
        "done_err": "Ավարտվեց սխալով։ Բացեք «Տեխնիկական մանրամասներ» բաժինը։",
        "auth_cancelled": "Չեղարկվեց — գաղտնաբառի պատուհանը փակվեց։ Ոչինչ չի փոխվել։",
        "err_short_passwd": "VNC գաղտնաբառը պետք է լինի առնվազն 6 նիշ (կամ թողեք դատարկ, եթե արդեն դրված է)։",
        "confirm_host_title": "Կարգավորե՞լ Ubuntu սերվերը",
        "confirm_host_msg": "Տեղադրել Flatpak Chromium, TigerVNC, Openbox և առանձին վիրտուալ ձայնային տեղեր այս համակարգչի վրա՞։\nՁեր հին Chrome-ը և էկրանը չեն խանգարվի։",
        "confirm_uninstall_title": "Հեռացնե՞լ Armath Remote Browser-ը",
        "confirm_uninstall_msg": "Վերականգնել սկզբնական վիճակը և հեռացնել Armath Remote Browser-ը՞։\nChromium 78-ը և Chrome 77-ը չեն վնասվի։",
        "btn_yes": "Շարունակել",
        "btn_cancel": "Չեղարկել",
    },
}  # type: Dict[str, Dict[str, str]]


def normalize_lang(code):
    # type: (str) -> str
    clean = (code or "").strip().lower().split("_", 1)[0].split("-", 1)[0]
    return clean if clean in SUPPORTED_LANGS else DEFAULT_LANG


def tr(lang, key, **kwargs):
    # type: (str, str, **object) -> str
    loc = normalize_lang(lang)
    table = STRINGS.get(loc, STRINGS[DEFAULT_LANG])
    text = table.get(key, STRINGS[DEFAULT_LANG].get(key, key))
    return text.format(**kwargs) if kwargs else text


def lang_pref_path(home_dir=None):
    # type: (object) -> str
    base = str(home_dir) if home_dir else os.path.expanduser("~")
    return os.path.join(base, ".config", "armath-remote-browser", "ui-lang")


def load_saved_lang(home_dir=None):
    # type: (object) -> str
    """Always defaults to English ('en') unless the user explicitly saved a language choice."""
    path = lang_pref_path(home_dir=home_dir)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return normalize_lang(fh.read().strip())
        except OSError:
            pass
    return DEFAULT_LANG


def save_lang(lang, home_dir=None):
    # type: (str, object) -> str
    code = normalize_lang(lang)
    path = lang_pref_path(home_dir=home_dir)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(code + "\n")
    except OSError:
        pass
    return code


def render_menu_desktop_entry(version, exec_cmd="/usr/local/bin/armath-remote-browser gui"):
    # type: (str, str) -> str
    """Standard FreeDesktop Applications Menu .desktop entry with English (default), Russian, and Armenian."""
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Version=1.0\n"
        "Name=Armath Remote Browser Setup\n"
        "Name[ru]=Armath Remote Browser — Настройка\n"
        "Name[hy]=Armath Remote Browser — Կարգավորում\n"
        "GenericName=Remote Modern Browser Manager\n"
        "GenericName[ru]=Менеджер удалённого современного браузера\n"
        "GenericName[hy]=Հեռակա ժամանակակից բրաուզերի կառավարիչ\n"
        "Comment=Set up Ubuntu Browser Host or Raspberry Pi Client with smooth WebGL & isolated audio (v{ver})\n"
        "Comment[ru]=Настройка хоста Ubuntu или клиента Raspberry Pi с плавным WebGL и изолированным звуком (v{ver})\n"
        "Comment[hy]=Կարգավորել Ubuntu սերվերը կամ Raspberry Pi հաճախորդը WebGL-ով և առանձին ձայնով (v{ver})\n"
        "Exec={exec_cmd}\n"
        "Icon=web-browser\n"
        "Terminal=false\n"
        "Categories=Network;System;Settings;\n"
        "StartupNotify=true\n"
    ).format(ver=version, exec_cmd=exec_cmd)
