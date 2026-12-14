"""Proves that publish/python-windows/InstaFlow.exe contains exactly the program code of main/python/main.py.

How: the exe is a PyInstaller "onefile" bundle. Its archive (CArchive, at the end of the exe) holds the
entry script "main" as a compiled Python code object. This module reads that archive (pure Python,
no PyInstaller needed), loads the code object and compares it - recursively, every function and
class - with main.py compiled by the same Python version: byte code, constants, names, line numbers.

Same Python minor version as the exe (e.g. 3.11)   -> exact comparison in this process
other version                                      -> the comparison is repeated by a matching Python
                                                      (Windows: "py -3.11", else "python3.11"), if installed
no matching Python                                 -> clear failure message what to install

Only reads files. Never changes the exe or the source.
Usage alone:  python build_verification.py <InstaFlow.exe> <main.py>
"""
import json
import marshal
import shutil
import struct
import subprocess
import sys
import types
import zlib
from pathlib import Path

MAGIC = b"MEI\014\013\012\013\016"
COOKIE = struct.Struct("!8sIIII64s")


def read_archive(exe_path):
    """-> (toc {name: (offset, compressed length, length, compressed flag, type)}, python version, python dll, data)"""
    data = Path(exe_path).read_bytes()
    position = data.rfind(MAGIC)
    if position < 0:
        raise ValueError("not a PyInstaller executable (no CArchive cookie found)")
    _magic, package_length, toc_offset, toc_length, python_version, python_lib = COOKIE.unpack_from(data, position)
    start = position + COOKIE.size - package_length
    toc, pointer, end = {}, start + toc_offset, start + toc_offset + toc_length
    while pointer < end:
        (entry_length,) = struct.unpack_from("!I", data, pointer)
        offset, compressed_length, length, compressed, kind = struct.unpack_from("!IIIBc", data, pointer + 4)
        name = data[pointer + 18:pointer + entry_length].rstrip(b"\0").decode("utf-8")
        toc[name] = (start + offset, compressed_length, length, compressed, kind.decode())
        pointer += entry_length
    return toc, python_version, python_lib.rstrip(b"\0").decode(), data


def entry_script(exe_path):
    """-> (name, raw marshal bytes, (major, minor)) of the app's entry script inside the exe."""
    toc, version, _lib, data = read_archive(exe_path)
    scripts = [n for n, e in toc.items() if e[4] == "s" and not n.startswith("pyi")]
    if not scripts:
        raise ValueError("no entry script found in the exe")
    name = scripts[-1]
    offset, compressed_length, _length, compressed, _ = toc[name]
    raw = data[offset:offset + compressed_length]
    raw = zlib.decompress(raw) if compressed else raw
    major, minor = (version // 100, version % 100) if version >= 100 else (version // 10, version % 10)
    return name, raw, (major, minor)


def fingerprint(code):
    """Everything that makes up the program, recursively. Set constants are compared sorted,
    because their order changes with every Python start (hash randomisation)."""
    constants = []
    for const in code.co_consts:
        if isinstance(const, types.CodeType):
            constants.append(fingerprint(const))
        elif isinstance(const, (set, frozenset)):
            constants.append(("set", tuple(sorted(map(repr, const)))))
        else:
            constants.append((type(const).__name__, repr(const)))
    return (code.co_name, code.co_qualname if hasattr(code, "co_qualname") else "", code.co_firstlineno,
            code.co_code, tuple(constants), code.co_names, code.co_varnames, code.co_freevars, code.co_cellvars,
            getattr(code, "co_linetable", b""), getattr(code, "co_exceptiontable", b""), code.co_flags)


def first_difference(a, b, path="<module>"):
    for (name, x), y in zip(((n, getattr(a, n)) for n in ("co_firstlineno", "co_names", "co_varnames", "co_code")),
                            (getattr(b, n) for n in ("co_firstlineno", "co_names", "co_varnames", "co_code"))):
        if x != y:
            if name in ("co_names", "co_varnames"):
                only_exe = sorted(set(x) - set(y))[:6]
                only_source = sorted(set(y) - set(x))[:6]
                return (f"{path} (line {a.co_firstlineno}): names differ - only in the exe: {only_exe or '-'}, "
                        f"only in main.py: {only_source or '-'}")
            return f"{path} (line {a.co_firstlineno}): {name} differs"
    inner_a = [c for c in a.co_consts if isinstance(c, types.CodeType)]
    inner_b = [c for c in b.co_consts if isinstance(c, types.CodeType)]
    if [c.co_name for c in inner_a] != [c.co_name for c in inner_b]:
        return f"{path}: functions/classes differ: exe {[c.co_name for c in inner_a]} vs source {[c.co_name for c in inner_b]}"
    for x, y in zip(inner_a, inner_b):
        if fingerprint(x) != fingerprint(y):
            return first_difference(x, y, f"{path}.{x.co_name}")
    return f"{path}: constants differ"


def compare_here(exe_path, source_path):
    name, raw, version = entry_script(exe_path)
    if sys.version_info[:2] != version:
        raise RuntimeError(f"needs Python {version[0]}.{version[1]}")
    embedded = marshal.loads(raw)
    compiled = compile(Path(source_path).read_bytes(), embedded.co_filename, "exec", dont_inherit=True, optimize=0)
    same = fingerprint(embedded) == fingerprint(compiled)
    return {"match": same, "python": f"{version[0]}.{version[1]}", "entry": name,
            "detail": "identical program code" if same else first_difference(embedded, compiled)}


def verify(exe_path, source_path):
    """-> dict(match, python, entry, detail, method). Runs a matching Python if needed."""
    _name, _raw, version = entry_script(exe_path)
    wanted = f"{version[0]}.{version[1]}"
    if sys.version_info[:2] == version:
        result = compare_here(exe_path, source_path)
        result["method"] = f"compared in this Python {wanted}"
        return result
    candidates = [["py", f"-{wanted}"]] if shutil.which("py") else []
    if shutil.which(f"python{wanted}"):
        candidates.append([f"python{wanted}"])
    for command in candidates:
        try:
            out = subprocess.run(command + [__file__, str(exe_path), str(source_path)], capture_output=True,
                                 text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if out.returncode in (0, 1) and out.stdout.strip().startswith("{"):
            result = json.loads(out.stdout)
            result["method"] = f"compared by {' '.join(command)} (exe was built with Python {wanted})"
            return result
    raise RuntimeError(f"the exe was built with Python {wanted}; run the tests with Python {wanted} or install it "
                       f"(the Windows launcher 'py -{wanted}' is used automatically)")


if __name__ == "__main__":
    outcome = compare_here(sys.argv[1], sys.argv[2])
    print(json.dumps(outcome))
    sys.exit(0 if outcome["match"] else 1)
