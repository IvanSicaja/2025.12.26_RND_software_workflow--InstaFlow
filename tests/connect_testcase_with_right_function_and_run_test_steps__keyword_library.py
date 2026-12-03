"""STEP 03 – TRANSLATE STEPS: keyword library

Maps every step name from test_cases.yaml to a Python function.
The @step decorator registers the function in KEYWORDS.

Two kinds of steps:
    ACTION  – does something (click, type, navigate, sort)
    CHECK   – verifies something ("Should ...") → calls _check()

All functions receive (context, *values) where context.app is the
InstaFlowApp driver and context.memory is a dict for inter-step data.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# ---------------------------------------------------------------------------
#  Context: shared state for one test run
# ---------------------------------------------------------------------------

@dataclass
class Context:
    """Shared state passed to every keyword function."""
    app: Any                          # InstaFlowApp instance (step 04)
    report_dir: Path = Path(".")      # where to save screenshots / logs
    memory: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
#  Keyword registry
# ---------------------------------------------------------------------------

@dataclass
class Keyword:
    name: str
    function: Callable
    value_count: int

    @property
    def is_check(self) -> bool:
        return "Should" in self.name


KEYWORDS: Dict[str, Keyword] = {}


def step(name: str, values: int = 1):
    """Decorator: register a function as a keyword step."""
    def decorator(fn: Callable) -> Callable:
        KEYWORDS[name] = Keyword(name=name, function=fn, value_count=values)
        return fn
    return decorator


def find_keyword(name: str) -> Keyword:
    """Look up a keyword by name. Raises KeyError if not found."""
    if name not in KEYWORDS:
        raise KeyError(f"Unknown step: '{name}'. "
                       f"Register it with @step('{name}') in keyword_library.py")
    return KEYWORDS[name]


def execute_step(context: Context, name: str, values: list) -> Any:
    """Find a keyword by name and call its function."""
    from command_log import LOG
    kw = find_keyword(name)
    kind = "check" if kw.is_check else "step"
    LOG.log_step(kind, name, values)
    return kw.function(context, *values)


# ---------------------------------------------------------------------------
#  Check helper
# ---------------------------------------------------------------------------

def _check(description: str, actual: Any, expected: Any,
           ok: Optional[bool] = None) -> None:
    """Log a comparison; raise AssertionError if not ok."""
    from command_log import LOG
    if ok is None:
        ok = (str(actual) == str(expected))
    status = "PASS" if ok else "FAIL"
    LOG.log_check(description, actual, expected, status)
    if not ok:
        raise AssertionError(
            f"CHECK FAILED: {description}\n"
            f"  expected: {expected}\n"
            f"  actual:   {actual}")


# ---------------------------------------------------------------------------
#  Utility: file hashing
# ---------------------------------------------------------------------------

def _file_hash(path: str) -> str:
    """SHA-256 hash of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


# ===========================================================================
#  ACTION KEYWORDS
# ===========================================================================

@step("Open Test Image Folder")
def open_test_image_folder(ctx: Context, folder_type: str) -> None:
    """Open the specified test image folder in the app."""
    ctx.app.open_test_folder(folder_type)


@step("Press Key")
def press_key(ctx: Context, key_name: str) -> None:
    """Press a single key (Left, Right, D, etc.)."""
    ctx.app.press_key(key_name)


@step("Press Sort Key")
def press_sort_key(ctx: Context, key: str) -> None:
    """Press a sort key (1-9, 0, a-z)."""
    ctx.app.press_sort_key(key)


@step("Press Ctrl Plus R")
def press_ctrl_r(ctx: Context, _: str = "true") -> None:
    """Press Ctrl+R to rotate clockwise."""
    ctx.app.press_ctrl_r()


@step("Press Ctrl Plus L")
def press_ctrl_l(ctx: Context, _: str = "true") -> None:
    """Press Ctrl+L to rotate counter-clockwise."""
    ctx.app.press_ctrl_l()


