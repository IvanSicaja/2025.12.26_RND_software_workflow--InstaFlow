# 07_reports – test results and their history

Written by every test run: the `.bat` files / `run_tests.py` AND a direct `pytest` run (PyCharm run button, terminal).
**Nothing is ever deleted or overwritten.** Every run gets its own folder; every file in it starts with the time
stamp of the run. After 1 000 runs there are 1 000 run folders, all visible in the history page.

```
07_reports/
├── 01_report-pytest/
│   ├── report.html                         ◀ OPEN THIS: history of all pytest runs, side by side
│   └── runs/
│       ├── 2026-12-16_10-57-04_smoke/      one folder per run: <date>_<time>_<scenario>
│       │   ├── 2026-12-16_10-57-04_report.html                   detailed test record of this run
│       │   ├── 2026-12-16_10-57-04_python-desktop_01_smoke.xml   raw results (JUnit XML) incl. every step
│       │   ├── 2026-12-16_10-57-04_summary.json                  key figures + result per test case (for the history)
│       │   ├── 2026-12-16_10-57-04_coverage/  …_coverage.json    code coverage of main.py (only via run_tests.py / .bat)
│       │   ├── 2026-12-16_10-57-04_environment.json              tester, computer, OS, versions, SHA-256 of main.py / exe / CSV / SRS
│       │   ├── 2026-12-16_10-57-04_app-under-test.txt            tested files with SHA-256
│       │   └── 2026-12-16_10-57-04_console.txt                   complete console output
│       └── 2026-12-16_10-57-15_full/ …
├── 02_report-gherkin/ … 05_report-selenium/
│   └── report.html                         "no test results yet" – replaced automatically when that tool has runs
└── 06_report-comparison/
    └── comparison-report.html              ◀ latest result of EVERY testing tool side by side
```

## History page (`01_report-pytest/report.html`)
- **Latest smoke run and latest full run:** passed / failed / known defects / skipped, steps, code coverage, number of runs.
- **Changes since the previous run of the same scenario:** new failures, fixed test cases, new and removed test cases.
- **Results side by side:** one column per run (newest left, the last 20 runs), one row per test case.
  A framed cell differs from the previous run of the same scenario. Click a column title for that run's detailed report.
- **All runs:** table of every run ever made with result, counts, coverage, duration and links.

## Comparison page (`06_report-comparison/comparison-report.html`)
- One row per testing tool (pytest, Gherkin, Robot Framework, Playwright, Selenium). A tool without results shows
  "No test results yet"; as soon as its report folder contains runs (`runs/<time>_<scenario>/…_summary.json`), it is
  included automatically.
- One row per test case (TC-nn), one column per tool – rows where the tools disagree are highlighted.

## Detailed report of one run (`runs/<run>/<time>_report.html`)
- **Test record:** test objects with SHA-256 fingerprints, test basis / specification fingerprints, time, tester, computer, versions.
- **Test scenarios (80/20 rule):** test cases, share, requirement and acceptance-criteria coverage per scenario.
- **Results**, **Failures at a glance**, **Known defects** (still present / fixed?), **Traceability** requirement → test cases.
- **Every test case** (click or <kbd>→</kbd> to open): every executed step with command, element, input, expected,
  actual, result, time and the acceptance criterion it verifies – plus the four automatic final checks.
  A failed step is red with the full message; the following steps are shown as "not executed".
- Buttons: Expand all · Collapse all · Expand failed · Show all · Failed only. Keyboard: <kbd>↑</kbd> <kbd>↓</kbd> <kbd>→</kbd> <kbd>←</kbd> <kbd>Home</kbd> <kbd>End</kbd>. Printing opens all test cases.

## Good to know
- **Results of the earlier version** (files directly in `01_report-pytest/`) are moved – not deleted – into
  `runs/` at the first run, with their time stamp; the old `report.html` is kept there as `…_old-report-version.html`.
- **Rebuild the pages** (e.g. after copying run folders from another computer): `python ../06_run-tests/make_reports.py`.
- **Disk space:** ≈ 2–3 MB per full run (mainly the coverage pages) → ≈ 2.5 GB for 1 000 runs. To archive, move old
  run folders elsewhere (zip); the history then shows the remaining runs.
- A direct `pytest` run has no code coverage (shown as "–"); the `.bat` files / `run_tests.py` measure it.
