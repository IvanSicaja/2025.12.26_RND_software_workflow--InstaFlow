"""The keywords of the test specification - one method per CSV action (same name).

    BaseDriver      everything that works on the FILE SYSTEM (files, folders, log, data integrity)
                    and on the recorded app FEEDBACK (dialogs). Shared by both test objects.
    SourceDriver    drives main/python/main.py in this process (the code the exe is built from):
                    real widgets, real clicks and key presses, headless (Qt "offscreen").
    ExeDriver       drives publish/python-windows/InstaFlow.exe via Windows UI Automation
                    (instaflow_exe_driver.py).

Paths in the CSV are relative to the sandbox of the test case and always use "/" (also on Windows).
Texts are compared after normalising white space (several spaces / line breaks = one space) and
after removing the sandbox folder from absolute paths, so expected values stay short and readable.
"""
import math
import os
import random
import re
import subprocess
import sys
import textwrap
import time
from pathlib import Path

from data_factory import LOG_FILENAME, DataFactory, sha256_file, snapshot

ROOT = Path(__file__).resolve().parents[4]
SOURCE_FILE = ROOT / "main" / "python" / "main.py"


class NotSupported(Exception):
    """The keyword cannot be executed against this test object."""


def norm(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


# ===========================================================================
# Base: file system + feedback (dialogs)
# ===========================================================================
class BaseDriver:
    name = "base"

    def __init__(self, sandbox: Path, data: DataFactory, settings_file: Path):
        self.sandbox = Path(sandbox)
        self.sandbox.mkdir(parents=True, exist_ok=True)
        self.data = data
        self.settings_file = Path(settings_file)
        self.manifest = {}            # original files: {rel: (sha256, size, mtime_ns)}
        self.dialogs = []             # every message box the app showed: dict(kind, title, text, answer)
        self.checked_dialogs = 0      # how many of them the specification has verified
        self.answers = []             # scripted answers for the next question dialogs
        self.folder_answers = []      # scripted folder dialog results
        self.confirmed_deletions = set()   # absolute paths deleted after "Delete Image" -> Yes
        self.deleted_contents = set()      # their SHA-256 (the content may legitimately be gone)
        self.folder_dialog_starts = []     # start folder of every folder dialog (= remembered folder)
        self.last_duration = None
        self.notes = []               # extra information for the report ("actual" column)

    # ---- helpers -----------------------------------------------------------------------------
    def path(self, rel):
        rel = (rel or "").strip()
        return self.sandbox if rel in ("", ".") else self.sandbox / Path(*rel.split("/"))

    def show(self, text):
        """Absolute sandbox paths -> relative, '\\' -> '/', white space normalised."""
        text = str(text or "").replace("\\", "/")
        for prefix in sorted({str(self.sandbox), os.path.realpath(self.sandbox)}, key=len, reverse=True):
            prefix = prefix.replace("\\", "/")
            for variant in {prefix, prefix[:1].lower() + prefix[1:], prefix[:1].upper() + prefix[1:]}:
                text = text.replace(variant + "/", "").replace(variant, ".")
        return norm(text)

    def original(self, rel):
        if rel not in self.manifest:
            raise AssertionError(f"{rel!r} is not an original test file (known: {', '.join(sorted(self.manifest)[:8])} ...)")
        return self.manifest[rel]

    def note(self, text):
        self.notes.append(str(text))

    # ---- test data ---------------------------------------------------------------------------
    def create_test_data(self, target, value=""):
        """target = data set, value = folder name in the sandbox (default: the data set name)."""
        self.data.copy_into(target, self.sandbox, value)
        self.manifest = snapshot(self.sandbox)
        folder = value or target
        self.note(f"{sum(1 for k in self.manifest if k.startswith(folder + '/'))} files in {folder}/")

    def write_file(self, target, value=""):
        """Create a file in the sandbox. value = text, or 'hex:ff fe 00 …' for raw bytes."""
        path = self.path(target)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = bytes.fromhex(value[4:]) if value.startswith("hex:") else value.encode("utf-8")
        path.write_bytes(data)
        self.manifest = snapshot(self.sandbox)
        self.note(f"{len(data)} bytes written")

    def create_folder(self, target, value=""):
        self.path(target).mkdir(parents=True, exist_ok=True)

    # ---- scripted answers --------------------------------------------------------------------
    def answer_dialog(self, target, value=""):
        if target not in ("Yes", "No", "Cancel", "OK"):
            raise ValueError(f"answer_dialog: use Yes, No, Cancel or OK, not {target!r}")
        self.answers.append(target)

    # ---- dialog checks -----------------------------------------------------------------------
    def _next_dialog(self):
        self.collect_dialogs()
        if self.checked_dialogs >= len(self.dialogs):
            raise AssertionError("no (further) dialog was shown")
        dialog = self.dialogs[self.checked_dialogs]
        self.checked_dialogs += 1
        return dialog

    def check_dialog(self, target, value=""):
        dialog = self._next_dialog()
        shown = f"[{dialog['title']}] {self.show(dialog['text'])}"
        self.note(shown + (f"  -> answered {dialog['answer']}" if dialog.get("answer") else ""))
        assert dialog["title"] == target, f"dialog title is {dialog['title']!r}, expected {target!r} ({shown})"
        assert norm(value) in self.show(dialog["text"]), f"dialog text is {self.show(dialog['text'])!r}, expected to contain {norm(value)!r}"

    def check_dialog_answer(self, target, value=""):
        """The answer given to the dialog verified last (e.g. 'No (default button' = Enter pressed)."""
        assert self.checked_dialogs, "no dialog verified yet"
        answer = self.dialogs[self.checked_dialogs - 1].get("answer", "")
        self.note(answer)
        assert norm(target) in norm(answer), f"answer was {answer!r}, expected {target!r}"

    def check_folder_dialog_start(self, target, value=""):
        """The folder the last folder dialog opened in ('(current folder)' = not remembered)."""
        assert self.folder_dialog_starts, "no folder dialog was opened"
        start = self.folder_dialog_starts[-1]
        actual = self.show(start) if os.path.realpath(start).startswith(os.path.realpath(self.sandbox)) else "(current folder)"
        self.note(actual)
        assert actual == norm(target), f"folder dialog opened in {actual!r}, expected {norm(target)!r}"

    def check_no_dialog(self, target="", value=""):
        self.collect_dialogs()
        pending = self.dialogs[self.checked_dialogs:]
        assert not pending, "unexpected dialog(s): " + "; ".join(f"[{d['title']}] {self.show(d['text'])}" for d in pending)

    def collect_dialogs(self):
        """Exe driver: read dialogs from the screen. Source driver: dialogs are recorded directly."""

    # ---- file checks -------------------------------------------------------------------------
    def check_file_exists(self, target, value=""):
        assert self.path(target).is_file(), f"{target} does not exist"

    def check_file_missing(self, target, value=""):
        assert not self.path(target).exists(), f"{target} exists"

    def check_folder_exists(self, target, value=""):
        assert self.path(target).is_dir(), f"folder {target} does not exist"

    def check_folder_missing(self, target, value=""):
        assert not self.path(target).exists(), f"folder {target} exists"

    def check_file_unchanged(self, target, value=""):
        sha, size, mtime = self.original(target)
        path = self.path(target)
        assert path.is_file(), f"{target} is missing"
        stat = path.stat()
        assert sha256_file(path) == sha, f"content of {target} changed"
        assert stat.st_size == size, f"size of {target} changed"
        assert stat.st_mtime_ns == mtime, f"timestamp of {target} changed"

    def check_copy(self, target, value):
        """target = the copy, value = the original (must still be unchanged).
        'original @ current path' when the original has a new place (e.g. its folder was marked as sorted)."""
        original, _, now = (part.strip() for part in value.partition("@"))
        sha, size, mtime = self.original(original)
        copy = self.path(target)
        assert copy.is_file(), f"copy {target} does not exist"
        assert sha256_file(copy) == sha, f"{target} is not byte-identical to {original}"
        assert abs(copy.stat().st_mtime_ns - mtime) < 2_000_000_000, f"{target} does not keep the timestamp of {original}"
        current = self.path(now or original)
        assert current.is_file(), f"original {now or original} is missing"
        stat = current.stat()
        assert (sha256_file(current), stat.st_size, stat.st_mtime_ns) == (sha, size, mtime), \
            f"original {now or original} changed"

    def check_moved(self, target, value):
        """target = new place, value = original place (must be gone)."""
        sha, size, _ = self.original(value)
        moved = self.path(target)
        assert moved.is_file(), f"{target} does not exist"
        assert sha256_file(moved) == sha, f"{target} is not byte-identical to the original {value}"
        assert not self.path(value).exists(), f"original {value} still exists"

    def check_file_count(self, target, value):
        folder = self.path(target)
        files = sorted(p.name for p in folder.iterdir() if p.is_file() and p.name != LOG_FILENAME) if folder.is_dir() else []
        self.note(", ".join(files) or "(no files)")
        assert len(files) == int(value), f"{target} contains {len(files)} files, expected {value}: {files}"

    def remember_folder(self, target, value=""):
        """Fingerprint of every file below a folder (content, size, time stamp) for check_same_files."""
        self.remembered = getattr(self, "remembered", {})
        self.remembered[target] = snapshot(self.path(target))
        self.note(f"{len(self.remembered[target])} files remembered")

    def check_same_files(self, target, value):
        """target = remembered folder, value = folder now: exactly the same files (relative paths), each with
        identical content, size and time stamp - e.g. after the folder was renamed."""
        before = getattr(self, "remembered", {}).get(target)
        assert before is not None, f"{target} was not remembered (remember_folder first)"
        now = snapshot(self.path(value))
        self.note(f"{len(now)} files in {value}, {len(before)} remembered from {target}")
        missing = sorted(set(before) - set(now))
        extra = sorted(set(now) - set(before))
        changed = sorted(r for r in set(before) & set(now) if before[r] != now[r])
        assert not (missing or extra or changed), f"missing {missing[:5]}, extra {extra[:5]}, changed {changed[:5]}"

    def check_file_total(self, target, value):
        """Number of files in target and all its sub-folders (log files not counted)."""
        folder = self.path(target)
        count = sum(1 for p in folder.rglob("*") if p.is_file() and p.name != LOG_FILENAME) if folder.is_dir() else 0
        per_folder = ", ".join(f"{p.name}: {sum(1 for f in p.iterdir() if f.is_file() and f.name != LOG_FILENAME)}"
                               for p in sorted(folder.iterdir()) if p.is_dir()) if folder.is_dir() else ""
        self.note(f"{count} files ({per_folder})" if per_folder else f"{count} files")
        assert count == int(value), f"{target} contains {count} files in total, expected {value}"

    def check_folder_list(self, target, value):
        """Sub-folders of target, A-Z, comma separated."""
        folder = self.path(target)
        names = sorted((p.name for p in folder.iterdir() if p.is_dir()), key=str.lower)
        actual = ", ".join(names)
        assert actual == norm(value), f"sub-folders of {target}: {actual!r}, expected {norm(value)!r}"

    # ---- log -----------------------------------------------------------------------------------
    def _log_lines(self, folder):
        log = self.path(folder) / LOG_FILENAME
        if not log.exists():
            return []
        return [self.show(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]

    def check_log_entries(self, target, value):
        lines = self._log_lines(target)
        assert len(lines) == int(value), f"log in {target or '.'} has {len(lines)} entries, expected {value}"

    def check_log_line(self, target, value):
        """value = '<line number>: <expected text without time stamp>'"""
        number, expected = value.split(":", 1)
        lines = self._log_lines(target)
        index = int(number) - 1
        assert index < len(lines), f"log in {target or '.'} has only {len(lines)} entries"
        line = lines[index]
        assert re.match(r"^\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\] ", line), f"log line {number} has no time stamp: {line!r}"
        actual = line.split("] ", 1)[1]
        assert actual == norm(expected), f"log line {number} is {actual!r}, expected {norm(expected)!r}"

    # ---- data integrity (the safety oracle) ---------------------------------------------------
    def integrity_problems(self, exactly_once=False):
        current = snapshot(self.sandbox)
        original_hashes = {}
        for rel, (sha, _, _) in self.manifest.items():
            original_hashes.setdefault(sha, []).append(rel)
        present = {}
        for rel, (sha, _, _) in current.items():
            present.setdefault(sha, []).append(rel)
        problems = []
        for rel, (sha, _, _) in self.manifest.items():
            if sha in self.deleted_contents and sha not in present:
                continue                                    # deleted on purpose (confirmed with Yes)
            if sha not in present:
                problems.append(f"LOST: content of {rel} exists nowhere")
            elif exactly_once and len(present[sha]) > len(original_hashes[sha]):
                problems.append(f"DUPLICATE: content of {rel} exists {len(present[sha])}x: {present[sha]}")
        for rel, (sha, _, _) in current.items():
            if sha not in original_hashes:
                problems.append(f"UNKNOWN/CORRUPT: {rel} is not a complete copy of any original file")
        return problems

    def rel(self, absolute):
        try:
            return Path(os.path.realpath(absolute)).relative_to(Path(os.path.realpath(self.sandbox))).as_posix()
        except ValueError:
            return str(absolute)

    def check_no_data_loss(self, target="", value=""):
        problems = self.integrity_problems(exactly_once=(target == "exactly once"))
        files = len(snapshot(self.sandbox))
        self.note(f"{len(self.manifest)} original files verified, {files} files now, "
                  f"{len(self.confirmed_deletions)} deleted with confirmation")
        assert not problems, "; ".join(problems[:10])

    def check_duration_below(self, target, value):
        assert self.last_duration is not None, "no timed action before this check"
        self.note(f"{self.last_duration:.2f} s")
        assert self.last_duration <= float(value), f"took {self.last_duration:.2f} s, limit {value} s"

    # ---- the executable (file checks - work on every operating system) ---------------------------
    def check_exe_present(self, target="", value=""):
        exe = ROOT / Path(*target.split("/"))
        assert exe.is_file(), f"{target} not found"
        self.note(f"{exe.stat().st_size / 1e6:.1f} MB, SHA-256 {sha256_file(exe)[:16]}…")

    def check_exe_windows_gui_x64(self, target="", value=""):
        from instaflow_exe_driver import exe_check_windows_executable
        machine, subsystem = exe_check_windows_executable(ROOT / Path(*target.split("/")))
        self.note(f"machine 0x{machine:04x}, subsystem {subsystem}")
        assert machine == 0x8664, f"not a 64-bit (x64) executable: machine 0x{machine:04x}"
        assert subsystem == 2, f"not a windowed GUI program (subsystem {subsystem}; 3 = console window)"

    def check_exe_built_from_source(self, target, value):
        """target = exe, value = source file (both relative to the project root)."""
        import build_verification
        result = build_verification.verify(ROOT / Path(*target.split("/")), ROOT / Path(*value.split("/")))
        self.note(f"{result['detail']} ({result['method']})")
        assert result["match"], (f"{target} is NOT built from {value}: {result['detail']}. "
                                 f"Rebuild the exe from {value} (docs/packing app commands.md) or test the matching source.")

    # ---- end of test case -----------------------------------------------------------------------
    def final_checks(self):
        """[(name, callable)] - executed after the last step of every test case (shown in the report)."""
        return [("all app messages verified", self.check_no_dialog),
                ("no data lost or corrupted", self.check_no_data_loss)]

    def observe(self, action, target, value):
        """What the app / file system shows after a step - the 'actual' column of the report."""
        if self.notes:
            text = " | ".join(self.notes)
            self.notes.clear()
            return text
        return ""

    def close(self):
        pass


# ===========================================================================
# Source driver: main/python/main.py in this process
# ===========================================================================
class SourceDriver(BaseDriver):
    name = "source"

    def __init__(self, sandbox, data, settings_file, module, qapp, guard):
        super().__init__(sandbox, data, settings_file)
        self.m = module
        self.qapp = qapp
        self.guard = guard
        self.window = None
        self.exceptions = []
        self.random_answer = None
        from PyQt6.QtCore import QSettings
        settings_file.parent.mkdir(parents=True, exist_ok=True)
        # the app's QSettings('ImageSorterApp', 'Settings') -> a private INI file of this test case
        module.QSettings = lambda *a, **k: QSettings(str(settings_file), QSettings.Format.IniFormat)

    # ---- Qt helpers ----------------------------------------------------------------------------
    def pump(self, ms=0):
        from PyQt6.QtTest import QTest
        self.qapp.processEvents()
        if ms:
            QTest.qWait(ms)

    def require_window(self):
        if self.window is None:
            raise AssertionError("the app is not running (start_app first)")
        return self.window

    def element(self, target):
        w = self.require_window()
        elements = {
            "status": w.operation_status_label, "badge": w.operation_badge_label,
            "preview_name": w.current_image_name_label, "source": w.source_folder_bar_label,
            "mode": w.mode_button, "target_path": w.target_folder_display, "browse_button": w.select_target_btn,
            "same_folder": w.use_source_checkbox, "create_folders": w.create_folders_btn,
            "load_subfolders": w.load_folders_btn, "open_folder": w.open_btn, "add_row": w.add_row_btn,
            "delete": w.delete_btn, "rotate_left": w.rotate_left_btn, "rotate_right": w.rotate_right_btn,
            "overlay": w.op_overlay_label, "mark_sorted": w.mark_sorted_btn,
        }
        if target not in elements:
            raise ValueError(f"unknown element {target!r} - choose from {', '.join(elements)}")
        return elements[target]

    def row(self, number):
        w = self.require_window()
        index = int(number) - 1
        assert 0 <= index < len(w.folder_rows_widgets), f"row {number} does not exist ({len(w.folder_rows_widgets)} rows)"
        layout = w.folder_rows_widgets[index].layout()
        names = ["key", "key_button", "pencil", "name", "save", "cancel", "up", "down", "remove"]
        return {name: layout.itemAt(i).widget() for i, name in enumerate(names)}

    def text_of(self, target):
        if target == "window_title":
            return self.require_window().windowTitle()
        widget = self.element(target)
        return widget.text()

    # ---- dialogs (QMessageBox / QFileDialog are replaced while a test case runs) ---------------
    def install_dialogs(self, monkeypatch):
        from PyQt6.QtWidgets import QFileDialog, QMessageBox
        driver = self

        def message(kind):
            def show(parent, title, text, buttons=None, default=None):
                record = {"kind": kind, "title": title, "text": text, "answer": ""}
                if kind == "question" and driver.random_answer is not None:
                    driver.answers.insert(0, driver.random_answer(title))
                if kind == "question":
                    if driver.answers:
                        answer = driver.answers.pop(0)
                        record["answer"] = answer
                        driver.dialogs.append(record)
                        if title == "Delete Image" and answer == "Yes":
                            driver._pending_delete = True
                        return getattr(QMessageBox.StandardButton, answer)
                    # nobody scripted an answer: the user presses Enter = the default button
                    record["answer"] = f"{default.name} (default button, Enter)"
                    driver.dialogs.append(record)
                    return default
                record["answer"] = "OK"
                driver.dialogs.append(record)
                return QMessageBox.StandardButton.Ok
            return staticmethod(show)

        for kind in ("question", "information", "warning", "critical"):
            monkeypatch.setattr(QMessageBox, kind, message(kind))

        def folder_dialog(parent, title, start_dir="", *args, **kwargs):
            driver.folder_dialog_starts.append(start_dir)
            if not driver.folder_answers:
                raise AssertionError(f"folder dialog {title!r} opened but no folder was scripted")
            return driver.folder_answers.pop(0)
        monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(folder_dialog))
        self._pending_delete = False
        self._deletions_seen = 0

    # ---- app lifecycle -------------------------------------------------------------------------
    def start_app(self, target="", value=""):
        assert self.window is None, "the app is already running"
        self.window = self.m.ImageSorterApp()
        self.guard.window = self.window
        self.window.show()
        self.pump(20)

    def restart_app(self, target="", value=""):
        self.close_app()
        self.start_app()

    def close_app(self, target="", value=""):
        if self.window is not None:
            self.window._pix_cache.clear()
            self.window.close()
            self.window.deleteLater()
            self.pump(10)
            self.window = None
            self.guard.window = None

    def check_app_alive(self, target="", value=""):
        assert self.window is not None and self.window.isVisible(), "the app window is not shown"
        assert not self.exceptions, f"unhandled exception: {self.exceptions[0]}"

    def check_window_title(self, target, value=""):
        assert self.require_window().windowTitle() == target

    # ---- user actions --------------------------------------------------------------------------
    def _after_action(self):
        self.pump()
        new = self.guard.deleted[self._deletions_seen:]
        self._deletions_seen = len(self.guard.deleted)
        if self._pending_delete:                 # deletions right after "Delete Image" -> Yes are intended
            self._pending_delete = False
            for path, fingerprint in new:
                self.confirmed_deletions.add(path)
                self.deleted_contents.add(fingerprint)
        # any other deletion is NOT confirmed: the file is then reported as LOST by the integrity check

    def open_folder(self, target, value=""):
        self.folder_answers.append("" if target == "<cancel>" else str(self.path(target)))
        start = time.perf_counter()
        self.require_window().open_btn.click()
        self._after_action()
        self.last_duration = time.perf_counter() - start

    def select_target_folder(self, target, value=""):
        self.folder_answers.append("" if target == "<cancel>" else str(self.path(target)))
        button = self.require_window().select_target_btn
        assert button.isEnabled(), "the browse button (…) is disabled"
        button.click()
        self._after_action()

    def set_same_folder(self, target, value=""):
        box = self.require_window().use_source_checkbox
        wanted = target == "on"
        if box.isChecked() != wanted:
            box.click()
        self._after_action()

    def type_target_path(self, target, value=""):
        from PyQt6.QtTest import QTest
        field = self.require_window().target_folder_display
        assert not field.isReadOnly(), "the target path field is read-only"
        field.setFocus()
        field.selectAll()
        QTest.keyClick(field, "a", self._ctrl())
        QTest.keyClicks(field, str(self.path(target)))
        self.require_window().centralWidget().setFocus()
        self._after_action()

    @staticmethod
    def _ctrl():
        from PyQt6.QtCore import Qt
        return Qt.KeyboardModifier.ControlModifier

    def click(self, target, value=""):
        widget = self.element(target)
        assert widget.isEnabled(), f"{target} is disabled"
        repeat = int(value or 1)
        for _ in range(repeat):
            widget.click()
            self._after_action()

    def click_row(self, target, value):
        widget = self.row(target)[value]
        assert widget.isVisible() or value not in ("save", "cancel"), f"row {target}: {value} button is not visible"
        widget.click()
        self._after_action()

    def set_folder_name(self, target, value=""):
        """✎ -> type the name -> ✔ (like a user)."""
        self.type_folder_name(target, value)
        self.click_row(target, "save")

    def type_folder_name(self, target, value=""):
        from PyQt6.QtTest import QTest
        row = self.row(target)
        if not row["pencil"].isChecked():
            row["pencil"].click()
        field = row["name"]
        assert field.isEnabled(), f"row {target}: name field is not editable"
        field.setFocus()
        field.selectAll()
        field.del_() if field.hasSelectedText() else None
        field.clear()
        QTest.keyClicks(field, value)
        self.pump()

    def set_key(self, target, value=""):
        """⌨ -> type the key -> ✔ (like a user)."""
        from PyQt6.QtTest import QTest
        row = self.row(target)
        if not row["key_button"].isChecked():
            row["key_button"].click()
        field = row["key"]
        assert field.isEnabled(), f"row {target}: key field is not editable"
        field.setFocus()
        field.clear()
        QTest.keyClicks(field, value)
        self.click_row(target, "save")

    KEYS = {"Right": "Key_Right", "Left": "Key_Left", "Up": "Key_Up", "Down": "Key_Down",
            "Enter": "Key_Return", "Escape": "Key_Escape", "Space": "Key_Space", "Delete": "Key_Delete"}

    def press(self, target, value=""):
        """target = key, e.g. Right, Ctrl+Left, 1, q, D;  value = repeat count (default 1)."""
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        w = self.require_window()
        modifiers = Qt.KeyboardModifier.NoModifier
        key_name = target
        if target.startswith("Ctrl+"):
            modifiers = Qt.KeyboardModifier.ControlModifier
            key_name = target[5:]
        name = self.KEYS.get(key_name, f"Key_{key_name.upper()}")
        key = getattr(Qt.Key, name)
        start = time.perf_counter()
        for _ in range(int(value or 1)):
            focus = self.qapp.focusWidget()
            receiver = focus if focus is not None and w.isAncestorOf(focus) else w
            QTest.keyClick(receiver, key, modifiers)
            self._after_action()
        self.last_duration = time.perf_counter() - start

    def zoom(self, target, value=""):
        from PyQt6.QtCore import QPoint, QPointF, Qt
        from PyQt6.QtGui import QWheelEvent
        view = self.require_window().main_image_view
        centre = QPointF(view.viewport().rect().center())
        delta = 120 if target == "in" else -120
        for _ in range(int(value or 1)):
            event = QWheelEvent(centre, QPointF(view.viewport().mapToGlobal(centre.toPoint())), QPoint(0, 0),
                                QPoint(0, delta), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                Qt.ScrollPhase.NoScrollPhase, False)
            self.qapp.sendEvent(view.viewport(), event)
        self._after_action()

    def double_click_preview(self, target="", value=""):
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        view = self.require_window().main_image_view
        QTest.mouseDClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                          view.viewport().rect().center())
        self._after_action()

    def resize_window(self, target, value=""):
        width, height = (int(x) for x in target.lower().split("x"))
        self.require_window().resize(width, height)
        self.pump(20)

    def inject_failure(self, target, value=""):
        if target == "copy":
            self.guard.fail_next_copy = True
        elif target == "move_delete":
            self.guard.fail_next_move_delete = True
        elif target == "delete":
            self.guard.fail_next_delete = True
        elif target == "rename":
            self.guard.fail_next_rename = True
        else:
            raise ValueError("inject_failure: copy, move_delete, delete or rename")

    # ---- checks on the window ------------------------------------------------------------------
    def check_text(self, target, value=""):
        actual = self.show(self.text_of(target))
        self.note(actual)
        assert actual == norm(value), f"{target} shows {actual!r}, expected {norm(value)!r}"

    def check_contains(self, target, value):
        actual = self.show(self.text_of(target))
        self.note(actual)
        assert norm(value) in actual, f"{target} shows {actual!r}, expected to contain {norm(value)!r}"

    def check_enabled(self, target, value=""):
        assert self.element(target).isEnabled(), f"{target} is disabled"

    def check_disabled(self, target, value=""):
        assert not self.element(target).isEnabled(), f"{target} is enabled"

    def check_readonly(self, target, value=""):
        assert self.element(target).isReadOnly(), f"{target} is editable"

    def check_editable(self, target, value=""):
        assert not self.element(target).isReadOnly(), f"{target} is read-only"

    def check_checked(self, target, value=""):
        assert self.element(target).isChecked() == (value != "no"), f"{target} checked = {self.element(target).isChecked()}"

    def check_style(self, target, value):
        style = self.element(target).styleSheet()
        assert value in style, f"style of {target} does not contain {value!r}"

    def check_mode(self, target, value=""):
        w = self.require_window()
        text = w.mode_button.text()
        colour = "#4ade80" if target == "COPY" else "#fbbf24"
        self.note(f"{text}, copy_mode={w.copy_mode}")
        assert text == f"Mode: {target}", f"mode button shows {text!r}"
        assert w.copy_mode == (target == "COPY"), "internal mode differs from the button"
        assert colour in w.mode_button.styleSheet(), f"mode button is not shown in the {target} colour {colour}"

    def check_image_count(self, target, value=""):
        count = len(self.require_window().images)
        self.note(f"{count} images")
        assert count == int(target), f"{count} images in the list, expected {target}"

    def check_image_list(self, target, value=""):
        images = [i.replace("\\", "/") for i in self.require_window().images]
        expected = [x.strip() for x in target.split(",")]
        assert images == expected, f"image list is {images}, expected {expected}"

    def check_current_image(self, target, value=""):
        w = self.require_window()
        current = w.images[w.current_index].replace("\\", "/") if w.images else "(none)"
        label = self.show(w.current_image_name_label.text())
        self.note(f"{current} (label: {label})")
        assert current == target, f"current image is {current!r}, expected {target!r}"
        assert label == norm(target), f"preview bar shows {label!r}, expected {norm(target)!r}"

    def check_preview(self, target, value=""):
        view = self.require_window().main_image_view
        item = view._pixmap_item
        actual = "empty" if item is None else f"{item.pixmap().width()}x{item.pixmap().height()}"
        self.note(actual)
        assert actual == target, f"preview is {actual}, expected {target}"

    def check_preview_fits(self, target="", value=""):
        view = self.require_window().main_image_view
        item = view._pixmap_item
        assert item is not None, "no image in the preview"
        shown = view.mapFromScene(item.sceneBoundingRect()).boundingRect()
        port = view.viewport().rect()
        self.note(f"image {shown.width()}x{shown.height()} px at ({shown.x()},{shown.y()}) in view {port.width()}x{port.height()}")
        assert shown.left() >= port.left() - 1 and shown.top() >= port.top() - 1, "image is cut off (left/top)"
        assert shown.right() <= port.right() + 1 and shown.bottom() <= port.bottom() + 1, "image is cut off (right/bottom)"
        assert shown.width() >= port.width() - 8 or shown.height() >= port.height() - 8, "image does not fill the view"

    def _angle(self):
        t = self.require_window().main_image_view.transform()
        return round(math.degrees(math.atan2(t.m12(), t.m11()))) % 360

    def check_rotation(self, target, value=""):
        angle = self._angle()
        internal = self.require_window().main_image_view._rotation
        self.note(f"{angle}°")
        assert angle == int(target) % 360, f"preview is rotated {angle}°, expected {target}°"
        assert round(internal) % 360 == angle, f"internal rotation {internal} differs from the shown {angle}°"

    def check_zoom(self, target, value=""):
        """target = zoom factor relative to 'fit in view' (1 = fitted)."""
        view = self.require_window().main_image_view
        item = view._pixmap_item
        assert item is not None, "no image in the preview"
        t = view.transform()
        scale = math.hypot(t.m11(), t.m12())
        port = view.viewport().rect().adjusted(2, 2, -2, -2)
        rect = item.sceneBoundingRect()
        if self._angle() in (90, 270):
            fit = min(port.width() / rect.height(), port.height() / rect.width())
        else:
            fit = min(port.width() / rect.width(), port.height() / rect.height())
        factor = scale / fit
        self.note(f"factor {factor:.3f} (scale {scale:.4f})")
        assert abs(factor - float(target)) <= 0.02 * float(target), f"zoom factor {factor:.3f}, expected {target}"

    def check_zoom_scale_max(self, target, value=""):
        t = self.require_window().main_image_view.transform()
        scale = math.hypot(t.m11(), t.m12())
        self.note(f"scale {scale:.3f}")
        assert scale <= float(target), f"scale {scale:.3f} exceeds {target}"

    def check_zoom_scale_min(self, target, value=""):
        t = self.require_window().main_image_view.transform()
        scale = math.hypot(t.m11(), t.m12())
        self.note(f"scale {scale:.4f}")
        assert scale >= float(target), f"scale {scale:.4f} below {target}"

    def check_thumbnails(self, target, value=""):
        """5 characters, left to right: # = thumbnail shown, - = empty."""
        labels = self.require_window().secondary_labels
        actual = "".join("#" if (lbl.pixmap() is not None and not lbl.pixmap().isNull()) else "-" for lbl in labels)
        self.note(actual)
        assert actual == target, f"thumbnails {actual}, expected {target}"

    def check_left_panel_scroll(self, target, value=""):
        """target = 'none' (everything fits, no scroll bar) or 'visible' (scroll bar shown)."""
        w = self.require_window()
        self.pump(20)
        bar = w._left_scroll.verticalScrollBar()
        content = w._left_scroll.widget().height()
        port = w._left_scroll.viewport().height()
        visible = bar.isVisible() and bar.maximum() > 0
        self.note(f"window {w.width()}x{w.height()}, panel content {content} px, visible area {port} px, "
                  f"scroll bar {'visible' if visible else 'none'}")
        assert visible == (target == "visible"), f"scroll bar is {'visible' if visible else 'not shown'}, expected {target}"

    def check_row_count(self, target, value=""):
        count = len(self.require_window().folder_rows_widgets)
        assert count == int(target), f"{count} rows, expected {target}"

    def check_row(self, target, value):
        """value = 'key | name'  (name may be empty)."""
        key, name = (part.strip() for part in value.split("|"))
        row = self.row(target)
        actual = f"{row['key'].text()} | {row['name'].text()}"
        self.note(actual)
        assert (row["key"].text(), row["name"].text()) == (key, name), f"row {target} is {actual!r}, expected {value!r}"

    def check_rows(self, target, value=""):
        """target = all rows 'key=name, key=name, ...' in order."""
        w = self.require_window()
        actual = ", ".join(f"{self.row(i + 1)['key'].text()}={self.row(i + 1)['name'].text()}"
                           for i in range(len(w.folder_rows_widgets)))
        self.note(actual)
        assert actual == norm(target), f"rows are {actual!r}, expected {norm(target)!r}"

    def check_row_editing(self, target, value):
        row = self.row(target)
        editing = row["save"].isVisibleTo(self.window) and row["cancel"].isVisibleTo(self.window)
        enabled = row["name"].isEnabled() or row["key"].isEnabled()
        assert editing == (value == "yes") and enabled == (value == "yes"), \
            f"row {target}: editing={editing}, field enabled={enabled}, expected {value}"

    def check_setting(self, target, value=""):
        from PyQt6.QtCore import QSettings
        stored = QSettings(str(self.settings_file), QSettings.Format.IniFormat).value(target, "")
        actual = (self.show(stored) or ".") if stored else "(empty)"
        self.note(actual)
        expected = "(empty)" if value in ("", "(empty)") else norm(value)
        assert actual == expected, f"setting {target} = {actual!r}, expected {expected!r}"

    def wait(self, target, value=""):
        self.pump(int(target))

    # ---- start as a program (exactly what the exe does: run main.py as __main__) -----------------
    def start_as_program(self, target="", value=""):
        """Runs `python main.py` in its own process (headless). A probe inside the event loop records the
        window and the theme, then quits the app normally. Results are checked with check_program."""
        probe = self.sandbox.parent / "start_probe.py"
        probe.write_text(START_PROBE, encoding="utf-8")
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONIOENCODING": "utf-8"}
        out = subprocess.run([sys.executable, str(probe), str(SOURCE_FILE)], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", env=env, timeout=60, cwd=str(self.sandbox))
        lines = [l for l in out.stdout.splitlines() if l.startswith("PROBE ")]
        import json
        self.program = json.loads(lines[-1][6:]) if lines else {}
        self.program["exit_code"] = out.returncode
        self.note(", ".join(f"{k}={v}" for k, v in self.program.items()))
        assert lines, f"the program did not reach its event loop: {(out.stdout + out.stderr)[-1500:]}"

    def check_program(self, target, value):
        """target = property recorded by start_as_program, value = expected value."""
        actual = str(getattr(self, "program", {}).get(target, "(not recorded)"))
        self.note(actual)
        assert actual == value, f"{target} = {actual!r}, expected {value!r}"

    # ---- random operations (monkey test with an oracle after every single step) ----------------
    RANDOM_DIALOGS = {"Folder Does Not Exist", "File Exists", "Delete Image", "Empty Name", "No Images",
                      "Subfolders Loaded", "Mark Folder as Sorted", "Already Sorted", "Name Exists"}

    def random_operations(self, target, value):
        """target = number of operations, value = random seed (reproducible).
        Random user actions on the opened folder: navigate, rotate, zoom, switch mode, sort with every
        row key, delete (random Yes / No), re-open the folder. After EVERY operation the data integrity
        is verified (no file lost / corrupted, deletions only after Yes) and only expected messages may appear."""
        from collections import Counter
        rnd = random.Random(int(value))
        w = self.require_window()
        source = self.rel(w.current_folder)
        keys = [w._get_effective_key(i) for i in range(len(w.folder_inputs))]
        operations = ["Right"] * 6 + ["Left"] * 3 + ["sort"] * 8 + ["delete"] * 2 + ["mode"] + ["rotate"] * 2 + \
                     ["zoom"] + ["reopen"] + ["mark"]
        counts = Counter()

        def answer(title):
            if title == "Delete Image":
                return rnd.choice(["Yes", "No", "No"])
            if title == "Mark Folder as Sorted":
                return rnd.choice(["Yes", "Cancel", "Cancel", "Cancel"])
            return rnd.choice(["Yes", "Yes", "Cancel"])
        self.random_answer = answer
        try:
            for number in range(1, int(target) + 1):
                operation = rnd.choice(operations)
                counts[operation] += 1
                if operation in ("Right", "Left"):
                    self.press(operation)
                elif operation == "sort":
                    self.press(rnd.choice(keys))
                elif operation == "delete":
                    self.press("D")
                elif operation == "mode":
                    self.click("mode")
                elif operation == "rotate":
                    self.press(rnd.choice(["Ctrl+Right", "Ctrl+Left"]))
                elif operation == "zoom":
                    self.zoom(rnd.choice(["in", "out"]), str(rnd.randint(1, 3)))
                elif operation == "reopen":
                    self.open_folder(source)
                elif operation == "mark":
                    self.click("mark_sorted")
                    source = self.rel(w.current_folder)          # the folder may now be <name>_SORTED
                for dialog in self.dialogs[self.checked_dialogs:]:
                    assert dialog["title"] in self.RANDOM_DIALOGS, \
                        f"operation {number} ({operation}): unexpected message [{dialog['title']}] {self.show(dialog['text'])}"
                    counts["message: " + dialog["title"]] += 1
                self.checked_dialogs = len(self.dialogs)
                problems = self.integrity_problems()
                assert not problems, f"after operation {number} ({operation}): " + "; ".join(problems[:5])
                assert not self.exceptions, f"operation {number} ({operation}): {self.exceptions[0]}"
        finally:
            self.random_answer = None
        files = len(snapshot(self.sandbox))
        self.note(f"{target} operations (seed {value}): " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) +
                  f"; integrity verified after each; {files} files, {len(self.confirmed_deletions)} deleted with Yes")

    # ---- crash safety ---------------------------------------------------------------------------
    def kill_during_sorting(self, target, value):
        """target = source folder, value = '<target folder>, <number of kills>'.
        A separate process runs the real app code and MOVES all images of the source folder into the
        existing sub-folders of the target folder as fast as possible. It is killed hard (no clean-up
        possible) at random moments; then a last run finishes the job. After EVERY kill every file
        must exist completely and exactly once (no loss, no duplicate, no half-written file)."""
        folder = self.path(target)
        target_folder, kill_count = (part.strip() for part in value.split(","))
        target_path = self.path(target_folder)
        worker = self.sandbox.parent / "crash_worker.py"
        worker.write_text(CRASH_WORKER, encoding="utf-8")
        settings = self.sandbox.parent / "crash_settings.ini"
        rnd = random.Random(20261211)
        kills = []
        for run in range(int(kill_count) + 1):
            final = run == int(kill_count)
            env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONIOENCODING": "utf-8"}
            proc = subprocess.Popen([sys.executable, str(worker), str(SOURCE_FILE), str(folder), str(target_path), str(settings)],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
            try:
                started = time.monotonic()
                line = ""
                while "SORTING" not in line and time.monotonic() - started < 60:
                    line = proc.stdout.readline()
                    if not line and proc.poll() is not None:
                        break
                if "SORTING" not in line:
                    rest = proc.stdout.read() if proc.poll() is not None else ""
                    raise AssertionError(f"crash worker did not start: {line}{rest}"[:1500])
                if final:
                    output = proc.communicate(timeout=120)[0]
                    assert proc.returncode == 0, f"final run failed: {output[-1500:]}"
                else:
                    delay = rnd.uniform(0.02, 0.6)
                    time.sleep(delay)
                    proc.kill()                                  # hard kill (TerminateProcess / SIGKILL)
                    proc.wait(timeout=30)
                    kills.append(f"{delay * 1000:.0f} ms")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=30)
                proc.stdout.close()
            problems = self.integrity_problems(exactly_once=True)
            assert not problems, f"after kill #{run + 1}: " + "; ".join(problems[:10])
        remaining = [p for p in folder.iterdir() if p.is_file() and p.name != LOG_FILENAME]
        self.note(f"killed {len(kills)}x after {', '.join(kills)}; after every kill all files complete and "
                  f"exactly once; final run finished, {len(remaining)} files left in {target}/")

    # ---- end of test case ------------------------------------------------------------------------
    def final_checks(self):
        return [("no unhandled exception in the app", self.check_no_exception),
                ("no file operation outside the allowed folders", self.check_no_violation)] + super().final_checks()

    def check_no_exception(self, target="", value=""):
        assert not self.exceptions, "unhandled exception(s): " + " | ".join(self.exceptions[:3])

    def check_no_violation(self, target="", value=""):
        self.note(f"{len(self.guard.operations)} file operations of the app checked")
        assert not self.guard.violations, f"blocked: {self.guard.violations}"

    def close(self):
        self.close_app()


