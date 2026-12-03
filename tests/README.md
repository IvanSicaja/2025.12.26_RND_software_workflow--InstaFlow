# InstaFlow – Test Suite

Comprehensive test suite for the **InstaFlow** desktop image sorting application.
Uses the same 8-step architecture as the WavePro test suite.

## Architecture

```
tests/
  01_what_to_test__test_specification/      test_cases.yaml (edit tests ONLY here)
  02_read_the_spec__spec_loader/            reads + validates the YAML
  03_translate_steps__keyword_library/      step name -> Python function
  04_real_commands__app_driver/             pywinauto: start, click, type, keys, scroll
                                            command_log: records every command
  05_before_and_after__setup_teardown/      backup/restore settings, temp images, session
  06_run_the_tests__test_runners/
      6a_pytest/                            pytest + parametrize from YAML
      6b_robot_framework/                   Robot Framework Dynamic Library
      6c_pywinauto_only/                    standalone runner, no framework
  07_choose_tests__test_selection/          selection popup + saved_test_selection.json
  08_results__reports/                      comparison report, screenshots
```

## Single Source of Truth

`01_what_to_test__test_specification/test_cases.yaml` is the **only** file you edit
to add, change or remove test cases. Every runner reads the same YAML,
executes the same steps and produces the same result.

## How to run

```bash
# 1. Install dependencies
pip install -r requirements-tests.txt

# 2. (Optional) Select which tests to run
python 07_choose_tests__test_selection/select_tests_to_run__test_selection_popup.py

# 3. Run with any of the three tools
pytest  06_run_the_tests__test_runners/6a_pytest/run_yaml_test_cases_with_pytest.py  --html=08_results__reports/6a_pytest/report.html --junitxml=08_results__reports/6a_pytest/junit.xml
robot   --outputdir 08_results__reports/6b_robot_framework  06_run_the_tests__test_runners/6b_robot_framework/run_specification.robot
python  06_run_the_tests__test_runners/6c_pywinauto_only/run_specification_without_framework.py

# 4. Compare results
python  08_results__reports/compare_and_combine_existing_reports.py
```

## Test isolation

Every test is independent: it gets its own temporary image library,
its own QSettings backup, its own InstaFlow process and its own memory.
Nothing from an earlier test -- passed or failed -- can reach it.

## File safety

InstaFlow's core promise is that **no file is ever damaged**. Rotation is
preview-only, copy uses `shutil.copy2`, move uses `shutil.move`, and the
only `os.remove` is behind a confirmation dialog. The test suite verifies
every file operation and proves that originals survive crashes.
