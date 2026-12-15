"""Data safety for the test run: the app under test can only touch files inside its sandbox.

The InstaFlow module is loaded once by the tests. Its global names `os`, `shutil` and `open` are
replaced by guarded versions (only inside that module - nothing else in Python is changed):

    shutil.copy2 / copy / move / rmtree      allowed only inside the folders the app was given
    os.remove / unlink / rename / replace / makedirs / mkdir / rmdir
    open(..., "w" / "a" / "x" / "+")

"Folders the app was given" = the source folder opened in the app and the effective target folder,
and only if both lie inside the sandbox of the running test case. Anything else raises
SafetyViolation BEFORE the file system is touched and is recorded; the test case then fails.

The guard also records every deletion and can simulate I/O failures (for the error-handling tests):
    fail_next_copy        the next copy raises OSError(ENOSPC) before any byte is written
    fail_next_rename      the next folder rename raises PermissionError before anything is renamed
    fail_next_delete      the next delete raises PermissionError before anything is deleted
    fail_next_move_delete the next move behaves like a move to another drive (copy, then delete the
                          original) and the final delete fails - the worst case for data safety
"""
import errno
import os
import shutil
from pathlib import Path


class SafetyViolation(RuntimeError):
    pass


def _inside(path, root):
    try:
        Path(os.path.realpath(path)).relative_to(Path(os.path.realpath(root)))
        return True
    except ValueError:
        return False


class Guard:
    def __init__(self, sandbox: Path):
        self.sandbox = Path(sandbox)
        self.window = None                 # the ImageSorterApp under test (set by the driver)
        self.violations = []               # [(operation, path)]
        self.deleted = []                  # [(absolute path, sha256)] removed by the app
        self.operations = []               # [(operation, src, dst)] every file operation of the app
        self.fail_next_copy = False
        self.fail_next_move_delete = False
        self.fail_next_delete = False
        self.fail_next_rename = False

    # -- which folders may the app touch right now? -------------------------------------------
    def allowed_roots(self):
        roots = []
        if self.window is not None:
            for folder in (self.window.current_folder, self.window.get_effective_target_folder()):
                if folder and _inside(folder, self.sandbox):
                    roots.append(folder)
        return roots

    def check(self, operation, *paths):
        roots = self.allowed_roots()
        for path in paths:
            if not any(_inside(path, root) for root in roots):
                self.violations.append((operation, str(path)))
                raise SafetyViolation(f"BLOCKED {operation} outside the allowed folders: {path}")


class GuardedShutil:
    """Stands in for the module `shutil` inside the app module."""

    def __init__(self, guard: Guard):
        self._guard = guard

    def __getattr__(self, name):
        return getattr(shutil, name)

    def copy2(self, src, dst, **kwargs):
        self._guard.check("copy", dst)
        self._guard.operations.append(("copy", str(src), str(dst)))
        if self._guard.fail_next_copy:
            self._guard.fail_next_copy = False
            raise OSError(errno.ENOSPC, "No space left on device (simulated by the test)", str(dst))
        return shutil.copy2(src, dst, **kwargs)

    copy = copy2

    def move(self, src, dst, **kwargs):
        self._guard.check("move", src, dst)
        self._guard.operations.append(("move", str(src), str(dst)))
        if self._guard.fail_next_move_delete:
            self._guard.fail_next_move_delete = False
            # what shutil.move does between two drives: copy everything, then delete the original
            shutil.copy2(src, dst)
            raise PermissionError(errno.EACCES, "The file is used by another process (simulated by the test)", str(src))
        return shutil.move(src, dst, **kwargs)

    def rmtree(self, path, *args, **kwargs):
        self._guard.check("rmtree", path)
        return shutil.rmtree(path, *args, **kwargs)


class GuardedOs:
    """Stands in for the module `os` inside the app module (os.path, os.walk, ... unchanged)."""

    def __init__(self, guard: Guard):
        self._guard = guard

    def __getattr__(self, name):
        return getattr(os, name)

    def remove(self, path, *args, **kwargs):
        self._guard.check("delete", path)
        if self._guard.fail_next_delete:
            self._guard.fail_next_delete = False
            raise PermissionError(13, "Access is denied - file is read-only (simulated by the test)", str(path))
        from data_factory import sha256_file
        fingerprint = sha256_file(path) if os.path.isfile(path) else ""
        os.remove(path, *args, **kwargs)
        self._guard.deleted.append((os.path.realpath(path), fingerprint))
        self._guard.operations.append(("delete", str(path), ""))

    unlink = remove

    def rename(self, src, dst, *args, **kwargs):
        window = self._guard.window
        source = os.path.realpath(window.current_folder) if window is not None and window.current_folder else None
        if (source and os.path.realpath(src) == source and _inside(src, self._guard.sandbox)
                and os.path.realpath(dst) == source + "_SORTED"):
            # the one rename outside the allowed folders: "Mark Folder as Sorted" (folder -> folder_SORTED)
            self._guard.operations.append(("rename folder", str(src), str(dst)))
            if self._guard.fail_next_rename:
                self._guard.fail_next_rename = False
                raise PermissionError(13, "The folder is used by another process (simulated by the test)", str(src))
            return os.rename(src, dst, *args, **kwargs)
        self._guard.check("rename", src, dst)
        return os.rename(src, dst, *args, **kwargs)

    def replace(self, src, dst, *args, **kwargs):
        self._guard.check("replace", src, dst)
        return os.replace(src, dst, *args, **kwargs)

    def makedirs(self, path, *args, **kwargs):
        self._guard.check("create folder", path)
        self._guard.operations.append(("mkdir", str(path), ""))
        return os.makedirs(path, *args, **kwargs)

    def mkdir(self, path, *args, **kwargs):
        self._guard.check("create folder", path)
        return os.mkdir(path, *args, **kwargs)

    def rmdir(self, path, *args, **kwargs):
        self._guard.check("delete folder", path)
        return os.rmdir(path, *args, **kwargs)


def guarded_open(guard: Guard):
    import builtins

    def _open(file, mode="r", *args, **kwargs):
        if any(flag in mode for flag in "wax+"):
            guard.check(f"write file ({mode})", file)
        return builtins.open(file, mode, *args, **kwargs)
    return _open


def install(module, guard: Guard):
    """Replace os / shutil / open inside the app module. Returns a function that undoes it."""
    saved = {name: module.__dict__.get(name) for name in ("os", "shutil", "open")}
    module.os = GuardedOs(guard)
    module.shutil = GuardedShutil(guard)
    module.open = guarded_open(guard)

    def uninstall():
        for name, value in saved.items():
            if value is None:
                module.__dict__.pop(name, None)
            else:
                setattr(module, name, value)
    return uninstall