# ---------------------------------------------------------------------------
# Separate process for start_as_program: runs main.py as __main__, probes the running app, quits
# ---------------------------------------------------------------------------
START_PROBE = textwrap.dedent(r'''
    import json, runpy, sys
    from PyQt6.QtCore import QTimer
    from PyQt6.QtGui import QPalette
    from PyQt6.QtWidgets import QApplication

    source = sys.argv[1]
    original_exec = QApplication.exec

    def exec_with_probe(*_args):
        self = QApplication.instance()

        def probe():
            windows = [w for w in self.topLevelWidgets() if w.windowTitle() == "InstaFlow" and w.isVisible()]
            window = windows[0] if windows else None
            info = {"windows": len(windows), "title": window.windowTitle() if window else "",
                    "maximized": bool(window and window.isMaximized()),
                    "window_colour": self.palette().color(QPalette.ColorRole.Window).name(),
                    "text_colour": self.palette().color(QPalette.ColorRole.WindowText).name(),
                    "dialogs_dark": all(s in self.styleSheet() for s in ("QMessageBox", "QFileDialog", "#1b1e27")),
                    "left_panel_colour": window._left_scroll.widget().palette().color(QPalette.ColorRole.Window).name() if window else ""}
            print("PROBE " + json.dumps(info), flush=True)
            self.quit()
        QTimer.singleShot(800, probe)
        return original_exec()

    QApplication.exec = staticmethod(exec_with_probe)
    sys.argv = [source]
    runpy.run_path(source, run_name="__main__")
''')


