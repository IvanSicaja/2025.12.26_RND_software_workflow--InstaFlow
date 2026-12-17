"""Runs the InstaFlow test automation (pytest) and writes the reports.

    python run_tests.py smoke       smoke test  (about 20 % of the test cases, ≥ 80 % of the acceptance criteria)
    python run_tests.py full        full test   (every test case, incl. stress tests)
    python run_tests.py both        smoke, then full
    python run_tests.py             scenario from 00_select-scenario.ini

Every run gets its own folder - NOTHING is overwritten or deleted, the history keeps growing:
    ../07_reports/01_report-pytest/report.html                         history: all runs side by side  (open this)
    ../07_reports/01_report-pytest/runs/<date_time>_<scenario>/       everything of one run, file names start with the time stamp
    ../07_reports/06_report-comparison/comparison-report.html         all testing tools side by side
Exit code 0 = everything passed (known defects count as expected), 1 = at least one failure.

Data safety: the tests only work in pytest's temporary folders (generated test data). This script never deletes
anything; results of earlier versions lying directly in 01_report-pytest are moved into run folders.
"""
import importlib.util
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import make_reports

TESTS = Path(__file__).resolve().parents[1]
ROOT = TESTS.parents[1]
REPORT = make_reports.REPORT
SUITE = TESTS / "01_pytest" / "python-desktop"
SETTINGS = Path(__file__).resolve().parent / "00_select-scenario.ini"
SCENARIOS = make_reports.SCENARIO_NUMBER


def selected_scenario():
    choice = os.environ.get("INSTAFLOW_SCENARIO", "")
    if not choice and SETTINGS.exists():
        for line in SETTINGS.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("SCENARIO") and "=" in line:
                choice = line.split("=", 1)[1].strip()
    return choice or "smoke"


def run(scenario):
    number = SCENARIOS[scenario]
    folder, prefix = make_reports.new_run_folder(scenario)
    command = [sys.executable, "-m", "pytest", "--scenario", scenario, "-o", "junit_logging=system-out",
               f"--junitxml={folder / f'{prefix}_python-desktop_{number}_{scenario}.xml'}", "-q"]
    if importlib.util.find_spec("pytest_cov"):
        command += [f"--cov={ROOT / 'main' / 'python'}", "--cov-branch",
                    f"--cov-report=json:{folder / f'{prefix}_coverage.json'}",
                    f"--cov-report=html:{folder / f'{prefix}_coverage'}", "--cov-report=term"]
    print(f"\n===== InstaFlow | pytest | scenario {scenario} | {folder.name} =====", flush=True)
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    start = time.monotonic()
    exit_code = 1
    try:
        with open(folder / f"{prefix}_console.txt", "w", encoding="utf-8") as console:
            process = subprocess.Popen(command, cwd=SUITE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       text=True, encoding="utf-8", errors="replace",
                                       env={**os.environ, "PYTHONIOENCODING": "utf-8", "INSTAFLOW_RUN_FOLDER": str(folder),
                                            "COVERAGE_FILE": str(folder / f"{prefix}_.coverage")})
            for line in process.stdout:
                console.write(line)
                if not line.startswith("STEP ") and line.strip():   # the step log goes to the report, not to the screen
                    try:
                        print(line, end="", flush=True)
                    except (UnicodeError, OSError):
                        pass
            exit_code = process.wait()
    finally:
        make_reports.write_environment(scenario, started, folder, prefix)
        make_reports.finish_run(folder)                # report of the run + history + comparison - in any case
    status = "passed" if exit_code == 0 else "failed"
    return scenario, status, time.monotonic() - start, folder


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
    moved = make_reports.import_old_results()
    if moved:
        print("Results of earlier versions moved into the history: " + ", ".join(m.name for m in moved))
    rows = []
    try:
        for scenario in (["smoke", "full"] if choice == "both" else [choice]):
            rows.append(run(scenario))
    finally:
        history = make_reports.build_history()
        comparison = make_reports.build_comparison()
    print("\n===== SUMMARY =====")
    for scenario, status, seconds, folder in rows:
        print(f"{status.upper():8} {scenario:6} {seconds:6.1f} s   {folder.name}")
    print(f"\nHistory (all runs):  {history}\nComparison (tools):  {comparison}")
    return 1 if any(row[1] == "failed" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
