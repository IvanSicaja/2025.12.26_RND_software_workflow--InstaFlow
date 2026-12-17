"""Builds the HTML reports of the InstaFlow test automation (run_tests.py and a direct pytest run call this).

Every test run gets its OWN folder - nothing is ever overwritten or deleted (history):

07_reports/
├── 01_report-pytest/
│   ├── report.html                         HISTORY: all runs, changes since the previous run, results side by side
│   └── runs/
│       └── 2026-12-16_10-53-12_full/       one folder per run (time stamp + scenario)
│           ├── 2026-12-16_10-53-12_report.html                 detailed report of this run (every step)
│           ├── 2026-12-16_10-53-12_python-desktop_02_full.xml  raw result (JUnit XML incl. step log)
│           ├── 2026-12-16_10-53-12_summary.json                compact result (used by history + comparison)
│           ├── 2026-12-16_10-53-12_environment.json            test record (who, where, versions, fingerprints)
│           ├── 2026-12-16_10-53-12_app-under-test.txt          tested files with SHA-256
│           ├── 2026-12-16_10-53-12_coverage.json / _coverage/  code coverage of main.py (only via run_tests.py)
│           └── 2026-12-16_10-53-12_console.txt                 console output
├── 02_report-gherkin … 05_report-selenium/  same structure as soon as such tests exist
└── 06_report-comparison/comparison-report.html   latest results of every tool side by side

A tool takes part in the history and comparison as soon as its run folders contain a *_summary.json
(format: see summarize()). Tools without results are listed with "no test results yet".

Rebuild all reports from the existing results:   python make_reports.py
"""
import getpass
import hashlib
import html
import json
import platform
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from importlib import metadata
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]
ROOT = TESTS.parents[1]
REPORTS = TESTS / "07_reports"
REPORT = REPORTS / "01_report-pytest"
RUNS = REPORT / "runs"
SUITE = TESTS / "01_pytest" / "python-desktop"
RUN_ID = re.compile(r"python-desktop_(?P<number>\d\d)_(?P<scenario>smoke|full)$")
SCENARIO_NUMBER = {"smoke": "01", "full": "02"}
TOOLS = [  # report folder, tool name, test folder (for the "no tests yet" note)
    ("01_report-pytest", "pytest", "01_pytest"),
    ("02_report-gherkin", "Gherkin (pytest-bdd)", "02_gherkin"),
    ("03_report-robot", "Robot Framework", "03_robot"),
    ("04_report-playwright", "Playwright", "04_playwright"),
    ("05_report-selenium", "Selenium", "05_selenium"),
]
MATRIX_RUNS = 20          # how many runs the side-by-side matrix shows (all runs are listed in the run table)
PLACEHOLDER_MARK = "<!-- instaflow-placeholder-report -->"
ICON = {"passed": "✔", "failed": "✘", "skipped": "–", "not executed": "○", "known defect": "⚠"}
PACKAGES = ["pytest", "pytest-cov", "coverage", "PyQt6", "PyQt6-Qt6", "rawpy", "numpy", "Pillow", "openpyxl",
            "pywinauto"]
TEST_OBJECTS = {"source": ROOT / "main" / "python" / "main.py", "exe": ROOT / "publish" / "python-windows" / "InstaFlow.exe"}
CHECKS_PREFIX = "check_"

