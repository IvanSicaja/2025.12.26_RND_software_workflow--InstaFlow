"""STEP 02 – READ THE SPEC: load and validate test_cases.yaml

This module is the FIRST import everywhere. It installs a custom
MetaPathFinder so that Python can import files whose names contain
hyphens (the long descriptive names used in every step folder).

It also provides:
    load_specification()         → list of TestCase
    load_selected_test_cases()   → only the selected test cases
    run_test_case(context, case) → runs all steps of one test case
"""
from __future__ import annotations

import importlib.abc
import importlib.machinery
import importlib.util
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional

import yaml

# ---------------------------------------------------------------------------
#  Step-file finder: makes files with hyphens importable
# ---------------------------------------------------------------------------

TESTS = Path(__file__).resolve().parents[1]

# Short import name  →  actual filename (without .py)
MODULE_FILES = {
    "keyword_library":      "03_translate_steps__keyword_library/"
                            "connect_testcase_with_right_function_and_run_test_steps__keyword_library",
    "app_driver":           "04_real_commands__app_driver/"
                            "control_the_app__app_driver",
    "command_log":          "04_real_commands__app_driver/"
                            "record_every_command__command_log",
    "profile_guard":        "05_before_and_after__setup_teardown/"
                            "backup_and_restore_settings__profile_guard",
    "temp_image_library":   "05_before_and_after__setup_teardown/"
                            "create_and_delete_test_images__temp_image_library",
    "session":              "05_before_and_after__setup_teardown/"
                            "prepare_and_cleanup_every_test__unified_test_structure__session",
}


class _StepFileFinder(importlib.abc.MetaPathFinder):
    """Allows  ``import keyword_library``  to find the long-named file."""

    def find_spec(self, fullname, path, target=None):
        relative = MODULE_FILES.get(fullname)
        if relative is None:
            return None
        source = TESTS / (relative + ".py")
        if not source.is_file():
            return None
        loader = importlib.machinery.SourceFileLoader(fullname, str(source))
        return importlib.util.spec_from_file_location(
            fullname, str(source), loader=loader,
            submodule_search_locations=[])


sys.meta_path.insert(0, _StepFileFinder())

# ---------------------------------------------------------------------------
#  Data classes
# ---------------------------------------------------------------------------

@dataclass
class StepCall:
    """One step from the YAML: either an action or a check."""
    name: str
    values: list
    __test__ = False        # tell pytest: not a test

    @property
    def is_check(self) -> bool:
        return "Should" in self.name


@dataclass
class TestCase:
    """One test case from the YAML."""
    id: str
    title: str
    principle: str
    goal: str
    steps: List[StepCall] = field(default_factory=list)
    __test__ = False        # tell pytest: not a test class


# ---------------------------------------------------------------------------
#  Load and validate
# ---------------------------------------------------------------------------

_SPEC_FILE = TESTS / "01_what_to_test__test_specification" / "test_cases.yaml"


def load_specification(path: Optional[Path] = None) -> List[TestCase]:
    """Read test_cases.yaml and return a list of TestCase objects.

    Validates:
      - no duplicate IDs
      - every test case has at least one check step (contains "Should")
      - every step name is known in the keyword library (lazy import)
    """
    path = path or _SPEC_FILE
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    cases: List[TestCase] = []
    seen_ids: set = set()

    for entry in raw["test_cases"]:
        cid = entry["id"]
        if cid in seen_ids:
            raise ValueError(f"Duplicate test case ID: {cid}")
        seen_ids.add(cid)

        steps: List[StepCall] = []
        for step_dict in entry.get("steps", []):
            if not isinstance(step_dict, dict) or len(step_dict) != 1:
                raise ValueError(f"{cid}: each step must be a single-key dict, got {step_dict}")
            name, raw_value = next(iter(step_dict.items()))
            # normalise value to a list of strings
            if isinstance(raw_value, (list, tuple)):
                values = [str(v) for v in raw_value]
            elif raw_value is None:
                values = []
            else:
                # split on comma for multi-value steps (e.g. "1, Nature")
                text = str(raw_value)
                if "," in text and not text.startswith('"'):
                    values = [v.strip() for v in text.split(",")]
                else:
                    values = [text]
            steps.append(StepCall(name=name, values=values))

        has_check = any(s.is_check for s in steps)
        if not has_check:
            raise ValueError(f"{cid} '{entry['title']}' has no check step "
                             f"(a step whose name contains 'Should').")

        cases.append(TestCase(
            id=cid,
            title=entry["title"],
            principle=entry.get("principle", ""),
            goal=entry.get("goal", ""),
            steps=steps,
        ))

    return cases


def validate_steps(cases: List[TestCase]) -> None:
    """Check that every step name is registered in the keyword library.

    Called after the keyword library has been imported, so that all
    @step decorators have run.
    """
    from keyword_library import KEYWORDS, find_keyword
    unknown = []
    for case in cases:
        for step in case.steps:
            try:
                find_keyword(step.name)
            except KeyError:
                unknown.append(f"  {case.id}: {step.name}")
    if unknown:
        raise ValueError(
            "Unknown steps (not registered with @step in keyword_library):\n"
            + "\n".join(unknown))


# ---------------------------------------------------------------------------
#  Run a test case
# ---------------------------------------------------------------------------

def run_test_case(context: Any, case: TestCase) -> None:
    """Execute every step of a test case in order."""
    from keyword_library import execute_step
    from command_log import LOG

    LOG.step(f"--- {case.id} {case.title} ---")
    for step in case.steps:
        execute_step(context, step.name, step.values)


# ---------------------------------------------------------------------------
#  Test selection (env var INSTAFLOW_TESTS)
# ---------------------------------------------------------------------------

def selected_ids() -> Optional[List[str]]:
    """Read the INSTAFLOW_TESTS environment variable (comma-separated IDs).
    Returns None if not set (= run all).
    """
    env = os.environ.get("INSTAFLOW_TESTS", "").strip()
    if not env:
        return None
    return [tid.strip() for tid in env.split(",") if tid.strip()]


def load_selected_test_cases(path: Optional[Path] = None) -> List[TestCase]:
    """Load only the selected test cases (or all if no selection)."""
    cases = load_specification(path)
    ids = selected_ids()
    if ids is None:
        return cases
    id_set = set(ids)
    return [c for c in cases if c.id in id_set]
