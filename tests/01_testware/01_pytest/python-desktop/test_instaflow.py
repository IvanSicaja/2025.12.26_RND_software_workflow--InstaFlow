"""pytest automation for InstaFlow - executes the test specification (keyword-driven).

It READS the test database   ../00_test-specifications/00_test-specification_main.csv
and the test basis           tests/00_test-basis/00_software-requirements-specification.xlsx

Every CSV row is one step: action ; target ; value. Every action is a method of the driver with the
same name (instaflow_driver.py / instaflow_exe_driver.py). To change a test, edit the CSV - this file
stays the same.

Run (in this folder):
    pytest --scenario smoke          smoke test (20 % of the test cases)
    pytest --scenario full           every test case (default)
    pytest -k "TC-07"                one test case
    pytest --show-app -k TC-01       watch the app while the test runs
One click with reports: tests/01_testware/06_run-tests/01_run-pytest-smoke.bat / 02_run-pytest-full.bat

Every test case runs in its own new sandbox folder (pytest temp folder) with freshly copied test data,
its own settings file and a file-system guard (safety.py). After the last step four automatic checks run:
no unhandled exception, no file operation outside the allowed folders, every app message verified,
no file lost or corrupted.
"""
import sys

import pytest

import report_steps
import safety
from conftest import CURRENT
from instaflow_driver import BaseDriver, NotSupported, SourceDriver
from specification import SCENARIOS, coverage, read_requirements, read_specification

CASES = read_specification()


def pytest_generate_tests(metafunc):
    if "case" in metafunc.fixturenames:
        scenario = metafunc.config.getoption("--scenario")
        selected = [c for c in CASES if c.in_scenario(scenario)]
        metafunc.parametrize("case", [
            pytest.param(c, id=c.name, marks=[getattr(pytest.mark, c.scenario), pytest.mark.full]) for c in selected])


def make_driver(case, tmp_path, request):
    sandbox = tmp_path / "sandbox"
    settings = tmp_path / "settings" / "instaflow.ini"
    data = request.getfixturevalue("data_factory")
    if case.test_object == "source":
        module = request.getfixturevalue("app_module")
        guard = safety.Guard(sandbox)
        uninstall = safety.install(module, guard)
        request.addfinalizer(uninstall)
        driver = SourceDriver(sandbox, data, settings, module, request.getfixturevalue("qapp"), guard)
        driver.install_dialogs(request.getfixturevalue("monkeypatch"))
        return driver
    if case.test_object == "exe":
        if sys.platform == "win32":
            from instaflow_exe_driver import ExeDriver
            return ExeDriver(sandbox, data, settings)
        return OfflineExeDriver(sandbox, data, settings)
    raise ValueError(f"{case.id}: test_object must be source or exe, not {case.test_object!r}")


class OfflineExeDriver(BaseDriver):
    """Not on Windows: the file checks of the exe run, everything that needs the running exe is skipped."""
    name = "exe (not on Windows)"

    def __getattr__(self, action):
        def unavailable(*_args):
            raise NotSupported(f"'{action}' needs the exe running on Windows - skipped on {sys.platform}")
        return unavailable


def test_specification(case, tmp_path, request):
    if case.known_defect:
        request.applymarker(pytest.mark.xfail(reason=f"known defect {case.known_defect}", strict=True))
    requirement = ", ".join(case.requirements)
    entries = [report_steps.record(case.name, requirement, case.scenario, case.test_object, s.number, s.action,
                                   s.target, s.value, s.criterion) for s in case.steps]
    driver = None
    try:
        driver = make_driver(case, tmp_path, request)
        CURRENT["driver"] = driver
        finals = driver.final_checks()
        entries += [report_steps.record(case.name, requirement, case.scenario, case.test_object, f"A{i}", "auto",
                                        name, "", "") for i, (name, _check) in enumerate(finals, start=1)]
        runs = [(s.action, s.target, s.value) for s in case.steps] + [(None, check, None) for _n, check in finals]
        for index, (entry, (action, target, value)) in enumerate(zip(entries, runs)):
            print(f"step {entry['step']}: {entry['action']} {entry['target']} {entry['value']}")
            with report_steps.step(entry, driver, entries[index + 1:]):
                try:
                    if action is None:
                        target()                                   # automatic final check
                    else:
                        method = getattr(driver, action, None)
                        if method is None or action.startswith("_"):
                            raise AttributeError(f"unknown action {action!r} for test object {case.test_object}")
                        method(target, value)
                except NotSupported as reason:
                    pytest.skip(str(reason))
    finally:
        CURRENT["driver"] = None
        if driver is not None:
            driver.close()


