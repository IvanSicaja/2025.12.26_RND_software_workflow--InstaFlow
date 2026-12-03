"""STEP 06a – pytest: fixtures (conftest.py)

Provides:
    session_fixture  (session scope)  →  TestSession + begin/end
    context          (function scope) →  start_test / end_test per case
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TESTS / "02_read_the_spec__spec_loader"))
import spec_loader  # noqa: E402,F401  – first: makes step 03–05 importable

from command_log import LOG  # noqa: E402
from session import REPORTS_DIR, TestSession  # noqa: E402

REPORT_DIR = REPORTS_DIR / "6a_pytest"


# ---------- session-level ------------------------------------------------

@pytest.fixture(scope="session")
def session_fixture():
    s = TestSession(REPORT_DIR)
    s.begin()
    yield s
    s.end()


# ---------- per-test -----------------------------------------------------

@pytest.fixture()
def context(request, session_fixture):
    """Start InstaFlow before each test, close it after."""
    case = getattr(request, "param", None)
    case_id = case.id if case else request.node.name
    title = case.title if case else request.node.name
    ctx = session_fixture.start_test(case_id, title)
    yield ctx
    failed = request.node.rep_call.failed if hasattr(request.node, "rep_call") else False
    message = ""
    if failed and hasattr(request.node, "rep_call"):
        message = str(request.node.rep_call.longrepr or "")[:500]
    session_fixture.end_test(case_id, failed, message)


# ---------- pytest hook: capture pass/fail for the context fixture -------

@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)
    # Attach command table to the HTML report
    if rep.when == "call" and hasattr(item, "rep_call"):
        from command_log import LOG as log
        entries = [e for e in log.entries if e["test"]]
        if entries:
            last_test = entries[-1]["test"]
            rows = [e for e in entries if e["test"] == last_test]
            table = "<table><tr><th>Command</th><th>Result</th><th>Explanation</th></tr>"
            for r in rows:
                table += (f"<tr><td>{r['command']}</td>"
                          f"<td>{r['result']}</td>"
                          f"<td>{r['explanation']}</td></tr>")
            table += "</table>"
            rep.extra = getattr(rep, "extra", [])
            try:
                from pytest_html import extras
                rep.extra.append(extras.html(table))
            except ImportError:
                pass