# ---------------------------------------------------------------------------
# Separate process for the crash test: real app code, moves images as fast as possible
# ---------------------------------------------------------------------------
CRASH_WORKER = textwrap.dedent(r'''
    import importlib.util, os, sys, time
    from PyQt6.QtCore import QSettings, Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox

    source, folder, target, settings = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    app = QApplication(sys.argv)
    spec = importlib.util.spec_from_file_location("instaflow_crash", source)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.QSettings = lambda *a, **k: QSettings(settings, QSettings.Format.IniFormat)
    answers = [folder, target]
    QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: answers.pop(0))
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
    QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)
    QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)
    def critical(parent, title, text, *a, **k):
        print("CRITICAL", title, text, flush=True)
        return QMessageBox.StandardButton.Ok
    QMessageBox.critical = staticmethod(critical)
    w = m.ImageSorterApp()
    w.show()
    w.open_btn.click()                    # source folder
    w.use_source_checkbox.click()         # custom target folder ...
    w.select_target_btn.click()           # ... chosen with the browse button
    w.toggle_mode()                       # MOVE
    w.load_folders_btn.click()            # rows = existing sub-folders
    keys = [w._get_effective_key(i) for i in range(len(w.folder_inputs)) if w.folder_inputs[i].text()]
    print("SORTING", len(w.images), "images into", len(keys), "folders", flush=True)
    n = 0
    while w.images:
        before = len(w.images)
        key = keys[n % len(keys)]
        QTest.keyClick(w, getattr(Qt.Key, "Key_" + key.upper()))
        app.processEvents()
        n += 1
        if len(w.images) == before:
            print("STUCK at", w.images[w.current_index], flush=True)
            sys.exit(2)
    print("DONE", n, flush=True)
''')
