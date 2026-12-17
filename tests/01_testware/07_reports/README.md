# 07_reports – test results

Written by every test run - the `.bat` files / `run_tests.py` AND a direct `pytest` run (PyCharm run button, terminal).
Every run replaces only the results of its own scenario. A direct run has no code coverage (only the `.bat` files measure it).

| File in `01_report-pytest/` | Contents |
|---|---|
| `report.html` | **open this** – the complete test record of the latest smoke and full run |
| `python-desktop_01_smoke.xml`, `python-desktop_02_full.xml` | raw results (JUnit XML – Jenkins, Azure DevOps, GitHub Actions, GitLab can show them) incl. every step |
| `coverage_<scenario>/index.html`, `coverage_<scenario>.json` | code coverage of `main/python/main.py` (lines and branches, line by line) |
| `environment.json`, `app-under-test.txt` | latest run: test record / tested files with SHA-256 (same names as before) |
| `environment_<scenario>.json` | test record: tester, computer, OS, Python and package versions, SHA-256 of main.py, the exe, the CSV and the SRS |
| `console_<scenario>.txt` | complete console output of the run |

## What report.html contains
- **Test record:** test objects with SHA-256 fingerprints, test basis / specification fingerprints, time, tester, computer, versions.
- **Test scenarios (80/20 rule):** test cases, share, requirement and acceptance-criteria coverage per scenario.
- **Results:** passed / failed / known defects / skipped, steps, code coverage, time – per run.
- **Failures at a glance**, **Known defects** (still present / fixed?), **Traceability** requirement → test cases.
- **Every test case** (click or <kbd>→</kbd> to open): every executed step with command, element, input, expected,
  actual, result, time and the acceptance criterion it verifies – plus the four automatic final checks.
  A failed step is red with the full message; the following steps are shown as "not executed".
- Buttons: Expand all · Collapse all · Expand failed · Show all · Failed only. Keyboard: <kbd>↑</kbd> <kbd>↓</kbd> <kbd>→</kbd> <kbd>←</kbd> <kbd>Home</kbd> <kbd>End</kbd>. Printing opens all test cases.
