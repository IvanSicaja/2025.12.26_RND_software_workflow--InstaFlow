# tests – InstaFlow, structured according to ISTQB

| Folder | ISTQB term | Contents |
|---|---|---|
| `00_test-basis/` | **Test basis** – what the software shall do | `00_software-requirements-specification.xlsx` (IF-SRS-001): 24 requirements, 80 acceptance criteria, traceability, data-safety risks, reference data. |
| `01_testware/` | **Testware** – everything to plan, run and report the tests | `01_pytest/` (test database CSV + automation), `06_run-tests/` (one-click run files), `07_reports/` (test reports). `02_gherkin` … `05_selenium` are empty (not used for InstaFlow). |

**Traceability chain:** requirement `REQ-nn` → acceptance criterion `AC-nn.m` → test case `TC-nn` / test step
(CSV column `acceptance_criterion`) → automated test → test report (`07_reports/01_report-pytest/report.html` =
history of all runs side by side; every run is kept in `runs/<date>_<time>_<scenario>/`; all testing tools compared in
`07_reports/06_report-comparison/comparison-report.html`).
The automation checks this chain itself on every run (test `TW-01`).

**Test objects:** `main/python/main.py` (the source) and `publish/python-windows/InstaFlow.exe` (the release).
The test case `TC-10` proves that the exe contains exactly the code of `main.py`, so the results of the source test cases also apply to the exe.

**Automated testing:** `01_testware/06_run-tests/`
1. once: `00_install-test-requirements.bat`
2. `01_run-pytest-smoke.bat` (13 test cases, 18 %) or `02_run-pytest-full.bat` (all 72 test cases)
3. the report opens automatically.

**Data safety:** the tests never touch your own files. All test data is generated into pytest's temporary
folders; a guard blocks every file operation of the app outside the test folders. Details: `01_testware/01_pytest/README.md`.