@step("Press Delete And Confirm")
def press_delete_and_confirm(ctx: Context, _: str = "true") -> None:
    """Press D and confirm the delete dialog."""
    ctx.app.press_delete_and_confirm()


@step("Press Delete And Cancel")
def press_delete_and_cancel(ctx: Context, _: str = "true") -> None:
    """Press D and cancel the delete dialog."""
    ctx.app.press_delete_and_cancel()


@step("Navigate To Last Image")
def navigate_to_last(ctx: Context, _: str = "true") -> None:
    """Navigate to the last image in the list."""
    ctx.app.navigate_to_last_image()


@step("Navigate To Image")
def navigate_to_image(ctx: Context, index: str) -> None:
    """Navigate to a specific image by index."""
    ctx.app.navigate_to_image(int(index))


@step("Navigate Through All Images")
def navigate_through_all(ctx: Context, _: str = "true") -> None:
    """Navigate through every image (Right key) to test loading."""
    ctx.app.navigate_through_all_images()


@step("Set Mode")
def set_mode(ctx: Context, mode: str) -> None:
    """Set the sorting mode (COPY or MOVE)."""
    ctx.app.set_mode(mode)


@step("Create Test Folder Row", values=2)
def create_test_folder_row(ctx: Context, key: str, name: str) -> None:
    """Set a folder name in the specified row."""
    ctx.app.set_folder_row(int(key), name)


@step("Create Folders")
def create_folders(ctx: Context, _: str = "true") -> None:
    """Click the Create Folders button."""
    ctx.app.click_create_folders()


@step("Create Subfolders In Target", values=3)
def create_subfolders_in_target(ctx: Context, *names: str) -> None:
    """Create subfolders directly in the target directory."""
    ctx.app.create_subfolders_in_target(list(names))


@step("Click Button")
def click_button(ctx: Context, button_text: str) -> None:
    """Click a button by its text."""
    ctx.app.click_button(button_text.strip('"'))


@step("Click Row Move Down")
def click_row_move_down(ctx: Context, row: str) -> None:
    """Click the Move Down button on a folder row."""
    ctx.app.click_row_move_down(int(row))


@step("Click Row Move Up")
def click_row_move_up(ctx: Context, row: str) -> None:
    """Click the Move Up button on a folder row."""
    ctx.app.click_row_move_up(int(row))


@step("Click Row Delete")
def click_row_delete(ctx: Context, row: str) -> None:
    """Click the Delete button on a folder row."""
    ctx.app.click_row_delete(row)


@step("Set Folder Name In Row", values=2)
def set_folder_name_in_row(ctx: Context, row: str, name: str) -> None:
    """Set the folder name in a specific row."""
    ctx.app.set_folder_name_in_row(int(row), name)


@step("Uncheck Same Folder Checkbox")
def uncheck_same_folder(ctx: Context, _: str = "true") -> None:
    """Uncheck the 'Use same folder as Step 1' checkbox."""
    ctx.app.uncheck_same_folder_checkbox()


@step("Check Same Folder Checkbox")
def check_same_folder(ctx: Context, _: str = "true") -> None:
    """Check the 'Use same folder as Step 1' checkbox."""
    ctx.app.check_same_folder_checkbox()


@step("Set Custom Target Path")
def set_custom_target_path(ctx: Context, path_name: str) -> None:
    """Set a custom target path."""
    ctx.app.set_custom_target_path(path_name)


@step("Scroll Mouse Wheel Up")
def scroll_wheel_up(ctx: Context, clicks: str) -> None:
    """Scroll the mouse wheel up on the image view."""
    ctx.app.scroll_wheel(int(clicks), direction="up")


@step("Scroll Mouse Wheel Down")
def scroll_wheel_down(ctx: Context, clicks: str) -> None:
    """Scroll the mouse wheel down on the image view."""
    ctx.app.scroll_wheel(int(clicks), direction="down")