sys.path.insert(0, str(SUITE))


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# 0) Test record (environment_<scenario>.json)
# ---------------------------------------------------------------------------
def write_environment(scenario, started, report_folder=REPORT, prefix=""):
    versions = {}
    for package in PACKAGES:
        try:
            versions[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            pass
    from specification import SPEC_FILE, SRS_FILE
    record = {
        "scenario": scenario, "started": started,
        "finished": datetime.now().astimezone().isoformat(timespec="seconds"),
        "tester": getpass.getuser(), "computer": platform.node(), "operating_system": platform.platform(),
        "python": platform.python_version(), "packages": versions,
        "test_objects": {name: {"file": path.relative_to(ROOT).as_posix(),
                                "sha256": sha256(path) if path.exists() else "missing",
                                "size": path.stat().st_size if path.exists() else 0}
                         for name, path in TEST_OBJECTS.items()},
        "specifications": {p.relative_to(ROOT).as_posix(): sha256(p) for p in (SPEC_FILE, SRS_FILE) if p.exists()},
    }
    text = json.dumps(record, indent=2, ensure_ascii=False)
    lead = f"{prefix}_" if prefix else ""
    (report_folder / f"{lead}environment.json").write_text(text, encoding="utf-8")
    (report_folder / f"{lead}app-under-test.txt").write_text(
        "\n".join(f"{name}: {o['file']}  (SHA-256 {o['sha256']})" for name, o in record["test_objects"].items()) + "\n",
        encoding="utf-8")


# ---------------------------------------------------------------------------
# 1) Read the results
# ---------------------------------------------------------------------------
def step_lines(text):
    steps = []
    for line in (text or "").splitlines():
        if "STEP {" in line:
            try:      # first JSON object of the line; anything a background thread printed after it is ignored
                steps.append(json.JSONDecoder().raw_decode(line[line.index("STEP {") + 5:])[0])
            except ValueError:
                pass
    return steps


def read_junit(path):
    tests = []
    for case in ET.parse(path).getroot().iter("testcase"):
        problem = case.find("failure")
        if problem is None:
            problem = case.find("error")
        skipped = case.find("skipped")
        message = ""
        if problem is not None:
            status = "failed"
            message = problem.get("message") or (problem.text or "")
        elif skipped is not None:
            message = skipped.get("message") or ""
            status = "known defect" if (skipped.get("type") == "pytest.xfail" or "known defect" in message) else "skipped"
        else:
            status = "passed"
        name = case.get("name", "")
        match = re.search(r"\[(.*)\]$", name)
        title = match[1] if match else name
        # pytest writes non-ASCII characters of test ids as \uXXXX escapes: show the real characters
        title = re.sub(r"\\u([0-9a-fA-F]{4})|\\x([0-9a-fA-F]{2})",
                       lambda m: chr(int(m[1] or m[2], 16)), title)
        if "testware" in name:
            title = "TW-01 Testware: specification complete, consistent and traceable"
        tc = re.match(r"^(TC-\d+|TW-\d+)\s*(.*)$", title)
        tests.append({"name": name, "tc": tc[1] if tc else "", "title": tc[2] if tc else title, "status": status,
                      "seconds": float(case.get("time") or 0), "message": message.strip(),
                      "steps": step_lines(case.findtext("system-out"))})
    return tests


def _json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def read_runs(report_folder):
    """The run(s) whose JUnit XML lies directly in report_folder (a run folder: exactly one)."""
    runs = []
    for path in sorted(report_folder.glob("*python-desktop_*.xml")):
        match = RUN_ID.search(path.stem)
        if not match:
            continue
        scenario = match["scenario"]
        cov_files = [p for p in report_folder.glob("*coverage*.json")
                     if p.is_file() and (p.name.endswith(f"coverage_{scenario}.json") or p.name.endswith("_coverage.json"))]
        env_files = sorted(report_folder.glob(f"*environment_{scenario}.json")) or sorted(report_folder.glob("*environment.json"))
        cov_dirs = [p for p in report_folder.glob("*coverage*") if p.is_dir() and (p / "index.html").exists()
                    and (scenario in p.name or p.name.endswith("_coverage"))]
        try:
            tests = read_junit(path)
        except ET.ParseError:                          # an interrupted run: XML incomplete
            tests = []
        runs.append({"scenario": scenario, "number": match["number"], "tests": tests,
                     "coverage": _json(cov_files[0]).get("totals", {}) if cov_files else {},
                     "environment": _json(env_files[0]) if env_files else {}, "raw": path.name,
                     "time": datetime.fromtimestamp(path.stat().st_mtime),
                     "coverage_html": f"{cov_dirs[0].name}/index.html" if cov_dirs else ""})
    return sorted(runs, key=lambda run: run["number"])


def overall(tests):
    if any(t["status"] == "failed" for t in tests):
        return "failed"
    if tests and all(t["status"] in ("passed", "known defect") for t in tests):
        return "passed"
    return "skipped" if tests else "not executed"


# ---------------------------------------------------------------------------
# 2) HTML building blocks (layout of the original report)
# ---------------------------------------------------------------------------
STYLE = """
:root { --text:#1c2730; --muted:#5b6b78; --line:#d5dde3; --bg:#f6f8fa; --card:#fff; --head:#eef2f5;
        --pass:#1b6b2c; --pass-bg:#e3f4e6; --fail:#9b1c13; --fail-bg:#fbe4e2; --skip:#6b6b6b; --skip-bg:#f1f1f1;
        --focus:#0b6e8a; }
* { box-sizing: border-box; }
body { font: 14px/1.45 "Segoe UI", system-ui, sans-serif; margin: 0; padding: 20px 24px 40px; color: var(--text); background: var(--bg); }
h1 { font-size: 22px; margin: 0 0 4px; } h2 { font-size: 17px; margin: 28px 0 8px; } h3 { font-size: 15px; margin: 18px 0 6px; }
.muted { color: var(--muted); } a { color: var(--focus); }
table { border-collapse: collapse; background: var(--card); margin: 6px 0 12px; }
th, td { border: 1px solid var(--line); padding: 5px 9px; text-align: left; vertical-align: top; }
th { background: var(--head); font-weight: 600; }
td.passed, span.passed { background: var(--pass-bg); color: var(--pass); }
td.failed, span.failed { background: var(--fail-bg); color: var(--fail); font-weight: 600; }
td.skipped, span.skipped, span.not-executed { background: var(--skip-bg); color: var(--skip); }
td.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.app { display: inline-block; padding: 2px 8px; border-radius: 4px; font-weight: 600; }
.app.correct { background: var(--pass-bg); color: var(--pass); } .app.app-with-errors { background: #fdf0d5; color: #8a5a00; }
pre { margin: 0; white-space: pre-wrap; word-break: break-word; font: 12px Consolas, monospace; }
code, .mono { font: 12.5px Consolas, monospace; }
.meta td:first-child { font-weight: 600; background: var(--head); white-space: nowrap; }
.toolbar { position: sticky; top: 0; z-index: 5; background: var(--bg); padding: 8px 0; border-bottom: 1px solid var(--line);
           display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.toolbar button { font: inherit; padding: 4px 10px; border: 1px solid var(--line); border-radius: 4px; background: var(--card); cursor: pointer; }
.toolbar button[aria-pressed="true"] { background: var(--focus); color: #fff; border-color: var(--focus); }
.toolbar .keys { margin-left: auto; color: var(--muted); font-size: 12px; }
kbd { border: 1px solid var(--line); border-bottom-width: 2px; border-radius: 3px; padding: 0 4px; background: var(--card); font-size: 11px; }
details.tc { background: var(--card); border: 1px solid var(--line); border-left: 5px solid var(--line); border-radius: 4px; margin: 6px 0; }
details.tc.passed { border-left-color: #3c9a52; } details.tc.failed { border-left-color: #c62f22; } details.tc.skipped { border-left-color: #999; }
details.tc > summary { cursor: pointer; padding: 7px 10px; display: grid; grid-template-columns: 92px 64px 1fr 72px 90px 70px;
                       gap: 10px; align-items: center; list-style: none; }
details.tc > summary::-webkit-details-marker { display: none; }
details.tc > summary::before { content: "▸"; position: absolute; margin-left: -8px; color: var(--muted); }
details.tc[open] > summary::before { content: "▾"; }
details.tc > summary:focus-visible, .cmp-toggle:focus-visible { outline: 3px solid var(--focus); outline-offset: 1px; }
details.tc[open] > summary { border-bottom: 1px solid var(--line); background: var(--head); }
.pill { white-space: nowrap; display: inline-block; padding: 1px 8px; border-radius: 10px; font-weight: 600; font-size: 12px; text-align: center; }
.body { padding: 8px 10px 10px; overflow-x: auto; }
.steps { width: 100%; font-size: 13px; }
.steps td { word-break: break-word; }
.steps tr.failed td { background: var(--fail-bg); }
.steps tr.not-executed td { color: var(--skip); background: #fafafa; }
.steps tr.group td { background: #f0f4f8; font-weight: 600; }
.steps tr.sub td:nth-child(2) { padding-left: 26px; }
.steps tr.message td { background: #fff7f6; }
.exp { color: var(--pass); } .act-bad { color: var(--fail); font-weight: 600; }
.empty { color: var(--muted); font-style: italic; }
body[data-filter="failed"] details.tc:not(.failed) { display: none; }
body[data-filter="failed"] tr.cmp-row:not(.has-failed), body[data-filter="failed"] tr.cmp-row:not(.has-failed) + tr.cmp-detail { display: none; }
.cmp-toggle { white-space: nowrap; font: inherit; font-weight: 600; background: none; border: 0; padding: 0; cursor: pointer; color: var(--focus); }
tr.cmp-detail > td { background: #fbfcfd; padding: 6px; }
.cmp-steps { font-size: 12px; max-height: 340px; overflow: auto; }
.cmp-steps div { padding: 1px 0; border-bottom: 1px dotted #e3e8ec; }
.cmp-steps .f { background: var(--fail-bg); color: var(--fail); }
.cmp-steps .n { color: var(--skip); }
@media print { .toolbar { display: none; } body { background: #fff; } details.tc { break-inside: avoid; } }
"""
EXTRA_STYLE = """
td.known-defect, span.known-defect, .pill.known-defect { background: #fdf0d5; color: #8a5a00; }
details.tc.known-defect { border-left-color: #d79b00; }
.kpi { display: flex; flex-wrap: wrap; gap: 10px; margin: 8px 0 14px; }
.kpi div { background: var(--card); border: 1px solid var(--line); border-radius: 6px; padding: 8px 14px; min-width: 150px; }
.kpi b { display: block; font-size: 20px; }
.bar { display: inline-block; height: 9px; border-radius: 5px; background: #3c9a52; vertical-align: middle; }
.bar.low { background: #c62f22; } .bar.mid { background: #d79b00; }
td.cov { white-space: nowrap; }
.matrix td { text-align: center; } .matrix td:first-child, .matrix td:nth-child(2) { text-align: left; }
.bar.neutral { background: #7b8a97; }
details.tc > summary { grid-template-columns: 132px 64px 1fr 92px 90px 70px; }
.scroll { overflow-x: auto; max-width: 100%; }
table.history td, table.history th.run { text-align: center; min-width: 46px; }
table.history th.run { font-size: 11px; white-space: nowrap; }
td.changed { outline: 2px solid #1f3a5f; outline-offset: -3px; font-weight: bold; }
tr.disagree td { background: #fdf0d5; }
tr.total td { border-bottom: 2px solid var(--line); }
"""
SCRIPT = """
const tcItems = () => [...document.querySelectorAll('details.tc, button.cmp-toggle')].filter(e => e.offsetParent !== null);
const handle = el => el.tagName === 'DETAILS' ? el.querySelector('summary') : el;
function setOpen(el, open) {
  if (el.tagName === 'DETAILS') { el.open = open; return; }
  el.setAttribute('aria-expanded', open); document.getElementById(el.dataset.target).hidden = !open;
  el.textContent = (open ? '▾ ' : '▸ ') + el.textContent.slice(2);
}
function isOpen(el) { return el.tagName === 'DETAILS' ? el.open : el.getAttribute('aria-expanded') === 'true'; }
document.addEventListener('click', e => {
  const b = e.target.closest('button.cmp-toggle'); if (b) setOpen(b, !isOpen(b));
  const a = e.target.closest('button[data-action], button[data-filter]'); if (!a) return;
  const all = [...document.querySelectorAll('details.tc, button.cmp-toggle')];
  if (a.dataset.action === 'expand') all.forEach(x => setOpen(x, true));
  if (a.dataset.action === 'collapse') all.forEach(x => setOpen(x, false));
  if (a.dataset.action === 'expand-failed') all.forEach(x => setOpen(x, x.closest('.failed, .has-failed') !== null));
  if (a.dataset.filter) {
    document.body.dataset.filter = a.dataset.filter;
    document.querySelectorAll('button[data-filter]').forEach(x => x.setAttribute('aria-pressed', x === a));
  }
});
document.addEventListener('keydown', e => {
  const el = document.activeElement; if (!el) return;
  const item = el.tagName === 'SUMMARY' ? el.parentElement : el.classList.contains('cmp-toggle') ? el : null;
  if (!item) return;
  const list = tcItems(), i = list.indexOf(item), go = x => x && handle(x).focus();
  if (e.key === 'ArrowDown') go(list[i + 1]);
  else if (e.key === 'ArrowUp') go(list[i - 1]);
  else if (e.key === 'ArrowRight') setOpen(item, true);
  else if (e.key === 'ArrowLeft') setOpen(item, false);
  else if (e.key === 'Home') go(list[0]);
  else if (e.key === 'End') go(list[list.length - 1]);
  else return;
  e.preventDefault();
});
let printState = [];
window.addEventListener('beforeprint', () => { printState = tcItems().map(x => [x, isOpen(x)]); printState.forEach(([x]) => setOpen(x, true)); });
window.addEventListener('afterprint', () => printState.forEach(([x, o]) => setOpen(x, o)));
window.addEventListener('load', () => { const f = tcItems()[0]; if (f) handle(f).focus({preventScroll: true}); });
"""
TOOLBAR = ("<div class='toolbar' role='toolbar' aria-label='Report view'>"
           "<button data-action='expand'>Expand all</button><button data-action='collapse'>Collapse all</button>"
           "<button data-action='expand-failed'>Expand failed</button>"
           "<button data-filter='all' aria-pressed='true'>Show all</button>"
           "<button data-filter='failed' aria-pressed='false'>Failed only</button>"
           "<span class='keys'><kbd>↑</kbd> <kbd>↓</kbd> next / previous test case · <kbd>→</kbd> open · "
           "<kbd>←</kbd> close · <kbd>Home</kbd> <kbd>End</kbd> first / last · <kbd>Tab</kbd> next control</span></div>")


def esc(value):
    return html.escape(str(value if value is not None else ""))


def page(title, body):
    generated = datetime.now().astimezone().isoformat(timespec="seconds")
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{esc(title)}</title><style>{STYLE}{EXTRA_STYLE}</style></head><body data-filter='all'>{body}"
            f"<p class='muted'>Generated {generated} by tests/01_testware/06_run-tests/make_reports.py "
            f"from the raw result files in this folder (unchanged originals).</p>"
            f"<script>{SCRIPT}</script></body></html>")


