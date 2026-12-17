# pytest – automated system test of InstaFlow

**What it is:** a keyword-driven test automation. The test cases are DATA (one CSV file, the test database);
the Python code only executes them. To change or add a test, edit the CSV – not the code.

## Folder
```
01_pytest/
├── 00_test-specifications/
│   └── 00_test-specification_main.csv   the test database: 72 test cases, 1 642 steps
├── requirements.txt                     packages (pinned, all with Windows wheels for Python 3.11)
└── python-desktop/
    ├── test_instaflow.py                reads the CSV, one pytest test per test case + testware check TW-01
    ├── conftest.py                      options --scenario / --show-app, headless Qt, exception capture
    ├── specification.py                 reads CSV + SRS, scenario selection, coverage (80/20) figures
    ├── instaflow_driver.py              keywords: file/feedback checks (all) + source driver (main.py, headless)
    ├── instaflow_exe_driver.py          the same keywords for InstaFlow.exe (Windows UI Automation, pywinauto)
    ├── build_verification.py            proves: InstaFlow.exe contains exactly the code of main.py
    ├── safety.py                        file-system guard around the app under test
    ├── data_factory.py                  generates all test data (images, names, RAW files …)
    ├── report_steps.py                  step log for the report (only reporting)
    └── pytest.ini                       markers smoke / full, xfail_strict, temp-folder policy, steps in the XML
```

## Two scenarios (80/20 rule)
| Scenario | Test cases | Requirements | Acceptance criteria | Code coverage main.py* | Time |
|---|---|---|---|---|---|
| **smoke** | 13 of 72 (18 %) | 24 / 24 (100 %) | 73 / 80 (91 %) | ≈ 90 % of the lines | ≈ 12 s + ≈ 1 min exe |
| **full** | 72 (100 %) | 24 / 24 | 80 / 80 (100 %) | ≈ 93 % of the lines | ≈ 40 s + ≈ 2 min exe |

\* measured headless; the rest is mainly unreachable code (see "Known defects", BUG-07) and the `__main__` block,
which runs in its own process (TC-09 start test).

The smoke test cases are long end-to-end workflows (copy, move, delete, preview, formats, target folder & rows,
failure handling, crash safety, settings & dark theme, the exe, 300 random operations, Mark Folder as Sorted) – so 20 % of the test cases
check more than 90 % of the acceptance criteria. Which test case belongs to which scenario: CSV column `scenario`.
The run checks the rule itself (TW-01: smoke ≤ 20 % of test cases, 100 % of requirements, ≥ 80 % of criteria).

## Run
One click: `tests/01_testware/06_run-tests/01_run-pytest-smoke.bat` / `02_run-pytest-full.bat` (report opens at the end).

In this folder (PyCharm terminal):
```bash
pip install -r ../requirements.txt
pytest --scenario smoke                 # smoke test
pytest --scenario full                  # every test case (default)
pytest -k "TC-07"                       # one test case
pytest --show-app -k "TC-01"            # watch the app while the test runs (source test cases)
```
Every run - also a direct `pytest` run - gets its own folder `tests/01_testware/07_reports/01_report-pytest/runs/<date>_<time>_<scenario>/`
(nothing is overwritten); `07_reports/01_report-pytest/report.html` shows all runs side by side.

## The test database (CSV, `;`-separated, UTF-8 – open in Excel, save as "CSV UTF-8")
`test_case ; requirement ; scenario ; test_object ; known_defect ; action ; target ; value ; acceptance_criterion`

The row with the test-case name starts a test case (requirement, scenario, test object, known defect are read
from it); the following rows are its further steps. Paths are relative to the sandbox of the test case and always
use `/`. Texts are compared with normalised white space; absolute sandbox paths are shown relative.

| Column | Values |
|---|---|
| `scenario` | `smoke` (smoke AND full) · `full` (only full) |
| `test_object` | `source` = `main/python/main.py` headless (every OS) · `exe` = `publish/python-windows/InstaFlow.exe` (Windows) |
| `known_defect` | empty, or `BUG-nn: description` → expected failure (xfail strict: when the defect is fixed, the test case turns red so the mark can be removed) |