@step("Double Click Image")
def double_click_image(ctx: Context, _: str = "true") -> None:
    """Double-click the image to reset the view."""
    ctx.app.double_click_image()


@step("Maximize Window")
def maximize_window(ctx: Context, _: str = "true") -> None:
    """Maximize the application window."""
    ctx.app.maximize_window()


@step("Restore Window")
def restore_window(ctx: Context, _: str = "true") -> None:
    """Restore the application window from maximized."""
    ctx.app.restore_window()


@step("Resize Window", values=2)
def resize_window(ctx: Context, width: str, height: str) -> None:
    """Resize the application window."""
    ctx.app.resize_window(int(width), int(height))


@step("Close InstaFlow")
def close_instaflow(ctx: Context, _: str = "true") -> None:
    """Close the InstaFlow application."""
    ctx.app.close()


@step("Start InstaFlow")
def start_instaflow(ctx: Context, _: str = "true") -> None:
    """Start a fresh InstaFlow instance."""
    ctx.app.start()


@step("Dismiss Dialog")
def dismiss_dialog(ctx: Context, _: str = "true") -> None:
    """Dismiss any open dialog."""
    ctx.app.dismiss_dialog()


@step("Perform Multiple Sort Operations")
def perform_multiple_sorts(ctx: Context, count: str) -> None:
    """Perform N sort operations to fill the log."""
    ctx.app.perform_multiple_sorts(int(count))


# ===========================================================================
#  MEMORY KEYWORDS (remember values for later checks)
# ===========================================================================

@step("Remember Current Image Path")
def remember_image_path(ctx: Context, key: str) -> None:
    """Remember the current image's file path."""
    ctx.memory[f"path_{key}"] = ctx.app.current_image_path()


@step("Remember Current Image Hash")
def remember_image_hash(ctx: Context, key: str) -> None:
    """Remember the SHA-256 hash of the current image file."""
    path = ctx.app.current_image_path()
    ctx.memory[f"hash_{key}"] = _file_hash(path)
    ctx.memory[f"path_{key}"] = path


@step("Remember Image Count")
def remember_image_count(ctx: Context, key: str) -> None:
    """Remember the current image count."""
    ctx.memory[f"count_{key}"] = ctx.app.image_count()


@step("Remember Row Count")
def remember_row_count(ctx: Context, key: str) -> None:
    """Remember the current number of folder rows."""
    ctx.memory[f"row_count_{key}"] = ctx.app.folder_row_count()


@step("Remember All File Hashes")
def remember_all_hashes(ctx: Context, key: str) -> None:
    """Remember SHA-256 hashes of ALL images in the current folder."""
    hashes = {}
    for path in ctx.app.all_image_paths():
        hashes[path] = _file_hash(path)
    ctx.memory[f"all_hashes_{key}"] = hashes


# ===========================================================================
#  CHECK KEYWORDS
# ===========================================================================

@step("Should Window Title Start With")
def should_title_start_with(ctx: Context, expected: str) -> None:
    title = ctx.app.window_title()
    _check("Window title starts with", title, expected,
           ok=title.startswith(expected))


@step("Should Startup Time Be Below Seconds")
def should_startup_time_below(ctx: Context, max_seconds: str) -> None:
    elapsed = ctx.app.startup_time()
    _check("Startup time (seconds)", f"{elapsed:.1f}", max_seconds,
           ok=elapsed < float(max_seconds))


@step("Should Window Minimum Width Be At Least")
def should_min_width(ctx: Context, width: str) -> None:
    actual = ctx.app.window_minimum_width()
    _check("Minimum width", actual, width,
           ok=actual >= int(width))


@step("Should Window Minimum Height Be At Least")
def should_min_height(ctx: Context, height: str) -> None:
    actual = ctx.app.window_minimum_height()
    _check("Minimum height", actual, height,
           ok=actual >= int(height))


