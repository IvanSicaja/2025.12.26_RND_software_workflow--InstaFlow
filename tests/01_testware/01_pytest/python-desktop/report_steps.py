"""Step log for the detailed report - only reporting, no test logic.

Every executed step is printed as one "STEP {json}" line (action, element, value, expected, actual,
result, time, requirement, acceptance criterion). run_tests.py stores the output in the JUnit XML,
make_reports.py builds the step tables of report.html from it. If a step fails, the remaining steps of
the test case are printed as "not executed", so the report always shows the whole test case.
"""
import json
import sys
import time
from contextlib import contextmanager
from datetime import datetime

EXPECTED = {
    "check_text": "{value}", "check_contains": "contains: {value}", "check_dialog": "[{target}] … {value} …",
    "check_no_dialog": "no message", "check_file_exists": "file exists", "check_file_missing": "file does not exist",
    "check_folder_exists": "folder exists", "check_folder_missing": "folder does not exist",
    "check_file_unchanged": "content, size and time stamp unchanged", "check_copy": "byte-identical copy of {value}, original unchanged",
    "check_moved": "byte-identical to {value}, original gone", "check_file_count": "{value} files", "check_file_total": "{value} files in total",
    "check_folder_list": "{value}", "check_log_entries": "{value} log entries", "check_log_line": "line {value}",
    "check_no_data_loss": "no file lost / corrupted", "check_duration_below": "≤ {value} s",
    "check_enabled": "enabled", "check_disabled": "disabled", "check_readonly": "read-only", "check_editable": "editable",
    "check_checked": "checked {value}", "check_style": "style contains {value}", "check_mode": "Mode: {target}",
    "check_image_count": "{target} images", "check_image_list": "{target}", "check_current_image": "{target}",
    "check_preview": "{target}", "check_preview_fits": "whole image visible, fills the view",
    "check_rotation": "{target}°", "check_zoom": "factor {target}", "check_zoom_scale_max": "scale ≤ {target}",
    "check_zoom_scale_min": "scale ≥ {target}", "check_thumbnails": "{target}", "check_row_count": "{target} rows",
    "check_row": "{value}", "check_rows": "{target}", "check_row_editing": "editing {value}", "check_setting": "{value}",
    "check_app_alive": "running", "check_window_title": "{target}", "check_exe_present": "file exists",
    "check_exe_windows_gui_x64": "64-bit Windows GUI program", "check_exe_built_from_source": "identical program code",
    "kill_during_sorting": "no file lost, none duplicated after every kill", "check_program": "{value}", "check_left_panel_scroll": "scroll bar: {target}",
    "check_same_files": "same files, content and time stamps as {target}",
    "start_as_program": "program reaches its event loop", "auto": "ok",
}


def record(test, requirement, scenario, test_object, number, action, target, value, criterion):
    return {"test_case": test, "requirement": requirement, "specification": scenario, "test_object": test_object,
            "step": number, "action": action, "target": target, "value": value,
            "expected": EXPECTED.get(action, "").format(target=target, value=value), "criterion": criterion,
            "started": datetime.now().astimezone().isoformat(timespec="milliseconds")}


def emit(entry):
    # one single write, starting and ending with a line break: output of the app's background
    # threads (e.g. a RAW decoder message) can never end up inside a STEP line
    sys.stdout.write("\nSTEP " + json.dumps(entry, ensure_ascii=False) + "\n")
    sys.stdout.flush()


@contextmanager
def step(entry, driver, later_steps):
    """with step(record(...), driver, [records of the following steps]):  run the step"""
    start = time.monotonic()
    try:
        yield
        entry["status"] = "passed"
    except BaseException as error:                    # also pytest.skip / xfail outcomes
        skipped = type(error).__name__ in ("Skipped", "NotSupported")
        entry.update(status="skipped" if skipped else "failed", message=str(error).strip()[:2000])
        raise
    finally:
        entry["duration"] = round(time.monotonic() - start, 3)
        try:
            entry["actual"] = driver.observe(entry["action"], entry["target"], entry["value"]) if driver else ""
        except Exception as error:                     # never let reporting hide the real result
            entry["actual"] = f"(could not be read: {error})"
        emit(entry)
        if entry["status"] != "passed":
            for later in later_steps:
                later.update(status="not executed", actual="", duration=0)
                emit(later)
