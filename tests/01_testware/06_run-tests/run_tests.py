"""Runs the InstaFlow test automation (pytest) and writes the reports.

    python run_tests.py smoke       smoke test  (20 % of the test cases, ≥ 80 % of the acceptance criteria)
    python run_tests.py full        full test   (every test case)
    python run_tests.py both        smoke, then full
    python run_tests.py             scenario from 00_select-scenario.ini

Results:  ../07_reports/01_report-pytest/report.html   (open this)
          ../07_reports/01_report-pytest/python-desktop_<nn>_<scenario>.xml   (JUnit XML, for CI servers)
          ../07_reports/01_report-pytest/coverage_<scenario>/index.html       (code coverage of main.py)
Exit code 0 = everything passed (known defects count as expected), 1 = at least one failure.

Data safety: the tests only work in pytest's temporary folders (generated test data). This script only
deletes the previous result files of the SAME scenario in the report folder - nothing else.
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import make_reports

TESTS = Path(__file__).resolve().parents[1]
ROOT = TESTS.parents[1]
REPORT = TESTS / "07_reports" / "01_report-pytest"
SUITE = TESTS / "01_pytest" / "python-desktop"
SETTINGS = Path(__file__).resolve().parent / "00_select-scenario.ini"
SCENARIOS = {"smoke": "01", "full": "02"}


def selected_scenario():
    choice = os.environ.get("INSTAFLOW_SCENARIO", "")
    if not choice and SETTINGS.exists():
        for line in SETTINGS.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("SCENARIO") and "=" in line:
                choice = line.split("=", 1)[1].strip()
    return choice or "smoke"


def previous_results(scenario):
    """Exactly the result files of one scenario - the only files this script ever deletes."""
    number = SCENARIOS[scenario]
    return [REPORT / f"python-desktop_{number}_{scenario}.xml", REPORT / f"environment_{scenario}.json",
            REPORT / f"coverage_{scenario}.json", REPORT / f"coverage_{scenario}", REPORT / f"console_{scenario}.txt",
            REPORT / f".coverage_{scenario}"]


def run(scenario):
    number = SCENARIOS[scenario]
    REPORT.mkdir(parents=True, exist_ok=True)
    for path in previous_results(scenario):
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
    command = [sys.executable, "-m", "pytest", "--scenario", scenario, "-o", "junit_logging=system-out",
               f"--junitxml={REPORT / f'python-desktop_{number}_{scenario}.xml'}", "-q"]
    if importlib.util.find_spec("pytest_cov"):
        command += [f"--cov={ROOT / 'main' / 'python'}", "--cov-branch",
                    f"--cov-report=json:{REPORT / f'coverage_{scenario}.json'}",
                    f"--cov-report=html:{REPORT / f'coverage_{scenario}'}", "--cov-report=term"]
    print(f"\n===== InstaFlow | pytest | scenario {scenario} =====", flush=True)
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    start = time.monotonic()
    with open(REPORT / f"console_{scenario}.txt", "w", encoding="utf-8") as console:
        process = subprocess.Popen(command, cwd=SUITE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8", errors="replace",
                                   env={**os.environ, "PYTHONIOENCODING": "utf-8",
                                        "COVERAGE_FILE": str(REPORT / f".coverage_{scenario}")})
        for line in process.stdout:
            console.write(line)
            if not line.startswith("STEP ") and line.strip():   # the step log goes to the report, not to the screen
                try:
                    print(line, end="", flush=True)
                except (UnicodeError, OSError):
                    pass
        exit_code = process.wait()
    seconds = time.monotonic() - start
    make_reports.write_environment(scenario, started, REPORT)
    status = "passed" if exit_code == 0 else "failed"
    return scenario, status, seconds


def main(arguments):
    # Windows: when the output goes to a pipe (PyCharm, CI) the console code page cannot show characters
    # like ▲ → – . They are replaced instead of stopping the run (the files keep the real characters).
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    choice = arguments[0] if arguments else selected_scenario()
    if choice not in ("smoke", "full", "both"):
        sys.exit(f"Unknown scenario {choice!r}. Use: smoke, full or both")
    rows = []
    try:
        for scenario in (["smoke", "full"] if choice == "both" else [choice]):
            rows.append(run(scenario))
    finally:
        report = make_reports.build_report(REPORT)       # the report is written in any case
    print("\n===== SUMMARY =====")
    for scenario, status, seconds in rows:
        print(f"{status.upper():8} {scenario:6} {seconds:6.1f} s")
    print(f"\nReport: {report}")
    return 1 if any(row[1] == "failed" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