@step("Should Text Be Visible")
def should_text_visible(ctx: Context, text: str) -> None:
    text = text.strip('"')
    visible = ctx.app.text_exists(text)
    _check(f"Text visible: '{text}'", visible, True)


@step("Should Button Exist")
def should_button_exist(ctx: Context, button_text: str) -> None:
    button_text = button_text.strip('"')
    exists = ctx.app.button_exists(button_text)
    _check(f"Button exists: '{button_text}'", exists, True)


@step("Should Image Count Be")
def should_image_count(ctx: Context, expected: str) -> None:
    actual = ctx.app.image_count()
    _check("Image count", actual, int(expected))


@step("Should Current Index Be")
def should_current_index(ctx: Context, expected: str) -> None:
    actual = ctx.app.current_index()
    _check("Current index", actual, int(expected))


@step("Should Current Index Be Last")
def should_index_be_last(ctx: Context, _: str = "true") -> None:
    actual = ctx.app.current_index()
    expected = ctx.app.image_count() - 1
    _check("Current index is last", actual, expected)


@step("Should Image Be Displayed")
def should_image_displayed(ctx: Context, _: str = "true") -> None:
    displayed = ctx.app.is_image_displayed()
    _check("Image is displayed", displayed, True)


@step("Should Source Bar Show Folder Path")
def should_source_bar_show_path(ctx: Context, _: str = "true") -> None:
    shows = ctx.app.source_bar_shows_path()
    _check("Source bar shows folder path", shows, True)


@step("Should Thumbnail Strip Be Filled")
def should_thumbnails_filled(ctx: Context, _: str = "true") -> None:
    filled = ctx.app.thumbnail_strip_filled()
    _check("Thumbnail strip is filled", filled, True)


@step("Should Thumbnail Strip Be Updated")
def should_thumbnails_updated(ctx: Context, _: str = "true") -> None:
    updated = ctx.app.thumbnail_strip_updated()
    _check("Thumbnail strip updated", updated, True)


@step("Should File Exist At Source")
def should_file_at_source(ctx: Context, _: str = "true") -> None:
    path = ctx.memory.get("path_source", "")
    exists = os.path.isfile(path)
    _check(f"File exists at source", exists, True)


@step("Should File Not Exist At Source")
def should_file_not_at_source(ctx: Context, _: str = "true") -> None:
    path = ctx.memory.get("path_source", "")
    exists = os.path.isfile(path)
    _check(f"File NOT at source", exists, False)


@step("Should File Exist In Target Subfolder")
def should_file_in_target(ctx: Context, subfolder: str) -> None:
    exists = ctx.app.file_exists_in_target_subfolder(subfolder)
    _check(f"File exists in target/{subfolder}", exists, True)


@step("Should Source File Hash Be Unchanged")
def should_hash_unchanged(ctx: Context, key: str) -> None:
    path = ctx.memory.get(f"path_{key}", "")
    if not os.path.isfile(path):
        _check(f"File still exists for hash check", False, True)
        return
    current = _file_hash(path)
    expected = ctx.memory.get(f"hash_{key}", "")
    _check(f"File hash unchanged ({key})", current, expected)


@step("Should All Source Hashes Be Unchanged")
def should_all_hashes_unchanged(ctx: Context, key: str) -> None:
    hashes = ctx.memory.get(f"all_hashes_{key}", {})
    for path, expected_hash in hashes.items():
        if os.path.isfile(path):
            current = _file_hash(path)
            _check(f"Hash unchanged: {os.path.basename(path)}", current, expected_hash)


@step("Should Moved File Hash Match")
def should_moved_hash_match(ctx: Context, key: str) -> None:
    expected = ctx.memory.get(f"hash_{key}", "")
    actual = ctx.app.last_moved_file_hash()
    _check("Moved file hash matches original", actual, expected)