# ---------------------------------------------------------------------------
# Static test of the testware itself: is the specification complete, consistent and traceable?
# ---------------------------------------------------------------------------
def test_testware_specification(request):
    """TW-01: every requirement and acceptance criterion is tested; the smoke scenario follows the 80/20 rule."""
    from instaflow_exe_driver import ExeDriver
    requirements, criteria = read_requirements()
    problems = []
    ids = [c.id for c in CASES]
    for duplicate in sorted({i for i in ids if ids.count(i) > 1}):
        problems.append(f"{duplicate} is used more than once")
    for case in CASES:
        if case.scenario not in SCENARIOS:
            problems.append(f"{case.id}: scenario {case.scenario!r} (smoke or full)")
        if not case.requirements:
            problems.append(f"{case.id}: no requirement")
        for req in case.requirements:
            if req not in requirements:
                problems.append(f"{case.id}: {req} is not in the SRS")
        driver_class = SourceDriver if case.test_object == "source" else ExeDriver
        for step in case.steps:
            if not callable(getattr(driver_class, step.action, None)):
                problems.append(f"{case.id} step {step.number}: action {step.action!r} does not exist for {case.test_object}")
        for criterion in case.criteria:
            if criterion not in criteria:
                problems.append(f"{case.id}: {criterion} is not in the SRS")
            elif criteria[criterion][0] not in case.requirements:
                problems.append(f"{case.id}: {criterion} belongs to {criteria[criterion][0]}, not to {case.requirements}")
    full = coverage(CASES, requirements, criteria, "full")
    smoke = coverage(CASES, requirements, criteria, "smoke")
    if full["uncovered_requirements"]:
        problems.append(f"requirements without test case: {full['uncovered_requirements']}")
    if full["uncovered_criteria"]:
        problems.append(f"acceptance criteria without test step: {full['uncovered_criteria']}")
    if smoke["test_case_share"] > 0.20:
        problems.append(f"smoke test has {smoke['test_case_share']:.0%} of the test cases (max. 20 %)")
    if smoke["requirement_coverage"] < 1.0:
        problems.append(f"smoke test misses requirements {smoke['uncovered_requirements']}")
    if smoke["criteria_coverage"] < 0.80:
        problems.append(f"smoke test covers only {smoke['criteria_coverage']:.0%} of the acceptance criteria (min. 80 %)")
    for name, cov in (("smoke", smoke), ("full", full)):
        report_steps.emit({"test_case": "TW-01 Testware: specification complete, consistent and traceable",
                           "requirement": "", "specification": name, "step": name, "action": "coverage",
                           "target": SCENARIOS[name], "value": "",
                           "expected": "smoke: ≤ 20 % of test cases, 100 % of requirements, ≥ 80 % of acceptance criteria"
                           if name == "smoke" else "100 % of requirements and acceptance criteria",
                           "actual": f"{cov['test_cases']}/{cov['all_test_cases']} test cases ({cov['test_case_share']:.0%}), "
                                     f"{cov['requirements']}/{cov['all_requirements']} requirements "
                                     f"({cov['requirement_coverage']:.0%}), {cov['criteria']}/{cov['all_criteria']} "
                                     f"acceptance criteria ({cov['criteria_coverage']:.0%}), {cov['steps']} steps",
                           "status": "passed" if not problems else "failed", "duration": 0, "criterion": "",
                           "started": ""})
    assert not problems, "\n".join(problems)