### Keywords (action ; target ; value)
| Action | target | value | Meaning |
|---|---|---|---|
| `create_test_data` | data set | folder name | copy a generated data set into the sandbox (see below), optionally under another folder name |
| `write_file` | path | text or `hex:ff fe …` | create a file in the sandbox (e.g. a damaged log file) |
| `create_folder` | path | | create a folder in the sandbox |
| `start_app` / `restart_app` / `close_app` | | | start / restart (settings kept) / close the app |
| `start_as_program` | | | run `python main.py` like the exe does; then `check_program` |
| `open_folder` | path or `<cancel>` | | Step 1 – Open Folder (the folder dialog gets this path) |
| `select_target_folder` | path or `<cancel>` | | the … button of the target folder |
| `set_same_folder` | `on` / `off` | | checkbox "Use same folder as Step 1" |
| `type_target_path` | path | | type a target path character by character |
| `click` | element | repeat | `mode`, `load_subfolders`, `create_folders`, `add_row`, `delete`, `rotate_left`, `rotate_right`, `mark_sorted` |
| `click_row` | row | button | `pencil`, `key_button`, `save`, `cancel`, `up`, `down`, `remove` |
| `set_folder_name` / `type_folder_name` | row | name | ✎ → type → ✔ / ✎ → type (no save) |
| `set_key` | row | key | ⌨ → type → ✔ |
| `press` | key | repeat | `Right`, `Left`, `Ctrl+Right`, `Ctrl+Left`, `1`…`9`, `0`, letters, `D`, `Escape` |
| `answer_dialog` | `Yes`/`No`/`Cancel`/`OK` | | answer of the next question (without: Enter = default button) |
| `zoom` | `in`/`out` | steps | mouse wheel on the preview |
| `double_click_preview` · `resize_window` | · `WxH` | | |
| `inject_failure` | `copy` / `move_delete` / `delete` / `rename` | | the next file operation fails (I/O error simulation) |
| `kill_during_sorting` | source | `target, kills` | separate process moves all images; killed hard at random moments |
| `random_operations` | count | seed | random user operations, data integrity verified after each |
| `check_dialog` | title | text (contained) | the NEXT message of the app – every message must be verified |
| `check_dialog_answer` · `check_no_dialog` | text | | answer given / no unverified message |
| `check_text` / `check_contains` | element | text | `status`, `badge`, `preview_name`, `source`, `target_path`, `mode` |
| `check_copy` / `check_moved` | new path | original (`@ now here`) | byte-identical (SHA-256), time stamp / original gone |
| `remember_folder` / `check_same_files` | folder | folder now | all files identical (path, content, time stamp), e.g. after renaming |
| `check_file_unchanged` | path | | content, size and time stamp as generated |
| `check_file_exists` / `_missing`, `check_folder_exists` / `_missing` | path | | |
| `check_file_count` / `check_file_total` · `check_folder_list` | folder | n · names | files in folder / incl. sub-folders · sub-folders A–Z |
| `check_log_entries` / `check_log_line` | folder | n / `line: text` | instaflow_log.txt |
| `check_no_data_loss` | (`exactly once`) | | every original file content still exists (except confirmed deletions) |
| `check_image_count` / `check_image_list` / `check_current_image` | | | image list of the app |
| `check_preview` | `WxH` / `empty` | | pixel size of the previewed image |
| `check_preview_fits` · `check_rotation` · `check_zoom` | · degrees · factor | | whole image visible · rotation · zoom vs. fitted |
| `check_thumbnails` | `--###` | | 5 thumbnails, `#` shown, `-` empty |
| `check_rows` / `check_row` / `check_row_count` / `check_row_editing` | | | key–folder rows (5 at start) |
| `check_left_panel_scroll` | `none` / `visible` | | scroll bar of the left panel |
| `check_mode` · `check_style` · `check_enabled`/`disabled` · `check_readonly`/`editable` | | | |
| `check_setting` · `check_folder_dialog_start` | key · folder | value | remembered folders |
| `check_exe_present` · `check_exe_windows_gui_x64` · `check_exe_built_from_source` | exe | source | the release file |
| `check_no_violation` · `check_no_exception` · `check_duration_below` | | seconds | |