def css(status):
    return status.replace(" ", "-")


def cell(status, text=""):
    return f"<td class='{css(status)}'>{ICON.get(status, '')} {esc(text)}</td>"


def pill(status):
    return f"<span class='pill {css(status)}'>{ICON.get(status, '')} {esc(status)}</span>"


def shown(value, is_check=False):
    if value == "" and is_check:
        return "<span class='empty'>(empty)</span>"
    return f"<span class='mono'>{esc(value)}</span>"


def percent_bar(value, neutral=False):
    level = "neutral" if neutral else "" if value >= 0.8 else "mid" if value >= 0.5 else "low"
    return f"<span class='bar {level}' style='width:{max(2, int(value * 80))}px'></span> {value:.0%}"


# ---------------------------------------------------------------------------
# 3) Report sections
# ---------------------------------------------------------------------------
def step_table(test):
    if not test["steps"]:
        return "<p class='muted'>No step details recorded for this test.</p>"
    rows = ["<table class='steps'><tr><th>#</th><th>Step / command</th><th>Element</th><th>Input value</th>"
            "<th>Expected</th><th>Actual</th><th>Result</th><th>Time</th><th>Verifies</th></tr>"]
    for s in test["steps"]:
        status = s.get("status", "not executed")
        action = s.get("action", "")
        is_check = action.startswith(CHECKS_PREFIX) or action in ("auto", "coverage") or bool(s.get("expected"))
        text = f"auto: {s.get('target')}" if action == "auto" else action
        target = "" if action == "auto" else s.get("target", "")
        rows.append(
            f"<tr class='{css(status)}'><td class='num'>{esc(s.get('step', ''))}</td><td class='mono'>{esc(text)}</td>"
            f"<td class='mono'>{esc(target)}</td><td>{shown(s.get('value', '')) if not is_check else ''}</td>"
            f"<td class='exp'>{shown(s.get('expected', ''), is_check) if is_check else ''}</td>"
            f"<td class='{'act-bad' if status == 'failed' else ''}'>{shown(s.get('actual', '')) if status != 'not executed' else ''}</td>"
            f"<td>{pill(status)}</td>"
            f"<td class='num' title='started {esc(s.get('started', ''))}'>"
            f"{'–' if status == 'not executed' else format(float(s.get('duration') or 0), '.3f') + ' s'}</td>"
            f"<td class='mono'>{esc(s.get('criterion') or '')}</td></tr>")
        if s.get("message") and status in ("failed", "skipped"):
            rows.append(f"<tr class='message'><td></td><td colspan='8'><b>{'Failure' if status == 'failed' else 'Reason'}:</b>"
                        f"<pre>{esc(s['message'])}</pre></td></tr>")
    rows.append("</table>")
    return "".join(rows)


