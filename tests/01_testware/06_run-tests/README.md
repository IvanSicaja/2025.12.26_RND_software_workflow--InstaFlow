# 06_run-tests – run the InstaFlow test automation

| File | Does | Report |
|---|---|---|
| `00_install-test-requirements.bat` | installs `../01_pytest/requirements.txt` (once, or after an update) | – |
| `01_run-pytest-smoke.bat` | smoke test: 13 of 69 test cases (19 %), all requirements | `../07_reports/01_report-pytest/report.html` |
| `02_run-pytest-full.bat` | full test: all 69 test cases (incl. stress tests) | same report (both runs side by side) |
| `00_select-scenario.ini` | default scenario for `python run_tests.py` without argument | – |
| `run_tests.py` | does the work: `python run_tests.py smoke` / `full` / `both` | |
| `make_reports.py` | builds `report.html` from the result files (run alone to rebuild) | |

- **Start:** double-click, or from `cmd`. Add `nopause` to skip the pause and the opening of the report (CI):
  `02_run-pytest-full.bat nopause`.
- **Python:** the `.bat` files use the project's virtual environment (`.venv` or `venv` in the project root),
  else `py -3.11`, else `python`. The line `Python: …` at the start shows which one.
- **Exit code:** 0 = everything passed (known defects count as expected failures), 1 = something failed.
- **Exe test cases (TC-10, TC-11, TC-60)** drive `publish/python-windows/InstaFlow.exe` with Windows UI Automation:
  close InstaFlow before the run and don't use mouse/keyboard while they run (about 1–2 minutes). On other
  operating systems they are reported as skipped.
- **Data safety:** the run only deletes the previous result files of the same scenario in
  `../07_reports/01_report-pytest/`. All test data lives in pytest's temporary folders.
