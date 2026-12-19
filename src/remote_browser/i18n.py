"""Trilingual (English default, Russian, Armenian) UI strings & desktop metadata for remote-browser.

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
        "app_title": "Remote Browser",
        "app_subtitle": "Run modern Chromium on a Linux PC and stream it (with sound) to older Raspberry Pis",
        "role_heading": "Choose This Computer's Role",
        "role_tab_host": "1. Browser Host (Ubuntu / Linux PC)",
        "role_tab_client": "2. Client (Raspberry Pi)",
        "guide_heading": "What To Do",
        "guide_host_before": "Step 1 of 2 — Set up this PC as the Browser Host:\nChoose how many Raspberry Pis will use it at once, create any 6+ character password below, and click the blue button. Afterward, this window will show the exact address to enter on each Raspberry Pi.",
        "guide_host_ready": "This PC is ready as a Browser Host ({seats} seat(s) active).\nStep 2 — On each Raspberry Pi, open Remote Browser and enter:\n  Host Address:  {host_addr}\n  Backup IP:     {lan_ip}\n  Seat Number:   1 (use 2 for a second Pi, etc.)",
        "guide_client_before": "Step 2 of 2 — Connect this Raspberry Pi to your Host PC:\nFirst finish Step 1 on your Ubuntu PC, then enter the Host Address shown on that PC below and click the blue button. A 'Modern Chromium (Remote)' icon will appear on your Desktop.",
        "guide_client_ready": "This Raspberry Pi is connected to {host} (Seat :{seat}).\nClick 'Open Modern Chromium' below or double-click 'Modern Chromium (Remote)' on your Desktop anytime.",
        "status_heading": "Current Status",
        "lbl_role": "This Machine",
        "lbl_cli": "App & Command",
        "lbl_setup": "Setup Status",
        "role_host": "Ubuntu / Linux 64-bit Host PC (Browser Server)",
        "role_client": "Raspberry Pi Thin Client (~585 kB)",
        "val_not_installed": "Running portable (not installed yet)",
        "val_installed_v": "Installed (v{ver})",
        "val_installed_deb": "Installed via system package (v{ver})",
        "val_outdated_v": "Installed v{old} -> v{new} available",
        "val_legacy": "Old /opt install -> v{new} available",
        "val_configured_host": "Ready ({seats} seat(s) active)",
        "val_configured_client": "Connected (Host: {host}, Seat :{seat})",
        "val_not_configured": "Not set up yet",
        "settings_heading": "Setup Options",
        "lbl_host_seats": "How many Raspberry Pis (1-8)",
        "hint_host_seats": "Each Pi gets its own private browser window and silent audio channel. Start with 1.",
        "lbl_host_passwd": "Connection Password (min 6 chars)",
        "hint_host_passwd": "Make up any password (6+ letters/numbers). Leave blank if you already set one earlier.",
        "lbl_client_host": "Host PC Address (user@hostname.local)",
        "hint_client_host": "Shown on the Host PC after Step 1 (example: alex@ubuntu-pc.local).",
        "lbl_client_fallback": "Backup LAN IP (optional)",
        "hint_client_fallback": "Only needed if .local names do not work on your router (example: 192.168.1.52).",
        "lbl_client_seat": "Pi Seat Number (1-8)",
        "hint_client_seat": "Use 1 for the first Pi, 2 for the second Pi, so each Pi has its own tabs and sound.",
        "lbl_client_profile": "Picture Quality",
        "lbl_client_audio": "Audio Mode",
        "prof_fast": "Fast 720p (smooth video)",
        "prof_crisp": "Crisp 1080p (sharp text/CAD)",
        "aud_pcm": "On (ALSA PCM — 0 kB extra)",
        "aud_opus": "Wi-Fi Compressed (Opus)",
        "aud_off": "Off (Muted)",
        "btn_setup_host": "Set Up This PC as Browser Host",
        "btn_update_host": "Update Host Settings / Re-apply",
        "btn_setup_client": "Connect & Set Up This Raspberry Pi",
        "btn_update_client": "Save Client Settings / Re-connect",
        "btn_launch": "Open Modern Chromium",
        "btn_doctor": "Check Health (Doctor)",
        "btn_install": "Install to Applications Menu (v{ver})",
        "btn_update": "Update Installed App (v{ver})",
        "btn_uninstall": "Uninstall",
        "btn_refresh": "Refresh",
        "more_options": "More options (Health check, Re-apply, Menu install, Uninstall)",
        "more_options_closed": "▸ More options (Health check, Re-apply, Uninstall)",
        "more_options_open": "▾ More options",
        "details_title": "Technical Details / Log",
        "ready_hint": "Safe: existing native Chromium 78 (Pi) and legacy Chrome 77 (PC) are never modified.",
        "working": "Working... this may take a few minutes on first setup.",
        "done_ok": "Done! Operation completed successfully.",
        "done_err": "Finished with an error. Open Technical Details below for info.",
        "auth_cancelled": "Cancelled — administrator password dialog was closed. Nothing was changed.",
        "err_short_passwd": "Please enter a password of at least 6 characters (or leave blank if already set).",
        "confirm_host_title": "Set Up This PC as Browser Host?",
        "confirm_host_msg": "Install Flatpak Chromium, TigerVNC, Openbox, and isolated virtual audio seats on this PC?\nYour existing legacy Chrome and physical desktop stay untouched.",
        "confirm_uninstall_title": "Uninstall Remote Browser?",
        "confirm_uninstall_msg": "Restore your original baseline and remove Remote Browser?\nNative Chromium 78 and legacy Chrome 77 are never touched.",
        "btn_yes": "Continue",
        "btn_cancel": "Cancel",
    },
    "ru": {
        "app_title": "Remote Browser",
        "app_subtitle": "Запускает современный Chromium на ПК Linux и передаёт экран и звук на старые Raspberry Pi",
        "role_heading": "Выберите роль этого компьютера",
        "role_tab_host": "1. Хост-ПК (Ubuntu / Linux)",
        "role_tab_client": "2. Клиент (Raspberry Pi)",
        "guide_heading": "Что делать",
        "guide_host_before": "Шаг 1 из 2 — Настройте этот ПК как хост-сервер браузера:\nВыберите, сколько Raspberry Pi подключатся одновременно, придумайте пароль (от 6 символов) и нажмите синюю кнопку. После этого здесь появится адрес, который нужно ввести на Raspberry Pi.",
        "guide_host_ready": "Этот ПК готов работать как сервер браузера (мест: {seats}).\nШаг 2 — На каждом Raspberry Pi откройте Remote Browser и введите:\n  Адрес хоста:   {host_addr}\n  Резервный IP:  {lan_ip}\n  Номер места:   1 (для второго Pi укажите 2 и т.д.)",
        "guide_client_before": "Шаг 2 из 2 — Подключите этот Raspberry Pi к хост-ПК:\nСначала выполните Шаг 1 на ПК Ubuntu, затем введите показанный там «Адрес хоста» ниже и нажмите синюю кнопку. На рабочем столе появится ярлык «Современный Chromium».",
        "guide_client_ready": "Этот Raspberry Pi подключён к {host} (Место :{seat}).\nНажмите «Открыть современный Chromium» ниже или используйте ярлык на рабочем столе.",
        "status_heading": "Текущее состояние",
        "lbl_role": "Этот компьютер",
        "lbl_cli": "Программа и команда",
        "lbl_setup": "Настройка",
        "role_host": "Хост-ПК Ubuntu / Linux 64-bit (сервер браузера)",
        "role_client": "Тонкий клиент Raspberry Pi (~585 КБ)",
        "val_not_installed": "Переносной запуск (не установлено)",
        "val_installed_v": "Установлено (v{ver})",
        "val_installed_deb": "Установлено системным пакетом (v{ver})",
        "val_outdated_v": "Установлена v{old} -> доступна v{new}",
        "val_legacy": "Старая установка /opt -> доступна v{new}",
        "val_configured_host": "Готов (активных мест: {seats})",
        "val_configured_client": "Подключён (Хост: {host}, Место :{seat})",
        "val_not_configured": "Ещё не настроено",
        "settings_heading": "Параметры настройки",
        "lbl_host_seats": "Сколько Raspberry Pi (1-8)",
        "hint_host_seats": "Каждый Pi получает своё отдельное окно браузера и звук. Начните с 1.",
        "lbl_host_passwd": "Пароль подключения (мин. 6 симв.)",
        "hint_host_passwd": "Придумайте любой пароль (6+ букв/цифр). Оставьте пустым, если уже задан ранее.",
        "lbl_client_host": "Адрес хост-ПК (user@hostname.local)",
        "hint_client_host": "Показывается на хост-ПК после Шага 1 (пример: alex@ubuntu-pc.local).",
        "lbl_client_fallback": "Резервный IP в сети (необязательно)",
        "hint_client_fallback": "Нужен только если имена .local не работают в вашем роутере (пример: 192.168.1.52).",
        "lbl_client_seat": "Номер места Pi (1-8)",
        "hint_client_seat": "Укажите 1 для первого Pi, 2 для второго Pi, чтобы вкладки и звук не смешивались.",
        "lbl_client_profile": "Качество видео",
        "lbl_client_audio": "Звук",
        "prof_fast": "Быстрый 720p (плавное видео)",
        "prof_crisp": "Чёткий 1080p (текст / 3D CAD)",
        "aud_pcm": "Вкл. (ALSA PCM — 0 КБ сверху)",
        "aud_opus": "Сжатый для Wi-Fi (Opus)",
        "aud_off": "Выкл. (без звука)",
        "btn_setup_host": "Настроить этот ПК как хост браузера",
        "btn_update_host": "Обновить настройки хоста",
        "btn_setup_client": "Подключить и настроить этот Raspberry Pi",
        "btn_update_client": "Сохранить настройки и переподключить",
        "btn_launch": "Открыть современный Chromium",
        "btn_doctor": "Проверить работу (Doctor)",
        "btn_install": "Установить в меню приложений (v{ver})",
        "btn_update": "Обновить установленную программу (v{ver})",
        "btn_uninstall": "Удалить",
        "btn_refresh": "Обновить",
        "more_options": "Дополнительно (Проверка, Повторная настройка, Меню, Удаление)",
        "more_options_closed": "▸ Дополнительно (Проверка, Повторная настройка, Удаление)",
        "more_options_open": "▾ Дополнительно",
        "details_title": "Технические подробности / Журнал",
        "ready_hint": "Безопасно: встроенный Chromium 78 (Pi) и старый Chrome 77 (ПК) никогда не изменяются.",
        "working": "Выполняется... при первой настройке это может занять несколько минут.",
        "done_ok": "Готово! Операция успешно завершена.",
        "done_err": "Завершено с ошибкой. Откройте «Технические подробности» ниже.",
        "auth_cancelled": "Отменено — окно ввода пароля закрыто. Ничего не изменено.",
        "err_short_passwd": "Введите пароль не короче 6 символов (или оставьте пустым, если уже задан).",
        "confirm_host_title": "Настроить этот ПК как хост браузера?",
        "confirm_host_msg": "Установить Flatpak Chromium, TigerVNC, Openbox и изолированные аудио-места на этом ПК?\nСуществующий Chrome и локальный рабочий стол не затрагиваются.",
        "confirm_uninstall_title": "Удалить Remote Browser?",
        "confirm_uninstall_msg": "Восстановить исходную копию и удалить Remote Browser?\nВстроенные Chromium 78 и Chrome 77 не затрагиваются.",
        "btn_yes": "Продолжить",
        "btn_cancel": "Отмена",
    },
    "hy": {
        "app_title": "Remote Browser",
        "app_subtitle": "Գործարկում է ժամանակակից Chromium Linux համակարգչում և փոխանցում էկրանն ու ձայնը Raspberry Pi-ին",
        "role_heading": "Ընտրեք այս համակարգչի դերը",
        "role_tab_host": "1. Սերվեր-Հոսթ (Ubuntu / Linux PC)",
        "role_tab_client": "2. Հաճախորդ (Raspberry Pi)",
        "guide_heading": "Ինչ անել",
        "guide_host_before": "Քայլ 1 / 2 — Կարգավորեք այս համակարգիչը որպես բրաուզերի սերվեր.\nԸնտրեք քանի Raspberry Pi է միանալու միաժամանակ, մտածեք գաղտնաբառ (առնվ. 6 նիշ) և սեղմեք կապույտ կոճակը։ Ավարտից հետո այստեղ կերևա հասցեն՝ Raspberry Pi-ում մուտքագրելու համար։",
        "guide_host_ready": "Այս համակարգիչը պատրաստ է որպես սերվեր (ակտիվ տեղեր՝ {seats})։\nՔայլ 2 — Յուրաքանչյուր Raspberry Pi-ում բացեք Remote Browser-ը և մուտքագրեք.\n  Հոսթի հասցե․     {host_addr}\n  Պահեստային IP․   {lan_ip}\n  Տեղի համար․      1 (երկրորդ Pi-ի համար՝ 2 և այլն)",
        "guide_client_before": "Քայլ 2 / 2 — Միացրեք այս Raspberry Pi-ը ձեր Հոսթ համակարգչին.\nՆախ ավարտեք Քայլ 1-ը Ubuntu համակարգչի վրա, ապա ներքևում մուտքագրեք այնտեղ ցուցադրված «Հոսթի հասցեն» և սեղմեք կապույտ կոճակը։ Էկրանին կավելանա «Ժամանակակից Chromium» պիտակը։",
        "guide_client_ready": "Այս Raspberry Pi-ը միացված է {host}-ին (Տեղ :{seat})։\nՍեղմեք «Բացել ժամանակակից Chromium-ը» կամ օգտագործեք աշխատասեղանի պիտակը։",
        "status_heading": "Ընթացիկ վիճակ",
        "lbl_role": "Այս համակարգիչը",
        "lbl_cli": "Ծրագիր և հրաման",
        "lbl_setup": "Կարգավորում",
        "role_host": "Ubuntu / Linux 64-բիթ գլխավոր համակարգիչ (Սերվեր)",
        "role_client": "Raspberry Pi թեթև հաճախորդ (~585 ԿԲ)",
        "val_not_installed": "Շարժական գործարկում (դեռ տեղադրված չէ)",
        "val_installed_v": "Տեղադրված է (v{ver})",
        "val_installed_deb": "Տեղադրված է համակարգային փաթեթով (v{ver})",
        "val_outdated_v": "Տեղադրված է v{old} -> հասանելի է v{new}",
        "val_legacy": "Հին /opt տեղադրում -> հասանելի է v{new}",
        "val_configured_host": "Պատրաստ է ({seats} աշխատատեղ)",
        "val_configured_client": "Միացված է (Հոսթ՝ {host}, տեղ :{seat})",
        "val_not_configured": "Դեռ կարգավորված չէ",
        "settings_heading": "Կարգավորման ընտրանքներ",
        "lbl_host_seats": "Քանի Raspberry Pi (1-8)",
        "hint_host_seats": "Յուրաքանչյուր Pi ստանում է իր առանձին բրաուզերն ու ձայնը։ Սկսեք 1-ից։",
        "lbl_host_passwd": "Միացման գաղտնաբառ (առնվ. 6 նիշ)",
        "hint_host_passwd": "Մտածեք ցանկացած գաղտնաբառ (6+ տառ/թիվ)։ Թողեք դատարկ, եթե արդեն դրված է։",
        "lbl_client_host": "Հոսթի հասցե (user@hostname.local)",
        "hint_client_host": "Ցուցադրվում է Հոսթ համակարգչի վրա Քայլ 1-ից հետո (օրինակ՝ alex@ubuntu-pc.local)։",
        "lbl_client_fallback": "Պահեստային LAN IP (ըստ ցանկության)",
        "hint_client_fallback": "Պետք է միայն եթե .local անունները չեն աշխատում ցանցում (օրինակ՝ 192.168.1.52)։",
        "lbl_client_seat": "Pi տեղի համարը (1-8)",
        "hint_client_seat": "Առաջին Pi-ի համար գրեք 1, երկրորդի համար՝ 2, որպեսզի էջերն ու ձայնը չխառնվեն։",
        "lbl_client_profile": "Պատկերի որակը",
        "lbl_client_audio": "Ձայնի ռեժիմը",
        "prof_fast": "Արագ 720p (սահուն վիդեո)",
        "prof_crisp": "Հստակ 1080p (տեքստ / 3D CAD)",
        "aud_pcm": "Միացված (ALSA PCM — 0 ԿԲ ավել)",
        "aud_opus": "Սեղմված Wi-Fi-ի համար (Opus)",
        "aud_off": "Անջատված (առանց ձայնի)",
        "btn_setup_host": "Կարգավորել այս համակարգիչը որպես սերվեր",
        "btn_update_host": "Թարմացնել սերվերի կարգավորումները",
        "btn_setup_client": "Միացնել և կարգավորել այս Raspberry Pi-ը",
        "btn_update_client": "Պահպանել և կրկին միացնել",
        "btn_launch": "Բացել ժամանակակից Chromium-ը",
        "btn_doctor": "Ստուգել վիճակը (Doctor)",
        "btn_install": "Տեղադրել ծրագրերի մենյուում (v{ver})",
        "btn_update": "Թարմացնել տեղադրված ծրագիրը (v{ver})",
        "btn_uninstall": "Հեռացնել",
        "btn_refresh": "Թարմացնել",
        "more_options": "Լրացուցիչ (Ստուգում, Կրկին կարգավորում, Մենյու, Հեռացում)",
        "more_options_closed": "▸ Լրացուցիչ (Ստուգում, Կրկին կարգավորում, Հեռացում)",
        "more_options_open": "▾ Լրացուցիչ",
        "details_title": "Տեխնիկական մանրամասներ / Գրանցամատյան",
        "ready_hint": "Անվտանգ է․ տեղադրված Chromium 78-ը (Pi) և հին Chrome 77-ը (PC) երբեք չեն փոխվում։",
        "working": "Կատարվում է... առաջին տեղադրումը կարող է տևել մի քանի րոպե։",
        "done_ok": "Պատրաստ է։ Գործողությունը հաջողությամբ ավարտվեց։",
        "done_err": "Ավարտվեց սխալով։ Բացեք «Տեխնիկական մանրամասներ» բաժինը։",
        "auth_cancelled": "Չեղարկվեց — գաղտնաբառի պատուհանը փակվեց։ Ոչինչ չի փոխվել։",
        "err_short_passwd": "Մուտքագրեք առնվազն 6 նիշանոց գաղտնաբառ (կամ թողեք դատարկ, եթե արդեն դրված է)։",
        "confirm_host_title": "Կարգավորե՞լ այս համակարգիչը որպես սերվեր",
        "confirm_host_msg": "Տեղադրել Flatpak Chromium, TigerVNC, Openbox և առանձին վիրտուալ ձայնային տեղեր այս համակարգչի վրա՞։\nՁեր հին Chrome-ը և էկրանը չեն խանգարվի։",
        "confirm_uninstall_title": "Հեռացնե՞լ Remote Browser-ը",
        "confirm_uninstall_msg": "Վերականգնել սկզբնական վիճակը և հեռացնել Remote Browser-ը՞։\nChromium 78-ը և Chrome 77-ը չեն վնասվի։",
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
    return os.path.join(base, ".config", "remote-browser", "ui-lang")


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


def render_menu_desktop_entry(version, exec_cmd="/usr/local/bin/remote-browser gui"):
    # type: (str, str) -> str
    """Standard FreeDesktop Applications Menu .desktop entry with English (default), Russian, and Armenian."""
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Version=1.0\n"
        "Name=Remote Browser Setup\n"
        "Name[ru]=Remote Browser — Настройка\n"
        "Name[hy]=Remote Browser — Կարգավորում\n"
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
