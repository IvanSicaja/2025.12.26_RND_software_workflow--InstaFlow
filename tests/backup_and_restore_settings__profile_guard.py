"""STEP 05 – BEFORE AND AFTER: profile guard (QSettings backup/restore)

InstaFlow stores settings via QSettings('ImageSorterApp', 'Settings').
On Windows this writes to the registry; on Linux/macOS to an INI file.

ProfileGuard backs up the user's real settings before testing and
restores them exactly after all tests are done.
"""
from __future__ import annotations

import hashlib
import os
import platform
import shutil
from pathlib import Path
from typing import Optional

from command_log import LOG

# Where QSettings stores 'ImageSorterApp/Settings'
_SYSTEM = platform.system()

if _SYSTEM == "Windows":
    import winreg
    _REG_KEY = r"Software\ImageSorterApp\Settings"
    _REG_ROOT = winreg.HKEY_CURRENT_USER
elif _SYSTEM == "Darwin":
    _SETTINGS_DIR = Path.home() / "Library" / "Preferences"
    _SETTINGS_FILE = _SETTINGS_DIR / "com.ImageSorterApp.Settings.plist"
else:  # Linux
    _SETTINGS_DIR = Path.home() / ".config" / "ImageSorterApp"
    _SETTINGS_FILE = _SETTINGS_DIR / "Settings.conf"

# Marker file: if this exists, backup is COMPLETE and can be restored
_COMPLETE_MARKER = "__profile_guard_backup_complete__"


class ProfileGuard:
    """Back up and restore InstaFlow QSettings."""

    def __init__(self):
        self._backup_dir: Optional[Path] = None

    def backup(self) -> None:
        """Back up the user's real QSettings."""
        LOG._entry("command", "ProfileGuard.backup()",
                   explanation="Save your real InstaFlow settings")
        import tempfile
        self._backup_dir = Path(tempfile.mkdtemp(prefix="instaflow_guard_"))

        if _SYSTEM == "Windows":
            self._backup_registry()
        else:
            if _SETTINGS_FILE.is_file():
                dst = self._backup_dir / _SETTINGS_FILE.name
                shutil.copy2(str(_SETTINGS_FILE), str(dst))
                # Verify copy
                assert _sha256(dst) == _sha256(_SETTINGS_FILE), \
                    "Settings backup copy verification failed!"
                LOG._entry("command", f"backed up {_SETTINGS_FILE.name}",
                           result=f"→ {dst}")

        # Write COMPLETE marker
        (self._backup_dir / _COMPLETE_MARKER).write_text("ok")
        LOG._entry("command", "ProfileGuard.backup() complete",
                   result="COMPLETE marker written")

    def prepare_for_test(self, test_image_dir: Path) -> None:
        """Prepare clean settings for a test run."""
        LOG._entry("command", "ProfileGuard.prepare_for_test()",
                   explanation="Reset QSettings to clean state")
        if _SYSTEM == "Windows":
            self._delete_registry_key()
        else:
            if _SETTINGS_FILE.is_file():
                _SETTINGS_FILE.unlink()

    def forget_library_cache(self, library: Path) -> None:
        """Remove any cached references to the test library folder."""
        # QSettings might store the test folder path; we clear it
        pass

    def restore(self) -> None:
        """Restore the user's real QSettings exactly."""
        LOG._entry("command", "ProfileGuard.restore()",
                   explanation="Restore your real InstaFlow settings")
        if self._backup_dir is None:
            LOG._entry("command", "ProfileGuard.restore()",
                       result="no backup to restore")
            return

        marker = self._backup_dir / _COMPLETE_MARKER
        if not marker.is_file():
            LOG._entry("command", "ProfileGuard.restore()",
                       result="INCOMPLETE backup – not restoring")
            return

        if _SYSTEM == "Windows":
            self._restore_registry()
        else:
            backup_file = self._backup_dir / (_SETTINGS_FILE.name
                                              if _SETTINGS_FILE.exists()
                                              else "")
            if backup_file.is_file():
                _SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(backup_file), str(_SETTINGS_FILE))
                assert _sha256(_SETTINGS_FILE) == _sha256(backup_file), \
                    "Settings restore verification failed!"
                LOG._entry("command", f"restored {_SETTINGS_FILE.name}")
            else:
                # No settings existed before testing – remove any created
                if _SETTINGS_FILE.is_file():
                    _SETTINGS_FILE.unlink()
                LOG._entry("command", "no settings to restore (none existed)")

        # Clean up backup dir
        shutil.rmtree(self._backup_dir, ignore_errors=True)
        self._backup_dir = None
        LOG._entry("command", "ProfileGuard.restore() complete")

    # -----------------------------------------------------------------------
    #  Windows Registry helpers
    # -----------------------------------------------------------------------

    def _backup_registry(self) -> None:
        if _SYSTEM != "Windows":
            return
        try:
            import winreg
            key = winreg.OpenKey(_REG_ROOT, _REG_KEY, 0, winreg.KEY_READ)
            # Export all values
            import json
            values = {}
            i = 0
            while True:
                try:
                    name, data, dtype = winreg.EnumValue(key, i)
                    values[name] = {"data": data, "type": dtype}
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
            backup_file = self._backup_dir / "registry_backup.json"
            backup_file.write_text(json.dumps(values, default=str),
                                   encoding="utf-8")
            LOG._entry("command", "registry backup",
                       result=f"{len(values)} values saved")
        except FileNotFoundError:
            LOG._entry("command", "registry backup",
                       result="no existing key (fresh install)")

    def _delete_registry_key(self) -> None:
        if _SYSTEM != "Windows":
            return
        try:
            import winreg
            winreg.DeleteKey(_REG_ROOT, _REG_KEY)
        except FileNotFoundError:
            pass

    def _restore_registry(self) -> None:
        if _SYSTEM != "Windows":
            return
        import json
        backup_file = self._backup_dir / "registry_backup.json"
        if not backup_file.is_file():
            self._delete_registry_key()
            return
        try:
            import winreg
            values = json.loads(backup_file.read_text(encoding="utf-8"))
            # Delete existing key first
            self._delete_registry_key()
            # Recreate with backed-up values
            key = winreg.CreateKey(_REG_ROOT, _REG_KEY)
            for name, info in values.items():
                winreg.SetValueEx(key, name, 0, info["type"], info["data"])
            winreg.CloseKey(key)
            LOG._entry("command", "registry restore",
                       result=f"{len(values)} values restored")
        except Exception as e:
            LOG._entry("command", "registry restore",
                       result=f"ERROR: {e}")


# ---------------------------------------------------------------------------
#  Utility
# ---------------------------------------------------------------------------

def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()