def test_details(test, info):
    steps = [s for s in test["steps"] if s.get("action") != "coverage"]
    done = sum(s.get("status") == "passed" for s in steps)
    extra = ""
    if info.get("known_defect"):
        extra += f"<p><b>Known defect:</b> {esc(info['known_defect'])}</p>"
    fails = [s for s in steps if s.get("status") == "failed"]
    if test["status"] in ("failed", "known defect") and fails:
        f = fails[0]
        extra += (f"<p><b>First failed step {esc(f.get('step'))}:</b> <span class='mono'>{esc(f.get('action'))} {esc(f.get('target'))}</span> – "
                  f"<span class='act-bad'>{esc((f.get('message') or '')[:400])}</span></p>")
    elif test["status"] == "failed" and test.get("message"):
        extra += f"<pre>{esc(test['message'][:1500])}</pre>"
    elif test["status"] == "skipped" and test.get("message"):
        extra += f"<p class='muted'>Skipped: {esc(test['message'])}</p>"
    meta = f"{info.get('scenario', '')} · {info.get('test_object', '')}" if info else ""
    return (f"<details class='tc {css(test['status'])}'>"
            f"<summary>{pill(test['status'])}<b>{esc(test['tc'])}</b><span>{esc(test['title'])}"
            f"<br><span class='muted'>{esc(meta)}</span></span>"
            f"<span class='mono'>{esc(', '.join(info.get('requirements', [])))}</span>"
            f"<span class='num'>{done}/{len(steps)} steps</span>"
            f"<span class='num'>{test['seconds']:.2f} s</span></summary>"
            f"<div class='body'>{extra}{step_table(test)}</div></details>")


def environment_table(env):
    if not env:
        return ""
    objects = "<br>".join(f"{esc(name)}: <span class='mono'>{esc(o['file'])}</span> · {o['size'] / 1e6:.2f} MB · "
                          f"SHA-256 <span class='mono'>{esc(o['sha256'][:16])}…</span>"
                          for name, o in env.get("test_objects", {}).items())
    specs = "<br>".join(f"<span class='mono'>{esc(n)}</span> · SHA-256 <span class='mono'>{esc(h[:16])}…</span>"
                        for n, h in env.get("specifications", {}).items())
    packages = ", ".join(f"{esc(k)} {esc(v)}" for k, v in env.get("packages", {}).items())
    rows = [("Test objects (fingerprint)", objects), ("Test basis / specification", specs),
            ("Executed", f"{esc(env.get('started'))} → {esc(env.get('finished'))}"),
            ("Tester / computer", f"{esc(env.get('tester'))} / {esc(env.get('computer'))}"),
            ("Environment", f"{esc(env.get('operating_system'))} · Python {esc(env.get('python'))}"),
            ("Tool versions", packages)]
    return "<table class='meta'>" + "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in rows) + "</table>"


