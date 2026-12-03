"""STEP 05 – BEFORE AND AFTER: the test session (setup and teardown)

Written ONCE, used by all three tools (6a pytest, 6b Robot, 6c pywinauto):

    begin()         once before all tests:  is YOUR InstaFlow closed? (must be),
                                            report folder, back up your data
    start_test()    before every test:      CLEAN STATE (no InstaFlow left open,
                                            no key held down), fresh temporary
                                            image library, fresh settings, start
                                            the app, wait until ready
    end_test()      after every test:       screenshot if failed, close the app,
                                            release all keys, delete the library

EVERY TEST IS INDEPENDENT: it gets its own library, its own settings, its own
InstaFlow process and its own memory. Nothing from an earlier test -- passed or
failed -- can reach it. So any single test, any selection or all tests can run
in any combination and give the same result.
    end()           once after all tests:   restore your data exactly,
                                            save the command log (step 08)
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import app_driver
import profile_guard
import temp_image_library
from command_log import LOG
from keyword_library import Context

TESTS_DIR = Path(__file__).resolve().parents[1]
REPORTS_DIR = TESTS_DIR / "08_results__reports"


def safe_name(text: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in text)


class TestSession:
    __test__ = False          # tell pytest: this is not a test class

    def __init__(self, report_dir: Path):
        self.report_dir = Path(report_dir)
        self.guard = profile_guard.ProfileGuard()
        self.context: Optional[Context] = None
        self._library: Optional[Path] = None

    def begin(self) -> None:
        self.report_dir.mkdir(parents=True, exist_ok=True)
        LOG.phase("Session start (step 05)",
                  "Back up your real InstaFlow data before any test")
        if app_driver.instaflow_window_open():
            raise RuntimeError(
                "InstaFlow is open. Please close InstaFlow, then start the "
                "tests again. (Nothing was changed -- your data was not touched.)")
        self.guard.backup()

    def start_test(self, case_id: str, title: str) -> Context:
        LOG.begin_test(case_id, title)
        LOG.phase("Setup (step 05)",
                  "Clean state, fresh test data, start InstaFlow")
        app_driver.release_all_keys()
        if app_driver.instaflow_window_open():
            # Left over by an earlier test
            script = app_driver.find_script()
            app_driver.force_close_instaflow("python.exe")
        self._library = temp_image_library.create_test_library()
        self.guard.prepare_for_test(self._library)
        script = app_driver.find_script()
        app = app_driver.InstaFlowApp(script, self._library)
        self.context = Context(app, report_dir=self.report_dir)
        app.start()
        LOG.phase("Test steps (from test_cases.yaml)",
                  "Now the steps of the specification run")
        return self.context

    def end_test(self, case_id: str, failed: bool,
                 message: str = "") -> Optional[Path]:
        """Returns the path of the failure screenshot (or None)."""
        LOG.phase("Teardown (step 05)",
                  "Close InstaFlow and delete the test data")
        app = self.context.app if self.context else None
        screenshot = None
        try:
            if failed and app is not None and app.win is not None:
                screenshot = app.screenshot(
                    self.report_dir / "failure_screenshots"
                    / f"{safe_name(case_id)}.png")
        except Exception:
            screenshot = None
        finally:
            if app is not None:
                app.close()
            try:
                app_driver.release_all_keys()
            except Exception:
                pass
            if self._library is not None:
                self.guard.forget_library_cache(self._library)
                temp_image_library.remove_test_library(self._library)
            self.context = None
            self._library = None
            LOG.end_test("FAIL" if failed else "PASS",
                         message if failed else "")
        return screenshot

    def end(self) -> None:
        LOG.phase("Session end (step 05)",
                  "Restore your real InstaFlow data")
        try:
            self.guard.restore()
        finally:
            LOG.save(self.report_dir)
