"""Capture-once immutable baseline backup & non-destructive restore for remote-browser (Python 3.6+)."""

import datetime
import hashlib
import json
import os
import shutil
from typing import Dict, List, Optional, Tuple


def _sha256_file(path):
    # type: (str) -> str
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _utc_stamp():
    # type: () -> str
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")


def has_sealed_baseline(baseline_dir):
    # type: (str) -> bool
    mpath = os.path.join(baseline_dir, "manifest.json")
    if not os.path.isfile(mpath):
        return False
    try:
        with open(mpath, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return bool(data.get("sealed"))
    except (OSError, ValueError):
        return False


def capture_once_baseline(baseline_dir, tracked_paths, owner_fn=None):
    # type: (str, List[Tuple[str, str]], Optional[object]) -> Tuple[bool, str]
    """Capture original pre-install files ONCE and seal; repeat installs NEVER overwrite or delete it!"""
    if has_sealed_baseline(baseline_dir):
        return False, "Kept existing sealed pre-install baseline at {} (never overwritten on re-install).".format(
            baseline_dir
        )

    files_dir = os.path.join(baseline_dir, "files")
    os.makedirs(files_dir, exist_ok=True)
    if callable(owner_fn):
        owner_fn(baseline_dir)
        owner_fn(files_dir)

    records = []  # type: List[Dict[str, object]]
    for key_name, full_path in tracked_paths:
        rec = {
            "key": key_name,
            "path": full_path,
            "existed": False,
            "is_symlink": False,
            "symlink_target": "",
            "sha256": "",
            "backup_file": "",
        }  # type: Dict[str, object]
        if os.path.islink(full_path):
            rec["existed"] = True
            rec["is_symlink"] = True
            rec["symlink_target"] = os.readlink(full_path)
        elif os.path.isfile(full_path):
            rec["existed"] = True
            copy_name = "{}.orig".format(key_name)
            copy_path = os.path.join(files_dir, copy_name)
            shutil.copy2(full_path, copy_path)
            rec["sha256"] = _sha256_file(copy_path)
            rec["backup_file"] = copy_name
            if callable(owner_fn):
                owner_fn(copy_path)
            if os.name == "posix":
                try:
                    os.chmod(copy_path, 0o400 if "passwd" in key_name else 0o444)
                except OSError:
                    pass
        records.append(rec)

    manifest = {
        "sealed": True,
        "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "records": records,
    }
    mpath = os.path.join(baseline_dir, "manifest.json")
    tmp = mpath + ".remote-browser-tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, mpath)
    if callable(owner_fn):
        owner_fn(mpath)
    return True, "Sealed immutable pre-install baseline at {}.".format(baseline_dir)


def restore_from_baseline(baseline_dir, dry_run=False):
    # type: (str, bool) -> Tuple[List[str], List[str], str]
    """Restore exact pre-1st-install files (removing ones we created) and archive baseline without deleting it."""
    mpath = os.path.join(baseline_dir, "manifest.json")
    if not os.path.isfile(mpath):
        return [], [], ""
    with open(mpath, "r", encoding="utf-8") as fh:
        manifest = json.load(fh)
    files_dir = os.path.join(baseline_dir, "files")

    restored = []  # type: List[str]
    removed = []  # type: List[str]

    # 1. Verify SHA-256 of every original backup file before touching live files
    for rec in manifest.get("records", []):
        if rec.get("existed") and not rec.get("is_symlink") and rec.get("backup_file"):
            src = os.path.join(files_dir, str(rec["backup_file"]))
            if not os.path.isfile(src):
                raise IOError("Baseline backup corrupted: missing {}".format(src))
            if _sha256_file(src) != rec.get("sha256"):
                raise IOError("Baseline backup SHA-256 mismatch on {}".format(src))

    # 2. Restore original files or remove files that did not exist before 1st install
    for rec in manifest.get("records", []):
        target = str(rec["path"])
        if rec.get("existed"):
            if dry_run:
                restored.append("[DRY-RUN] " + target)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if rec.get("is_symlink"):
                if os.path.lexists(target):
                    os.unlink(target)
                os.symlink(str(rec["symlink_target"]), target)
            elif rec.get("backup_file"):
                src = os.path.join(files_dir, str(rec["backup_file"]))
                tmp_t = target + ".remote-browser-restore-tmp"
                shutil.copy2(src, tmp_t)
                if os.name == "posix":
                    try:
                        os.chmod(tmp_t, 0o600 if "passwd" in str(rec.get("key", "")) else 0o755 if target.endswith(".sh") else 0o644)
                    except OSError:
                        pass
                os.replace(tmp_t, target)
            restored.append(target)
        else:
            if os.path.islink(target) or os.path.isfile(target):
                if dry_run:
                    removed.append("[DRY-RUN] " + target)
                else:
                    os.unlink(target)
                    removed.append(target)

    # 3. Archive baseline instead of deleting it so original copies are never lost!
    archived = ""
    if not dry_run:
        base_arch = "{}.restored-{}".format(baseline_dir, _utc_stamp())
        arch_path = base_arch
        idx = 1
        while os.path.exists(arch_path):
            arch_path = "{}-{}".format(base_arch, idx)
            idx += 1
        os.rename(baseline_dir, arch_path)
        archived = arch_path

    return restored, removed, archived