def build_report(report_folder=REPORT, target=None, history_link=""):
    from specification import SCENARIOS, coverage, read_requirements, read_specification
    cases = read_specification()
    requirements, criteria = read_requirements()
    info = {c.id: {"scenario": c.scenario, "test_object": c.test_object, "requirements": c.requirements,
                   "known_defect": c.known_defect, "title": c.title} for c in cases}
    runs = read_runs(report_folder)
    latest = runs[-1] if runs else None

    body = ([f"<p><a href='{esc(history_link)}'>← all runs (history and comparison)</a></p>"] if history_link else []) + [
            "<h1>Test report – InstaFlow (pytest)</h1>",
            "<p class='muted'>Test record of the automated system test of InstaFlow. Every test case can be opened to see "
            "each executed step: command, element, input, expected and actual result, duration and the acceptance criterion it verifies. "
            "⚠ known defect = expected failure of a documented defect (the test case turns red as soon as the defect is fixed, "
            "so the mark can be removed).</p>"]
    if latest:
        body.append(environment_table(latest["environment"]))
    else:
        body.append("<p>No results yet. Run tests/01_testware/06_run-tests/01_run-pytest-smoke.bat or 02_run-pytest-full.bat.</p>")

    # ---- scenario design (static, from the specification) ----
    body.append("<h2>Test scenarios (80/20 rule)</h2><table><tr><th>Scenario</th><th>Test cases</th><th>Share</th>"
                "<th>Requirements covered</th><th>Acceptance criteria covered</th><th>Steps</th><th>Not covered</th></tr>")
    for name in ("smoke", "full"):
        cov = coverage(cases, requirements, criteria, name)
        body.append(f"<tr><td><b>{name}</b><br><span class='muted'>{esc(SCENARIOS[name])}</span></td>"
                    f"<td class='num'>{cov['test_cases']} / {cov['all_test_cases']}</td><td class='cov'>{percent_bar(cov['test_case_share'], neutral=True)} <span class='muted'>({cov['test_case_share'] * 100:.1f} %)</span></td>"
                    f"<td class='cov'>{cov['requirements']} / {cov['all_requirements']} · {percent_bar(cov['requirement_coverage'])}</td>"
                    f"<td class='cov'>{cov['criteria']} / {cov['all_criteria']} · {percent_bar(cov['criteria_coverage'])}</td>"
                    f"<td class='num'>{cov['steps']}</td><td class='mono'>{esc(', '.join(cov['uncovered_criteria']) or '–')}</td></tr>")
    body.append("</table>")

    # ---- results per run ----
    body.append("<h2>Results</h2><table><tr><th>Run</th><th>Result</th><th>Passed</th><th>Failed</th><th>Known defects</th>"
                "<th>Skipped</th><th>Steps passed</th><th>Code coverage main.py</th><th>Time</th><th>Run at</th><th>Raw result</th></tr>")
    for run in runs:
        tests = run["tests"]
        count = {k: sum(t["status"] == k for t in tests) for k in ("passed", "failed", "known defect", "skipped")}
        steps = [s for t in tests for s in t["steps"]]
        cov = run["coverage"]
        cov_text = (f"{percent_bar(cov.get('percent_covered', 0) / 100)} lines+branches "
                    f"({cov.get('covered_lines', 0)}/{cov.get('num_statements', 0)} lines)"
                    + (f" · <a href='{esc(run['coverage_html'])}'>details</a>" if run["coverage_html"] else "")) if cov else "–"
        body.append(f"<tr><td>{run['number']}_{run['scenario']}</td>{cell(overall(tests), overall(tests))}"
                    f"<td class='num'>{count['passed']}</td><td class='num'>{count['failed']}</td>"
                    f"<td class='num'>{count['known defect']}</td><td class='num'>{count['skipped']}</td>"
                    f"<td class='num'>{sum(s.get('status') == 'passed' for s in steps)} / {len(steps)}</td>"
                    f"<td class='cov'>{cov_text}</td><td class='num'>{sum(t['seconds'] for t in tests):.1f} s</td>"
                    f"<td>{run['time']:%Y-%m-%d %H:%M:%S}</td><td><a href='{esc(run['raw'])}'>{esc(run['raw'])}</a></td></tr>")
    body.append("</table>")

    # ---- failures at a glance ----
    failures = [(run, t, s) for run in runs for t in run["tests"] if t["status"] == "failed"
                for s in t["steps"] if s.get("status") == "failed"][:200]
    body.append(f"<h2>Failures at a glance ({len(failures)} failed steps)</h2>")
    if failures:
        body.append("<table><tr><th>Run</th><th>Test case</th><th>Step</th><th>Element</th><th>Failure</th></tr>")
        for run, t, s in failures:
            body.append(f"<tr><td>{esc(run['scenario'])}</td><td>{esc(t['tc'])}</td><td class='mono'>{esc(s.get('step'))} {esc(s.get('action'))}</td>"
                        f"<td class='mono'>{esc(s.get('target'))}</td><td class='act-bad'>{esc((s.get('message') or '')[:300])}</td></tr>")
        body.append("</table>")
    else:
        body.append("<p>No failed step.</p>")

    # ---- known defects ----
    defects = [c for c in cases if c.known_defect]
    body.append(f"<h2>Known defects ({len(defects)})</h2><table><tr><th>Test case</th><th>Requirement</th><th>Defect</th><th>Latest result</th></tr>")
    for c in defects:
        result = "not executed"
        for run in reversed(runs):
            found = [t for t in run["tests"] if t["tc"] == c.id]
            if found:
                result = found[0]["status"]
                break
        label = {"known defect": "still present", "failed": "FIXED? (passes now - remove the mark)", "passed": "passed"}.get(result, result)
        body.append(f"<tr><td>{esc(c.id)} {esc(c.title)}</td><td class='mono'>{esc(', '.join(c.requirements))}</td>"
                    f"<td>{esc(c.known_defect)}</td>{cell(result, label)}</tr>")
    body.append("</table>")

    # ---- traceability ----
    status_of = {}
    for run in runs:                                    # later runs (full) win
        for t in run["tests"]:
            status_of[t["tc"]] = t["status"]
    body.append("<h2>Traceability: requirement → test cases</h2>"
                "<p class='muted'>Latest result per test case (★ = part of the smoke test).</p>"
                "<table class='matrix'><tr><th>Requirement</th><th>Title</th><th>Acceptance criteria</th><th>Test cases</th><th>Result</th></tr>")
    for req, title in requirements.items():
        tcs = [c for c in cases if req in c.requirements]
        acs = sum(1 for ac, (r, _t) in criteria.items() if r == req)
        statuses = [status_of.get(c.id, "not executed") for c in tcs]
        result = "failed" if "failed" in statuses else "passed" if statuses and all(s in ("passed", "known defect") for s in statuses) \
            else "skipped" if statuses else "not executed"
        links = ", ".join(f"{'★' if c.scenario == 'smoke' else ''}{c.id}{ICON.get(status_of.get(c.id, ''), '')}" for c in tcs)
        body.append(f"<tr><td class='mono'>{esc(req)}</td><td>{esc(title)}</td><td class='num'>{acs}</td>"
                    f"<td class='mono' style='text-align:left'>{esc(links)}</td>{cell(result, result)}</tr>")
    body.append("</table>")

    # ---- test cases with steps ----
    body.append(TOOLBAR)
    for run in runs:
        failed = sum(t["status"] == "failed" for t in run["tests"])
        body.append(f"<h2>Run {run['number']}_{run['scenario']} <span class='muted'>({len(run['tests'])} tests, {failed} failed)</span></h2>")
        body += [test_details(t, info.get(t["tc"], {})) for t in run["tests"]]

    target = Path(target) if target else report_folder / "report.html"
    target.write_text(page("Test report – InstaFlow", "".join(body)), encoding="utf-8")
    return target