@step("Should Duplicate Be Handled Safely")
def should_duplicate_handled(ctx: Context, _: str = "true") -> None:
    safe = ctx.app.duplicate_handled_safely()
    _check("Duplicate file handled safely", safe, True)


@step("Should Log Entry Exist For Operation")
def should_log_entry(ctx: Context, operation: str) -> None:
    exists = ctx.app.log_entry_exists(operation)
    _check(f"Log entry for {operation}", exists, True)


@step("Should Badge Show")
def should_badge_show(ctx: Context, text: str) -> None:
    shows = ctx.app.badge_shows(text)
    _check(f"Badge shows '{text}'", shows, True)


@step("Should Image Count Decreased By")
def should_count_decreased(ctx: Context, amount: str) -> None:
    before_key = [k for k in ctx.memory if k.startswith("count_")]
    if before_key:
        before = ctx.memory[before_key[0]]
    else:
        before = ctx.memory.get("count_before_move",
                                ctx.memory.get("count_before_delete", 0))
    actual = ctx.app.image_count()
    _check("Image count decreased", before - actual, int(amount))


@step("Should Image Count Be Same As")
def should_count_same(ctx: Context, key: str) -> None:
    expected = ctx.memory.get(f"count_{key}", 0)
    actual = ctx.app.image_count()
    _check("Image count unchanged", actual, expected)


@step("Should No Error Occur")
def should_no_error(ctx: Context, _: str = "true") -> None:
    error = ctx.app.last_error()
    _check("No error occurred", error, None, ok=(error is None))


@step("Should Log File Exist")
def should_log_file_exist(ctx: Context, _: str = "true") -> None:
    exists = ctx.app.log_file_exists()
    _check("Log file exists", exists, True)


@step("Should Last Log Entry Contain")
def should_log_contain(ctx: Context, text: str) -> None:
    contains = ctx.app.last_log_entry_contains(text)
    _check(f"Last log entry contains '{text}'", contains, True)


@step("Should Last Log Entry Contain Timestamp")
def should_log_timestamp(ctx: Context, _: str = "true") -> None:
    has_ts = ctx.app.last_log_entry_has_timestamp()
    _check("Last log entry has timestamp", has_ts, True)


@step("Should Last Log Entry Contain File Path")
def should_log_filepath(ctx: Context, _: str = "true") -> None:
    has_path = ctx.app.last_log_entry_has_filepath()
    _check("Last log entry has file path", has_path, True)


@step("Should Log Entry Count Be At Most")
def should_log_count_max(ctx: Context, max_count: str) -> None:
    count = ctx.app.log_entry_count()
    _check("Log entry count at most", count, int(max_count),
           ok=count <= int(max_count))


@step("Should Same Folder Checkbox Be Checked")
def should_same_folder_checked(ctx: Context, _: str = "true") -> None:
    checked = ctx.app.same_folder_checkbox_checked()
    _check("Same folder checkbox checked", checked, True)


@step("Should Target Path Equal Source Path")
def should_target_eq_source(ctx: Context, _: str = "true") -> None:
    equals = ctx.app.target_path_equals_source()
    _check("Target path equals source path", equals, True)


@step("Should Target Path Equal")
def should_target_path_equal(ctx: Context, path_name: str) -> None:
    equals = ctx.app.target_path_equals(path_name)
    _check(f"Target path equals '{path_name}'", equals, True)


@step("Should Folder Row Contain Name")
def should_row_contain(ctx: Context, name: str) -> None:
    contains = ctx.app.folder_row_contains_name(name)
    _check(f"Folder row contains '{name}'", contains, True)


@step("Should Folder Rows Be Sorted Alphabetically")
def should_rows_sorted(ctx: Context, _: str = "true") -> None:
    sorted_ok = ctx.app.folder_rows_sorted_alphabetically()
    _check("Folder rows sorted A-Z", sorted_ok, True)


