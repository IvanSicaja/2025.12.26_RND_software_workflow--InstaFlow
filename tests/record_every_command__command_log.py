"""STEP 04 – REAL COMMANDS: command log

Records every command that the app driver executes. Used by all three
test runners for:
    - terminal output (live)
    - HTML report  (one table per test, with keyboard scrolling)
    - JSON output  (machine-readable, for comparison)
"""
from __future__ import annotations

import inspect
import json
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


class CommandLog:
    """Accumulates log entries during a test session."""

    def __init__(self):
        self.entries: List[Dict[str, Any]] = []
        self.listeners: List[Callable] = []
        self.echo: bool = True
        self._test: str = ""
        self._quiet: bool = False

    def begin_test(self, case_id: str, title: str) -> None:
        self._test = case_id
        self._entry("begin_test", f"--- {case_id} {title} ---", "")

    def end_test(self, status: str, message: str = "") -> None:
        self._entry("end_test", f"--- {status} ---", message)
        self._test = ""

    def phase(self, name: str, explanation: str) -> None:
        self._entry("phase", name, explanation=explanation)

    def step(self, text: str) -> None:
        self._entry("step", text, "")

    def log_step(self, kind: str, name: str, values: list) -> None:
        vals = ", ".join(str(v) for v in values) if values else ""
        self._entry(kind, f"{name}: {vals}" if vals else name, "")

    def log_check(self, description: str, actual: Any, expected: Any,
                  status: str) -> None:
        self._entry("check",
                     f"{description}: {actual}",
                     explanation=f"expected {expected} → {status}",
                     result=str(actual))

    @contextmanager
    def quiet(self):
        """Suppress echo temporarily."""
        old = self._quiet
        self._quiet = True
        try:
            yield
        finally:
            self._quiet = old

    def _entry(self, kind: str, command: str, result: str = "",
               explanation: str = "") -> None:
        source = _source()
        entry = {
            "kind": kind,
            "test": self._test,
            "command": command,
            "result": result,
            "explanation": explanation,
            "source": source,
            "time": time.time(),
        }
        self.entries.append(entry)
        for listener in self.listeners:
            try:
                listener(entry)
            except Exception:
                pass
        if self.echo and not self._quiet:
            tag = f"[{kind:>6}]"
            line = f"  {tag}  {command}"
            if result:
                line += f"  →  {result}"
            if explanation:
                line += f"  ({explanation})"
            print(line, flush=True)

    # -----------------------------------------------------------------------
    #  Save
    # -----------------------------------------------------------------------

    def save(self, report_dir: Path) -> None:
        """Save as JSON and HTML in the given directory."""
        report_dir.mkdir(parents=True, exist_ok=True)
        # JSON
        json_path = report_dir / "command_log.json"
        json_path.write_text(
            json.dumps(self.entries, indent=2, default=str),
            encoding="utf-8")
        # HTML
        html_path = report_dir / "command_log.html"
        html_path.write_text(self._to_html(), encoding="utf-8")

    def _to_html(self) -> str:
        rows = []
        for e in self.entries:
            kind = e["kind"]
            if kind in ("begin_test", "end_test", "phase"):
                cls = "phase"
            elif kind == "check":
                cls = "pass" if "PASS" in e.get("explanation", "") else "fail"
            else:
                cls = "cmd"
            rows.append(
                f"<tr class='{cls}'>"
                f"<td>{_esc(e['test'])}</td>"
                f"<td>{_esc(e['command'])}</td>"
                f"<td>{_esc(e['result'])}</td>"
                f"<td>{_esc(e['explanation'])}</td>"
                f"<td class='src'>{_esc(e['source'])}</td>"
                f"</tr>")
        return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>InstaFlow – Command Log</title>
<style>
body {{ font-family: Segoe UI, Arial, sans-serif; margin: 16px; }}
table {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
td, th {{ border: 1px solid #ccc; padding: 4px 8px; vertical-align: top; }}
th {{ background: #eee; position: sticky; top: 0; }}
.phase td {{ background: #e3f2fd; font-weight: bold; }}
.pass td:nth-child(4) {{ color: #1f7a3a; }}
.fail td {{ background: #ffebee; }}
.fail td:nth-child(4) {{ color: #b3261e; font-weight: bold; }}
.src {{ color: #999; font-size: 11px; }}
</style>
<h1>InstaFlow – Command Log</h1>
<p>Use &larr; &rarr; to scroll sideways.</p>
<table><tr><th>Test</th><th>Command</th><th>Result</th><th>Explanation</th><th>Source</th></tr>
{''.join(rows)}
</table>
{KEYS_SCRIPT}
</html>"""


# HTML keyboard scrolling script
KEYS_SCRIPT = """<script>
document.addEventListener('keydown', function(e) {
  if (e.key === 'ArrowLeft')  window.scrollBy(-200, 0);
  if (e.key === 'ArrowRight') window.scrollBy(200, 0);
});
</script>"""


def _esc(text: str) -> str:
    """Escape HTML special characters."""
    import html
    return html.escape(str(text)) if text else ""


def _source() -> str:
    """Walk the stack to find the caller outside this module."""
    this_file = Path(__file__).resolve()
    for frame_info in inspect.stack()[2:]:
        caller = Path(frame_info.filename).resolve()
        if caller != this_file:
            return f"{caller.name}:{frame_info.lineno}"
    return ""


# ---------------------------------------------------------------------------
#  call() – execute a method and log the command + result
# ---------------------------------------------------------------------------

def call(obj: Any, method_name: str, *args: Any,
         explanation: str = "") -> Any:
    """Call obj.method_name(*args), log it, return the result."""
    method = getattr(obj, method_name)
    cmd = f"{short(obj)}.{method_name}({format_args(args)})"
    result = method(*args)
    LOG._entry("command", cmd, result=short(result),
               explanation=explanation)
    return result


def short(value: Any) -> str:
    """Short, safe representation of a value."""
    if value is None:
        return ""
    s = str(value)
    if len(s) > 120:
        s = s[:117] + "..."
    return s


def format_args(args: tuple) -> str:
    return ", ".join(repr(a) if isinstance(a, str) else str(a) for a in args)


# ---------------------------------------------------------------------------
#  Singleton
# ---------------------------------------------------------------------------

LOG = CommandLog()