# ---------------------------------------------------------------------------
# 4) Run folders, summaries, history, comparison
# ---------------------------------------------------------------------------
def new_run_folder(scenario, tool_folder=REPORT):
    """Creates runs/<YYYY-MM-DD_hh-mm-ss>_<scenario>/ - never an existing folder (a suffix is added)."""
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    runs = tool_folder / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    for number in range(1, 1000):
        name = f"{stamp}_{scenario}" if number == 1 else f"{stamp}-{number}_{scenario}"
        folder = runs / name
        try:
            folder.mkdir()                              # atomic: fails if it exists
            return folder, name.rsplit("_", 1)[0]
        except FileExistsError:
            continue
    raise RuntimeError("could not create a new run folder")


def run_prefix(run_folder):
    return run_folder.name.rsplit("_", 1)[0]


def summarize(run_folder, tool="pytest"):
    """Compact result of one run -> <prefix>_summary.json (read by the history and the comparison report)."""
    runs = read_runs(run_folder)
    if not runs:
        return None
    run = runs[0]
    tests = run["tests"]
    steps = [s for t in tests for s in t["steps"] if s.get("action") != "coverage"]
    prefix = run_prefix(run_folder)
    reports = sorted(run_folder.glob("*report.html"))
    summary = {
        "format": 1, "tool": tool, "run": run_folder.name, "time": prefix,
        "scenario": run["scenario"], "result": overall(tests),
        "counts": {k: sum(t["status"] == k for t in tests) for k in ("passed", "failed", "known defect", "skipped")},
        "tests_total": len(tests),
        "steps": {"passed": sum(s.get("status") == "passed" for s in steps), "total": len(steps)},
        "seconds": round(sum(t["seconds"] for t in tests), 2),
        "coverage": round(run["coverage"].get("percent_covered", 0), 1) if run["coverage"] else None,
        "report": reports[0].name if reports else "", "raw": run["raw"],
        "tests": {t["tc"]: {"status": t["status"], "title": t["title"],
                            "message": (t.get("message") or "")[:200]} for t in tests if t["tc"]},
        "environment": {k: run["environment"].get(k) for k in ("tester", "computer", "python", "operating_system")},
        "test_objects": {k: v.get("sha256", "")[:16] for k, v in run["environment"].get("test_objects", {}).items()},
    }
    (run_folder / f"{prefix}_summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    return summary


def finish_run(run_folder, tool="pytest"):
    """After a run: detailed report of the run, summary, history of the tool, comparison of all tools."""
    prefix = run_prefix(run_folder)
    build_report(run_folder, run_folder / f"{prefix}_report.html", history_link="../../report.html")
    summarize(run_folder, tool)
    history = build_history(REPORT)
    build_comparison()
    return history, run_folder / f"{prefix}_report.html"


def load_summaries(tool_folder):
    """All runs of a tool, oldest first. A run without summary (e.g. imported) gets one now."""
    result = []
    runs = tool_folder / "runs"
    if not runs.is_dir():
        return result
    for folder in sorted(p for p in runs.iterdir() if p.is_dir()):
        files = sorted(folder.glob("*_summary.json"))
        summary = _json(files[0]) if files else None
        if not summary and list(folder.glob("*python-desktop_*.xml")):
            try:
                if not list(folder.glob("*_report.html")):
                    build_report(folder, folder / f"{run_prefix(folder)}_report.html", history_link="../../report.html")
                summary = summarize(folder)
            except Exception:
                summary = None
        if summary:
            summary["_folder"] = folder.name
            result.append(summary)
    return result


def run_time(summary):
    name = summary.get("run", summary.get("_folder", ""))
    match = re.match(r"(\d{4}-\d\d-\d\d)_(\d\d)-(\d\d)-(\d\d)", name)
    return f"{match[1]} {match[2]}:{match[3]}:{match[4]}" if match else name


def changes(previous, current):
    """Differences of two runs: [(tc, title, before, now, kind)]."""
    rows = []
    for tc in sorted(set(previous["tests"]) | set(current["tests"])):
        before = previous["tests"].get(tc, {}).get("status", "–")
        now = current["tests"].get(tc, {}).get("status", "–")
        if before == now:
            continue
        title = (current["tests"].get(tc) or previous["tests"].get(tc))["title"]
        if now == "failed":
            kind = "new failure" if before in ("passed", "known defect", "skipped") else "failed (new test)"
        elif before == "failed" and now in ("passed", "known defect"):
            kind = "fixed"
        elif before == "–":
            kind = "new test case"
        elif now == "–":
            kind = "removed test case"
        else:
            kind = "changed"
        rows.append((tc, title, before, now, kind))
    return rows


def status_cell(status, changed=False):
    mark = " changed" if changed else ""
    return f"<td class='{css(status)}{mark}' title='{esc(status)}'>{ICON.get(status, '–')}</td>"


def build_history(tool_folder=REPORT, tool="pytest"):
    """<tool folder>/report.html: every run, what changed, results side by side."""
    summaries = load_summaries(tool_folder)
    body = [f"<h1>Test history – InstaFlow ({esc(tool)})</h1>",
            "<p class='muted'>Every test run is kept in its own folder <span class='mono'>runs/&lt;date_time&gt;_&lt;scenario&gt;</span> "
            "and is never overwritten. This page compares them: newest first. "
            "<a href='../06_report-comparison/comparison-report.html'>Comparison of all testing tools →</a></p>"]
    if not summaries:
        body.append("<p>No test runs yet. Run tests/01_testware/06_run-tests/01_run-pytest-smoke.bat or 02_run-pytest-full.bat.</p>")
    newest = list(reversed(summaries))

    # ---- latest per scenario + changes since the previous run of the same scenario ----
    for scenario in ("smoke", "full"):
        runs = [s for s in summaries if s.get("scenario") == scenario]
        if not runs:
            continue
        last = runs[-1]
        c = last["counts"]
        body.append(f"<h2>Latest {scenario} run: {esc(run_time(last))} {pill(last['result'])}</h2>"
                    f"<div class='kpi'><div><b>{c['passed']}</b>passed</div><div><b>{c['failed']}</b>failed</div>"
                    f"<div><b>{c['known defect']}</b>known defects</div><div><b>{c['skipped']}</b>skipped</div>"
                    f"<div><b>{last['steps']['passed']}/{last['steps']['total']}</b>steps passed</div>"
                    f"<div><b>{'–' if last.get('coverage') is None else str(last['coverage']) + ' %'}</b>code coverage"
                    f"{' (not measured: run without run_tests.py)' if last.get('coverage') is None else ''}</div>"
                    f"<div><b>{len(runs)}</b>{scenario} runs so far</div></div>"
                    f"<p><a href='runs/{esc(last['_folder'])}/{esc(last['report'])}'>Detailed report of this run →</a></p>")
        if len(runs) > 1:
            diff = changes(runs[-2], last)
            body.append(f"<h3>Changes since the previous {scenario} run ({esc(run_time(runs[-2]))})</h3>")
            if diff:
                body.append("<table><tr><th>Test case</th><th>Title</th><th>Before</th><th>Now</th><th>Change</th></tr>")
                for tc, title, before, now, kind in diff:
                    body.append(f"<tr><td class='mono'>{esc(tc)}</td><td>{esc(title)}</td>{cell(before, before)}{cell(now, now)}"
                                f"<td class='{'failed' if 'failure' in kind else 'passed' if kind == 'fixed' else ''}'>{esc(kind)}</td></tr>")
                body.append("</table>")
            else:
                body.append("<p>No change: every test case has the same result as in the previous run.</p>")

    # ---- side-by-side matrix ----
    if newest:
        shown_runs = newest[:MATRIX_RUNS]
        body.append(f"<h2>Results side by side (latest {len(shown_runs)} of {len(newest)} runs)</h2>"
                    "<p class='muted'>Columns = runs, newest left. A framed cell differs from the previous run of the same scenario. "
                    "Click a column title for the detailed report of that run.</p>")
        previous_of = {}
        for scenario in ("smoke", "full"):
            same = [s for s in summaries if s.get("scenario") == scenario]
            for before, after in zip(same, same[1:]):
                previous_of[after["_folder"]] = before
        tcs = sorted({tc for s in shown_runs for tc in s["tests"]}, key=lambda t: (t[:2] != "TW", t))
        titles = {}
        for s in reversed(shown_runs):
            for tc, t in s["tests"].items():
                titles[tc] = t["title"]
        head = "".join(f"<th class='run'><a href='runs/{esc(s['_folder'])}/{esc(s['report'])}'>{esc(run_time(s)[5:16])}<br>"
                       f"{esc(s['scenario'])}</a></th>" for s in shown_runs)
        rows = [f"<div class='scroll'><table class='matrix history'><tr><th>Test case</th><th>Title</th>{head}</tr>"]
        result_row = "".join(status_cell(s["result"]) for s in shown_runs)
        rows.append(f"<tr class='total'><td><b>Run result</b></td><td></td>{result_row}</tr>")
        for tc in tcs:
            cells = []
            for s in shown_runs:
                status = s["tests"].get(tc, {}).get("status", "")
                before = previous_of.get(s["_folder"])
                changed = bool(before) and before["tests"].get(tc, {}).get("status", "") != status
                cells.append(status_cell(status, changed) if status else "<td class='muted'>·</td>")
            rows.append(f"<tr><td class='mono'>{esc(tc)}</td><td>{esc(titles.get(tc, ''))}</td>{''.join(cells)}</tr>")
        rows.append("</table></div>")
        body += rows

        # ---- all runs ----
        body.append(f"<h2>All runs ({len(newest)})</h2><table><tr><th>Run (date, time)</th><th>Scenario</th><th>Result</th>"
                    "<th>Passed</th><th>Failed</th><th>Known defects</th><th>Skipped</th><th>Steps passed</th>"
                    "<th>Code coverage</th><th>Time</th><th>Tester / computer</th><th>Tested files (SHA-256)</th><th>Files</th></tr>")
        for s in newest:
            c = s["counts"]
            env = s.get("environment", {})
            objects = ", ".join(f"{k} {v}…" for k, v in s.get("test_objects", {}).items())
            body.append(f"<tr><td>{esc(run_time(s))}</td><td>{esc(s['scenario'])}</td>{cell(s['result'], s['result'])}"
                        f"<td class='num'>{c['passed']}</td><td class='num'>{c['failed']}</td><td class='num'>{c['known defect']}</td>"
                        f"<td class='num'>{c['skipped']}</td><td class='num'>{s['steps']['passed']}/{s['steps']['total']}</td>"
                        f"<td class='num'>{'–' if s.get('coverage') is None else str(s['coverage']) + ' %'}</td>"
                        f"<td class='num'>{s['seconds']:.1f} s</td><td>{esc(env.get('tester') or '')} / {esc(env.get('computer') or '')}</td>"
                        f"<td class='mono'>{esc(objects)}</td>"
                        f"<td><a href='runs/{esc(s['_folder'])}/{esc(s['report'])}'>report</a> · "
                        f"<a href='runs/{esc(s['_folder'])}/{esc(s['raw'])}'>XML</a> · <a href='runs/{esc(s['_folder'])}/'>folder</a></td></tr>")
        body.append("</table>")
    target = tool_folder / "report.html"
    target.write_text(page(f"Test history – {tool}", "".join(body)), encoding="utf-8")
    return target


def latest_of(summaries):
    """The latest full run, else the latest run of any scenario."""
    full = [s for s in summaries if s.get("scenario") == "full"]
    return (full or summaries or [None])[-1]


def build_comparison(reports=REPORTS):
    """06_report-comparison/comparison-report.html: the latest result of every testing tool side by side."""
    tools = []
    for folder_name, tool, test_folder in TOOLS:
        folder = reports / folder_name
        summaries = load_summaries(folder) if folder.is_dir() else []
        tools.append((folder_name, tool, test_folder, summaries, latest_of(summaries)))
        if not summaries:
            write_placeholder(folder, tool, test_folder)
    with_results = [t for t in tools if t[4]]
    body = ["<h1>Comparison report – InstaFlow, all testing tools</h1>",
            "<p class='muted'>The same test cases (TC-nn) can be automated with several testing tools. This page shows the "
            "latest result of every tool side by side (the latest full run, otherwise the latest smoke run). "
            "Tools without results are listed so that they appear here automatically as soon as they have tests.</p>",
            "<h2>Testing tools</h2><table><tr><th>Tool</th><th>Status</th><th>Latest run</th><th>Result</th><th>Passed</th>"
            "<th>Failed</th><th>Known defects</th><th>Skipped</th><th>Runs</th><th>Reports</th></tr>"]
    for folder_name, tool, test_folder, summaries, last in tools:
        if not last:
            body.append(f"<tr><td><b>{esc(tool)}</b></td><td class='skipped' colspan='8'>No test results yet – "
                        f"there are no {esc(tool)} tests for InstaFlow (folder tests/01_testware/{esc(test_folder)} is empty). "
                        f"They will be compared here automatically as soon as they exist.</td><td>–</td></tr>")
            continue
        c = last["counts"]
        body.append(f"<tr><td><b>{esc(tool)}</b></td><td>has tests</td><td>{esc(run_time(last))} ({esc(last['scenario'])})</td>"
                    f"{cell(last['result'], last['result'])}<td class='num'>{c['passed']}</td><td class='num'>{c['failed']}</td>"
                    f"<td class='num'>{c['known defect']}</td><td class='num'>{c['skipped']}</td><td class='num'>{len(summaries)}</td>"
                    f"<td><a href='../{esc(folder_name)}/report.html'>history</a> · "
                    f"<a href='../{esc(folder_name)}/runs/{esc(last['_folder'])}/{esc(last['report'])}'>latest run</a></td></tr>")
    body.append("</table>")
    if with_results:
        tcs = sorted({tc for t in with_results for tc in t[4]["tests"]}, key=lambda t: (t[:2] != "TW", t))
        titles = {}
        for t in with_results:
            for tc, v in t[4]["tests"].items():
                titles.setdefault(tc, v["title"])
        head = "".join(f"<th>{esc(t[1])}</th>" for t in tools)
        body.append(f"<h2>Test cases side by side</h2><p class='muted'>✔ passed · ✘ failed · ⚠ known defect · – skipped · "
                    f"(empty) = not automated with this tool. A row is marked when the tools disagree.</p>"
                    f"<div class='scroll'><table class='matrix'><tr><th>Test case</th><th>Title</th>{head}</tr>")
        for tc in tcs:
            statuses = []
            cells = []
            for folder_name, tool, test_folder, summaries, last in tools:
                status = last["tests"].get(tc, {}).get("status", "") if last else ""
                if status:
                    statuses.append(status)
                    cells.append(status_cell(status))
                else:
                    cells.append("<td class='muted' title='not automated with this tool'></td>")
            disagree = len(set(statuses)) > 1
            body.append(f"<tr class='{'disagree' if disagree else ''}'><td class='mono'>{esc(tc)}</td>"
                        f"<td>{esc(titles.get(tc, ''))}{' <b>(tools disagree)</b>' if disagree else ''}</td>{''.join(cells)}</tr>")
        body.append("</table></div>")
    target = reports / "06_report-comparison" / "comparison-report.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page("Comparison report – InstaFlow", "".join(body)), encoding="utf-8")
    return target


def write_placeholder(folder, tool, test_folder):
    """report.html of a tool without results - only written if no real report exists there."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "report.html"
    if target.exists() and PLACEHOLDER_MARK not in target.read_text(encoding="utf-8", errors="replace")[:500]:
        return                                          # a real report: never touched
    body = (f"{PLACEHOLDER_MARK}<h1>Test history – InstaFlow ({esc(tool)})</h1><p>No test results yet: there are no "
            f"{esc(tool)} tests for InstaFlow (folder <span class='mono'>tests/01_testware/{esc(test_folder)}</span> is empty).</p>"
            f"<p>As soon as {esc(tool)} tests write run folders into <span class='mono'>runs/</span> (with a *_summary.json), "
            f"their history appears here and they are compared in "
            f"<a href='../06_report-comparison/comparison-report.html'>the comparison report</a>.</p>")
    target.write_text(page(f"Test history – {tool}", body), encoding="utf-8")


def import_old_results(tool_folder=REPORT):
    """Results of earlier versions (files directly in 01_report-pytest) are MOVED - not deleted - into run
    folders, so they become part of the history: runs/<date_time of the result>_<scenario>_imported/."""
    moved = []
    for xml in sorted(tool_folder.glob("python-desktop_*.xml")):
        match = RUN_ID.search(xml.stem)
        if not match:
            continue
        scenario = match["scenario"]
        stamp = datetime.fromtimestamp(xml.stat().st_mtime).strftime("%Y-%m-%d_%H-%M-%S")
        target = tool_folder / "runs" / f"{stamp}_{scenario}"
        while target.exists():
            target = target.with_name(target.name + "_imported")
        target.mkdir(parents=True)
        for name in (xml.name, f"environment_{scenario}.json", f"coverage_{scenario}.json", f"coverage_{scenario}",
                     f"console_{scenario}.txt", f".coverage_{scenario}"):
            source = tool_folder / name
            if source.exists():
                source.rename(target / f"{stamp}_{name}")
        moved.append(target)
    if moved:
        for name in ("environment.json", "app-under-test.txt", "report.html"):
            source = tool_folder / name
            if source.exists():
                # the old report page is kept as it was (the history page takes its place)
                new_name = "old-report-version.html" if name == "report.html" else name
                source.rename(moved[-1] / f"{run_prefix(moved[-1])}_{new_name}")
    return moved


def update_all():
    import_old_results(REPORT)
    for folder in sorted((REPORT / "runs").glob("*")) if (REPORT / "runs").is_dir() else []:
        reports = list(folder.glob("*report.html"))
        if folder.is_dir() and not reports and list(folder.glob("*python-desktop_*.xml")):
            build_report(folder, folder / f"{run_prefix(folder)}_report.html", history_link="../../report.html")
    history = build_history(REPORT)
    comparison = build_comparison()
    return history, comparison


if __name__ == "__main__":
    history, comparison = update_all()
    print(f"History: {history}\nComparison: {comparison}")