@step("Should Folder Name In Row Be", values=2)
def should_folder_name(ctx: Context, row: str, name: str) -> None:
    actual = ctx.app.folder_name_in_row(int(row))
    _check(f"Folder name in row {row}", actual, name)


@step("Should Row Count Increased By")
def should_row_count_increased(ctx: Context, amount: str) -> None:
    before_key = [k for k in ctx.memory if k.startswith("row_count_")]
    before = ctx.memory[before_key[0]] if before_key else 0
    actual = ctx.app.folder_row_count()
    _check("Row count increased", actual - before, int(amount))


@step("Should Row Count Be Same As")
def should_row_count_same(ctx: Context, key: str) -> None:
    expected = ctx.memory.get(f"row_count_{key}", 0)
    actual = ctx.app.folder_row_count()
    _check("Row count unchanged", actual, expected)


@step("Should Button Text Contain")
def should_button_text(ctx: Context, text: str) -> None:
    text = text.strip('"')
    contains = ctx.app.button_text_contains(text)
    _check(f"Button text contains '{text}'", contains, True)


@step("Should Image Be Zoomed In")
def should_zoomed_in(ctx: Context, _: str = "true") -> None:
    zoomed = ctx.app.is_zoomed_in()
    _check("Image is zoomed in", zoomed, True)


@step("Should Image Be Zoomed Out")
def should_zoomed_out(ctx: Context, _: str = "true") -> None:
    zoomed = ctx.app.is_zoomed_out()
    _check("Image is zoomed out", zoomed, True)


@step("Should Image Be Rotated")
def should_rotated(ctx: Context, _: str = "true") -> None:
    rotated = ctx.app.is_rotated()
    _check("Image is rotated", rotated, True)


@step("Should View Be Reset")
def should_view_reset(ctx: Context, _: str = "true") -> None:
    reset = ctx.app.is_view_reset()
    _check("View is reset", reset, True)


@step("Should Folder Exist In Target")
def should_folder_exist(ctx: Context, name: str) -> None:
    exists = ctx.app.folder_exists_in_target(name)
    _check(f"Folder '{name}' exists in target", exists, True)


@step("Should Delete Confirmation Appear")
def should_delete_dialog(ctx: Context, _: str = "true") -> None:
    appeared = ctx.app.delete_confirmation_visible()
    _check("Delete confirmation dialog appeared", appeared, True)


@step("Should Window Be Maximized")
def should_maximized(ctx: Context, _: str = "true") -> None:
    maximized = ctx.app.is_maximized()
    _check("Window is maximized", maximized, True)


@step("Should Window Not Be Maximized")
def should_not_maximized(ctx: Context, _: str = "true") -> None:
    maximized = ctx.app.is_maximized()
    _check("Window is not maximized", maximized, False)


@step("Should All Buttons Be Visible")
def should_all_buttons_visible(ctx: Context, _: str = "true") -> None:
    visible = ctx.app.all_buttons_visible()
    _check("All buttons visible", visible, True)


@step("Should All Buttons Be Inside Window")
def should_buttons_inside(ctx: Context, _: str = "true") -> None:
    inside = ctx.app.all_buttons_inside_window()
    _check("All buttons inside window", inside, True)


@step("Should Last Folder Setting Be Restored")
def should_last_folder_restored(ctx: Context, _: str = "true") -> None:
    restored = ctx.app.last_folder_setting_restored()
    _check("last_folder setting restored", restored, True)


@step("Should Last Target Folder Setting Be Restored")
def should_last_target_restored(ctx: Context, _: str = "true") -> None:
    restored = ctx.app.last_target_folder_setting_restored()
    _check("last_target_folder setting restored", restored, True)


@step("Should All Images Load Without Error")
def should_all_load(ctx: Context, _: str = "true") -> None:
    loaded = ctx.app.all_images_loaded_ok()
    _check("All images loaded without error", loaded, True)
