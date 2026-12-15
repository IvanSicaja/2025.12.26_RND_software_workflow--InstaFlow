"""Drives publish/python-windows/InstaFlow.exe through Windows UI Automation (pywinauto, backend "uia").

The same keywords as the source driver (open_folder, press, click, answer_dialog, check_dialog, ...), so an
exe test case in the CSV reads exactly like a source test case. Checks on files are inherited from BaseDriver.

Safety rules of this driver
  * Your InstaFlow settings (registry HKCU\\Software\\ImageSorterApp) are exported before the exe starts
    and restored afterwards - the test never leaves its folders in your "last folder" setting.
  * A key is only sent while an InstaFlow window of the started process is in the foreground.
    If another program has the focus, the step fails - keys never go to another program.
  * The exe only ever gets sandbox folders (pytest temp folder) in its folder dialogs.
  * Before the start the driver checks that no other InstaFlow window is open (it would be confused with it).
  * The exe is always ended at the end of the test case (close, or kill if it does not react).
Don't use mouse/keyboard while the exe test cases run (about 1-2 minutes).
"""
import ctypes
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from instaflow_driver import ROOT, BaseDriver, NotSupported, norm

EXE = ROOT / "publish" / "python-windows" / "InstaFlow.exe"
REG_KEY = r"HKCU\Software\ImageSorterApp"

BUTTONS = {   # element -> (title, title_re)
    "open_folder": ("Open Folder", None),
    "mode": (None, r"^Mode: "),
    "load_subfolders": ("Load Existing Subfolders (A-Z)", None),
    "create_folders": ("Create Folders", None),
    "delete": (None, r".*Delete.*\[D\]"),
    "rotate_left": (None, r"^⟲"),
    "rotate_right": (None, r"^⟳"),
    "browse_target": ("…", None),
    "add_row": (None, r".*Add another key"),
    "mark_sorted": (None, r".*Mark Folder as Sorted"),
}
KEYS = {"Right": "{RIGHT}", "Left": "{LEFT}", "Up": "{UP}", "Down": "{DOWN}", "Enter": "{ENTER}",
        "Escape": "{ESC}", "Delete": "{DEL}", "Space": "{SPACE}"}


def foreground_pid():
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def window_class(handle):
    """Win32 class name of a window ('Qt6...QWindowIcon' for Qt windows, 'CabinetWClass' for Explorer)."""
    buffer = ctypes.create_unicode_buffer(256)
    ctypes.windll.user32.GetClassNameW(int(handle or 0), buffer, 256)
    return buffer.value


def is_instaflow_window(window):
    """Title 'InstaFlow' AND a Qt window - an Explorer window of a folder called InstaFlow is never taken."""
    try:
        return window.window_text() == "InstaFlow" and window_class(window.handle).startswith("Qt")
    except Exception:
        return False


def mei_folders():
    """PyInstaller's temporary extraction folders of onefile programs (%TEMP%\_MEI<number>)."""
    temp = Path(tempfile.gettempdir())
    return {p for p in temp.glob("_MEI*") if p.is_dir() and p.name[4:].isdigit()}