After the last step four automatic checks run in every test case: no unhandled exception, no file operation
outside the allowed folders, every app message verified, no file lost or corrupted.

## Stress tests (full scenario)
* TC-66: 2 000 random user operations on three data sets (incl. Unicode names, sub-folders, Mark Folder as Sorted),
  data integrity proven after EVERY single operation.
* TC-67: 1 000 images moved into 5 folders – every file exactly once, byte-identical, within time limits.
* TC-68: the app is killed hard 10 times while sorting 1 000 images – after every kill every file is complete, exactly once.
* TC-71: very large files (100 MB, 50 MB) – copy, move and delete byte-identical.
* TC-12 (smoke): 300 random operations · TC-08 (smoke): 3 hard kills with 300 images.

## Robustness (full scenario)
* TC-70: Unicode folder name ("Ferien Zürich 2026 – Fotos") – sort, move and Mark Folder as Sorted.
* TC-72: a damaged existing `instaflow_log.txt` (invalid UTF-8) does not stop sorting; the new entry is written.

## Data safety – how the tests protect your files
* **Test data is generated**, never taken from your folders (`data_factory.py`). Every test case gets a NEW sandbox
  in pytest's temp folder with freshly copied data – if a run is interrupted, nothing of yours is affected.
* **Guard around the app** (`safety.py`): inside the test, `os` / `shutil` / `open` of the app module are replaced.
  Copy, move, delete, create folder and write are only allowed inside the source and target folder the app was
  given, inside the sandbox. The only rename allowed is "Mark Folder as Sorted" (opened folder → folder_SORTED). Anything else is blocked BEFORE it happens and the test case fails.
* **Settings isolated:** source test cases use a private INI file; the exe test cases export your InstaFlow
  registry settings before and restore them afterwards.
* **Exe test cases:** keys are only sent while InstaFlow is the active window (never into another program); no other
  InstaFlow window may be open; the exe is always ended; its temp folders from hard kills are removed.
* **Oracle:** every file is identified by its SHA-256. After every test case (and in `random_operations` after every
  single operation) the automation proves that no original content is lost, corrupted or half-written, and that
  files disappeared only after a confirmed "Delete Image → Yes".
* Failed test cases keep their sandbox for analysis (last 3 runs, `pytest.ini`), passed ones are deleted.

## Test data sets (`create_test_data`)
`photos` (8 formats/ratios + non-images) · `formats` (all 40 supported extensions + 6 unsupported) · `aspect`
(1×1 px, 40:1, 1:40, 24 MP, 16:9, 9:16, 3:2, 2:3) · `names` (Unicode, emoji, spaces, 112-char name, upper-case
extensions) · `nested` (5 levels, same name twice) · `edge` (0 bytes, corrupt, truncated) · `raw` (real DNG RAW files,
one named .arw, one broken) · `single` · `pair` · `many` (300 images) · `thousand` (1 000 images, stress) · `large` (100 MB + 50 MB) · `empty` · `no_images` · `canary` (must never change).

## Known defects (found by this automation – marked in the CSV, test cases are expected to fail)
| ID | Test case | Defect |
|---|---|---|
| BUG-01 | TC-45 | ▲/▼ do not reorder rows: `_swap_rows()` swaps every list twice |
| BUG-02 | TC-58 | `.dib` is listed as supported but never previewed |
| BUG-03 | TC-46 | a custom key is reset to the default when a row is added/removed (`_refresh_key_labels()`) |
| BUG-04 | TC-54 | folder name `../outside` creates a folder outside the target folder (no validation) |
| BUG-05 | TC-14 | after opening a folder without images the previous image stays in the preview |
| BUG-06 | TC-23 | a rotated preview is not re-fitted when the window size changes |
| BUG-07 | TC-39 | re-checking "Use same folder as Step 1" has no effect (PyQt6: `int` state compared with `Qt.CheckState.Checked`) – images keep going to the custom target |

## Add a test case
1. Add rows to the CSV (new `TC-nn`, requirement, `full` or `smoke`, steps with `acceptance_criterion`).
2. Run `pytest -k TC-nn`. TW-01 tells you if a requirement / criterion / action is unknown or the 80/20 rule is broken.
