"""pytest set-up for InstaFlow.

Options
    --scenario smoke | full     which test cases run (default: full). Same as the markers -m smoke / -m full.
    --show-app                  show the app windows while the source tests run (default: headless)

What happens once per run
    * Qt runs headless ("offscreen") unless --show-app - no window pops up, the PC stays usable
    * main/python/main.py is loaded ONCE as a module (this is what the code coverage measures)
    * test data is generated once into a private cache folder (pytest temp folder)
    * unhandled exceptions inside the app are caught and make the running test case fail
      (without this, PyQt would end the whole test run)
"""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from data_factory import DataFactory          # noqa: E402
from instaflow_driver import SOURCE_FILE      # noqa: E402

CURRENT = {"driver": None}                     # the driver of the running test case (for the exception hook)


def pytest_addoption(parser):
    parser.addoption("--scenario", action="store", default="full", choices=("smoke", "full"),
                     help="smoke = the selected 20 %% of the test cases, full = all test cases")
    parser.addoption("--show-app", action="store_true", default=False,
                     help="show the app windows of the source tests (default: headless)")


STARTED = {}


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    if not config.getoption("--show-app"):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.*=false")
    # Started directly (PyCharm run button, "pytest" in a terminal) and not by run_tests.py:
    # the results get their own run folder in 07_reports/01_report-pytest/runs as well (nothing is overwritten).
    if getattr(config.option, "xmlpath", None) is None and not hasattr(config, "workerinput"):
        from datetime import datetime
        sys.path.insert(0, str(HERE.parents[1] / "06_run-tests"))
        import make_reports
        scenario = config.getoption("--scenario")
        make_reports.import_old_results()
        folder, prefix = make_reports.new_run_folder(scenario)
        config.option.xmlpath = str(folder / f"{prefix}_python-desktop_{make_reports.SCENARIO_NUMBER[scenario]}_{scenario}.xml")
        STARTED.update(scenario=scenario, folder=folder, prefix=prefix,
                       time=datetime.now().astimezone().isoformat(timespec="seconds"))


def pytest_unconfigure(config):
    """After a direct run: test record, report of the run, history and comparison."""
    if not STARTED:
        return
    try:
        import make_reports
        make_reports.write_environment(STARTED["scenario"], STARTED["time"], STARTED["folder"], STARTED["prefix"])
        history, report = make_reports.finish_run(STARTED["folder"])
        print(f"\nReport of this run: {report}\nHistory (all runs): {history}")
    except Exception as error:                      # reporting must never hide the test result
        print(f"\nReport could not be written: {error}")


def pytest_report_header(config):
    return [f"InstaFlow scenario: {config.getoption('--scenario')}", f"source under test: {SOURCE_FILE}"]


def _exception_hook(kind, value, traceback):
    driver = CURRENT["driver"]
    text = f"{kind.__name__}: {value}"
    if driver is not None and hasattr(driver, "exceptions"):
        driver.exceptions.append(text)
    else:
        sys.__excepthook__(kind, value, traceback)


@pytest.fixture(scope="session")
def qapp():
    from PyQt6.QtWidgets import QApplication
    sys.excepthook = _exception_hook
    app = QApplication.instance() or QApplication([sys.argv[0]])
    yield app


@pytest.fixture(scope="session")
def app_module(qapp):
    """main/python/main.py, loaded once (its __main__ block is not executed)."""
    spec = importlib.util.spec_from_file_location("instaflow_under_test", SOURCE_FILE)
    module = importlib.util.module_from_spec(spec)
    sys.modules["instaflow_under_test"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def data_factory(tmp_path_factory):
    return DataFactory(tmp_path_factory.mktemp("test-data-cache"))