class ExeDriver(BaseDriver):
    name = "exe"

    def __init__(self, sandbox, data, settings_file):
        super().__init__(sandbox, data, settings_file)
        if sys.platform != "win32":
            raise NotSupported("the exe can only be driven on Windows")
        import importlib.util
        if importlib.util.find_spec("pywinauto") is None:
            raise AssertionError("pywinauto is not installed - run tests/01_testware/06_run-tests/00_install-test-requirements.bat")
        self.proc = None
        self.spec = None          # pywinauto WindowSpecification of the main window (finds controls)
        self.mei_before = mei_folders()
        self.pid = None
        self.win = None
        self.registry_backup = None
        self.registry_existed = None

    # ---- registry backup / restore ------------------------------------------------------------
    def backup_registry(self):
        if self.registry_backup is not None:
            return
        backup = Path(tempfile.mkdtemp(prefix="instaflow_reg_")) / "ImageSorterApp.reg"
        result = subprocess.run(["reg", "export", REG_KEY, str(backup), "/y"], capture_output=True)
        self.registry_existed = result.returncode == 0
        self.registry_backup = backup

    def restore_registry(self):
        if self.registry_backup is None:
            return
        subprocess.run(["reg", "delete", REG_KEY, "/f"], capture_output=True)
        if self.registry_existed:
            subprocess.run(["reg", "import", str(self.registry_backup)], capture_output=True, check=True)
        self.registry_backup = None

    # ---- windows of the app ---------------------------------------------------------------------
    def desktop(self):
        from pywinauto import Desktop
        return Desktop(backend="uia")

    def app_windows(self):
        """Visible top-level windows of the app process (Qt also has hidden helper windows - never taken)."""
        found, handles = [], set()
        try:
            candidates = list(self.desktop().windows(process=self.pid, visible_only=True))
        except Exception:
            candidates = []
        if self.win is not None:
            try:
                candidates += list(self.win.children(control_type="Window"))
            except Exception:
                pass
        for window in candidates:
            handle = getattr(window, "handle", None) or id(window)
            if handle not in handles:
                handles.add(handle)
                found.append(window)
        return found

    def dialogs_open(self):
        main = getattr(self.win, "handle", None)
        result = []
        for window in self.app_windows():
            try:
                if window.handle != main and window.window_text() and window.is_visible():
                    result.append(window)
            except Exception:
                pass
        return result

    def ensure_foreground(self):
        if foreground_pid() != self.pid:
            try:
                self.win.set_focus()
            except Exception:
                pass
            time.sleep(0.2)
        if foreground_pid() != self.pid:
            raise AssertionError("InstaFlow is not the active window - stopped so that no key goes to another program "
                                 "(do not use mouse/keyboard while the exe tests run)")

    # ---- lifecycle --------------------------------------------------------------------------------
    def start_app(self, target="", value=""):
        assert EXE.is_file(), f"{EXE} not found"
        existing = [w for w in self.desktop().windows() if is_instaflow_window(w)]
        assert not existing, "another InstaFlow window is open - close it before running the exe tests"
        self.backup_registry()
        started = time.monotonic()
        self.proc = subprocess.Popen([str(EXE)], cwd=str(self.sandbox))
        window = None
        while time.monotonic() - started < 60 and window is None:
            found = [w for w in self.desktop().windows() if is_instaflow_window(w) and w.is_visible()]
            window = found[0] if found else None
            if window is None:
                if self.proc.poll() is not None:
                    raise AssertionError(f"the exe ended immediately (exit code {self.proc.returncode})")
                time.sleep(0.5)
        assert window is not None, "the InstaFlow window did not appear within 60 s"
        self.win = window                                               # wrapper: read, focus, close
        self.spec = self.desktop().window(handle=window.handle)         # specification: find child controls
        self.pid = self.win.process_id()
        self.note(f"window shown after {time.monotonic() - started:.1f} s (process {self.pid})")
        time.sleep(1.0)

    def close_app(self, target="", value=""):
        if self.win is None:
            return
        try:
            self.win.close()
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and self.process_alive():
                time.sleep(0.2)
        finally:
            ended = not self.process_alive()
            if not ended:
                self.kill_app()
            self.win = None
        assert ended, "the exe did not end within 15 s after closing the window (it was killed)"

    def process_alive(self):
        if not self.pid:
            return False
        out = subprocess.run(["tasklist", "/FI", f"PID eq {self.pid}", "/NH"], capture_output=True, text=True).stdout
        return str(self.pid) in out

    def kill_app(self, target="", value=""):
        for pid in {self.pid, self.proc.pid if self.proc else None} - {None}:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        if self.proc:
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                pass
        deadline = time.monotonic() + 10
        while self.process_alive() and time.monotonic() < deadline:
            time.sleep(0.2)
        self.win = None

    def check_app_alive(self, target="", value=""):
        seconds = float(target or 0)
        end = time.monotonic() + seconds
        while True:
            assert self.process_alive(), "the exe is not running any more"
            assert self.win.is_visible(), "the InstaFlow window is not visible"
            if time.monotonic() >= end:
                break
            time.sleep(0.5)
        self.note(f"running and responsive ({self.win.window_text()})")

    def check_window_title(self, target, value=""):
        assert self.win.window_text() == target, f"window title is {self.win.window_text()!r}"

    def restart_app(self, target="", value=""):
        self.close_app()
        self.start_app()

    # ---- dialogs ------------------------------------------------------------------------------------
    def handle_dialogs(self, wait=1.0):
        """Record and answer every message box that appears within `wait` seconds."""
        end = time.monotonic() + wait
        while time.monotonic() < end:
            dialogs = [d for d in self.dialogs_open() if d.window_text() not in ("Select Image Folder", "Select Target Base Folder")]
            if not dialogs:
                time.sleep(0.1)
                continue
            dialog = dialogs[0]
            title = dialog.window_text()
            texts = [t.window_text() for t in dialog.descendants(control_type="Text") if t.window_text()]
            record = {"kind": "dialog", "title": title, "text": " ".join(texts), "answer": ""}
            buttons = {b.window_text().replace("&", ""): b for b in dialog.descendants(control_type="Button")}
            answer = self.answers[0] if self.answers and self.answers[0] in buttons else None
            if title == "Delete Image" and answer == "Yes":
                self.remember_deletion(texts)            # fingerprint BEFORE the file is gone
            if answer:
                self.answers.pop(0)
                record["answer"] = answer
                buttons[answer].invoke()
            elif len(buttons) == 1 or "OK" in buttons:
                record["answer"] = "OK"
                (buttons.get("OK") or next(iter(buttons.values()))).invoke()
            else:
                record["answer"] = "default button (Enter)"
                dialog.set_focus()
                time.sleep(0.2)
                if foreground_pid() != self.pid:
                    raise AssertionError("the InstaFlow dialog is not the active window - Enter not sent")
                from pywinauto import keyboard
                keyboard.send_keys("{ENTER}")
            self.dialogs.append(record)
            end = time.monotonic() + wait
            time.sleep(0.3)

    def remember_deletion(self, texts):
        """text: 'Permanently delete this file?  <relative path>  This cannot be undone.'"""
        from data_factory import sha256_file
        lines = [line.strip() for line in "\n".join(texts).splitlines() if line.strip()]
        names = [line for line in lines if line not in ("Permanently delete this file?", "This cannot be undone.")]
        if names and self.current_source:
            path = Path(self.current_source) / names[0]
            if path.is_file():
                self.confirmed_deletions.add(os.path.realpath(path))
                self.deleted_contents.add(sha256_file(path))

    def collect_dialogs(self):
        self.handle_dialogs(wait=0.5)

    def folder_dialog(self, title, folder):
        """The native Windows folder dialog: type the path into 'Folder:' (id 1152), press 'Select Folder' (id 1).
        Language-independent (control ids instead of texts). If Windows first navigates INTO the typed folder,
        'Select Folder' is pressed again, which then selects the current (= typed) folder."""
        self.folder_dialog_starts.append("(not observable in the exe)")
        window = self.desktop().window(title=title, process=self.pid)
        window.wait("exists visible", timeout=20)

        def press(button_id):
            button = window.child_window(auto_id=button_id, control_type="Button")
            try:
                button.invoke()
            except Exception:
                window.set_focus()
                button.click_input()
        if folder is None:
            press("2")
            return
        edit = window.child_window(auto_id="1152", control_type="Edit")
        edit.wait("exists", timeout=10)
        edit.set_edit_text(str(folder))
        for _attempt in range(3):
            press("1")
            time.sleep(1.0)
            if not window.exists(timeout=0.5):
                return
        raise AssertionError(f"the folder dialog '{title}' did not accept {folder}")

    # ---- actions -------------------------------------------------------------------------------------
    current_source = None

    def button(self, target):
        title, title_re = BUTTONS[target]
        spec = {"title": title} if title else {"title_re": title_re}
        return self.spec.child_window(control_type="Button", **spec)

    def click(self, target, value=""):
        if target not in BUTTONS:
            raise NotSupported(f"click {target!r} is not available for the exe")
        for _ in range(int(value or 1)):
            self.ensure_foreground()
            self.button(target).click_input()
            time.sleep(0.3)
            self.handle_dialogs()

    def open_folder(self, target, value=""):
        self.ensure_foreground()
        start = time.perf_counter()
        self.button("open_folder").click_input()
        if target == "<cancel>":
            self.folder_dialog("Select Image Folder", None)
        else:
            self.folder_dialog("Select Image Folder", self.path(target))
            self.current_source = str(self.path(target))
        self.handle_dialogs()
        self.last_duration = time.perf_counter() - start

    def select_target_folder(self, target, value=""):
        self.ensure_foreground()
        self.button("browse_target").click_input()
        self.folder_dialog("Select Target Base Folder", None if target == "<cancel>" else self.path(target))
        self.handle_dialogs()

    def set_same_folder(self, target, value=""):
        box = self.spec.child_window(title="Use same folder as Step 1 for target folder", control_type="CheckBox")
        checked = box.get_toggle_state() == 1
        if checked != (target == "on"):
            self.ensure_foreground()
            box.click_input()
            time.sleep(0.3)

    def press(self, target, value=""):
        from pywinauto import keyboard
        modifier = ""
        key = target
        if target.startswith("Ctrl+"):
            modifier, key = "^", target[5:]
        spec = modifier + KEYS.get(key, key.lower())
        start = time.perf_counter()
        for _ in range(int(value or 1)):
            self.ensure_foreground()
            keyboard.send_keys(spec, pause=0.05)
            time.sleep(0.25)
            self.handle_dialogs()
        self.last_duration = time.perf_counter() - start

    # ---- checks on the window ------------------------------------------------------------------------
    def label_after(self, prefix):
        names = [t.window_text() for t in self.win.descendants(control_type="Text")]
        if prefix not in names:
            raise AssertionError(f"label {prefix!r} not found in the window")
        index = names.index(prefix)
        return names[index + 1] if index + 1 < len(names) else ""

    def text_of(self, target):
        if target == "status":
            return self.label_after("Last operation:")
        if target == "preview_name":
            return self.label_after("Preview:")
        if target == "source":
            return self.label_after("Source:")
        if target == "mode":
            return self.button("mode").window_text()
        raise NotSupported(f"text of {target!r} cannot be read from the exe")

    def check_text(self, target, value=""):
        actual = self.show(self.text_of(target))
        self.note(actual)
        assert actual == norm(value), f"{target} shows {actual!r}, expected {norm(value)!r}"

    def check_contains(self, target, value):
        actual = self.show(self.text_of(target))
        self.note(actual)
        assert norm(value) in actual, f"{target} shows {actual!r}, expected to contain {norm(value)!r}"

    def check_mode(self, target, value=""):
        text = self.button("mode").window_text()
        self.note(text)
        assert text == f"Mode: {target}", f"mode button shows {text!r}"

    def check_current_image(self, target, value=""):
        self.check_text("preview_name", target)

    # ---- crash safety with the real exe ---------------------------------------------------------------
    def kill_during_sorting(self, target, value):
        """target = source folder, value = '<target folder>, <number of kills>' (see SourceDriver)."""
        target_folder, kill_count = (part.strip() for part in value.split(","))
        rnd = random.Random(20261211)
        kills = []
        for run in range(int(kill_count)):
            self.start_app()
            self.answers.clear()
            self.open_folder(target)
            self.set_same_folder("off")
            self.select_target_folder(target_folder)
            self.click("mode")
            self.click("load_subfolders")
            self.dialogs.clear()
            self.checked_dialogs = 0
            from pywinauto import keyboard
            delay = rnd.uniform(0.3, 2.5)
            start = time.monotonic()
            keys = "123"
            sent = 0
            while time.monotonic() - start < delay:
                if foreground_pid() != self.pid:
                    break
                keyboard.send_keys(keys[sent % 3], pause=0)
                sent += 1
                time.sleep(0.03)
            self.kill_app()
            kills.append(f"{delay:.2f} s / {sent} keys")
            problems = self.integrity_problems(exactly_once=True)
            assert not problems, f"after kill #{run + 1}: " + "; ".join(problems[:10])
        self.restore_registry()
        self.note("killed " + ", ".join(kills) + "; after every kill all files complete and exactly once")

    def final_checks(self):
        return super().final_checks()

    def close(self):
        try:
            if self.win is not None:
                self.close_app()
        except Exception:
            self.kill_app()
        finally:
            if (self.pid and self.process_alive()) or (self.proc and self.proc.poll() is None):
                self.kill_app()
            self.restore_registry()
            self.remove_own_temp_folders()

    def remove_own_temp_folders(self):
        """A killed onefile exe cannot delete its extraction folder %TEMP%\_MEI<n> (~50 MB). Only folders that
        did NOT exist before this test case are removed - never anything else."""
        import shutil
        for folder in mei_folders() - self.mei_before:
            shutil.rmtree(folder, ignore_errors=True)


def exe_check_windows_executable(path):
    """-> (machine, subsystem) from the PE header; raises if not a PE file."""
    data = Path(path).read_bytes()[:4096]
    assert data[:2] == b"MZ", "no MZ header - not a Windows executable"
    offset = int.from_bytes(data[0x3C:0x40], "little")
    assert data[offset:offset + 4] == b"PE\0\0", "no PE signature - not a Windows executable"
    machine = int.from_bytes(data[offset + 4:offset + 6], "little")
    optional = offset + 24
    subsystem = int.from_bytes(data[optional + 68:optional + 70], "little")
    return machine, subsystem
