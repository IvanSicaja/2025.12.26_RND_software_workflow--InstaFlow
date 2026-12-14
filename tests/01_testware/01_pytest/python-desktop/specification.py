"""Reads the test basis and the test specification - the single source of truth of the automation.

    tests/00_test-basis/00_software-requirements-specification.xlsx     requirements + acceptance criteria
    ../00_test-specifications/00_test-specification_main.csv            all test cases (the test database)

CSV (semicolon separated, UTF-8):
    test_case ; requirement ; scenario ; test_object ; known_defect ; action ; target ; value ; acceptance_criterion
A row with a test_case name starts a new test case (requirement, scenario, test_object, known_defect are read
from that row); the following rows with an empty test_case cell are its further steps.

    scenario      smoke = part of the smoke test AND the full test,  full = only in the full test
    test_object   source = main/python/main.py (headless, every OS),  exe = publish/python-windows/InstaFlow.exe
    known_defect  empty, or the ID + description of a known defect -> the test case is expected to fail
                  ("xfail strict": if it suddenly passes, pytest reports it so the entry can be removed)
"""
import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SPEC_FILE = HERE.parent / "00_test-specifications" / "00_test-specification_main.csv"
SRS_FILE = ROOT / "tests" / "00_test-basis" / "00_software-requirements-specification.xlsx"
SCENARIOS = {"smoke": "Smoke test - the 20 % of the test cases that check the most (run first, after every build)",
             "full": "Full test - every test case (release / regression)"}
TC_PATTERN = re.compile(r"^(TC-\d{2,3}) (.+)$")


@dataclass
class Step:
    number: int
    action: str
    target: str
    value: str
    criterion: str


@dataclass
class TestCase:
    id: str
    title: str
    requirements: list
    scenario: str
    test_object: str
    known_defect: str
    steps: list = field(default_factory=list)

    @property
    def name(self):
        return f"{self.id} {self.title}"

    @property
    def criteria(self):
        found = []
        for step in self.steps:
            for criterion in re.split(r"[,\s]+", step.criterion.strip()):
                if criterion and criterion not in found:
                    found.append(criterion)
        return found

    def in_scenario(self, scenario):
        return scenario == "full" or self.scenario == scenario


def read_specification(path=SPEC_FILE):
    cases, current = [], None
    with open(path, newline="", encoding="utf-8-sig") as file:
        for line, row in enumerate(csv.DictReader(file, delimiter=";"), start=2):
            row = {k: (v or "").strip() for k, v in row.items()}
            if row["test_case"]:
                match = TC_PATTERN.match(row["test_case"])
                if not match:
                    raise ValueError(f"{path.name} line {line}: test case must look like 'TC-01 Title', not {row['test_case']!r}")
                current = TestCase(match[1], match[2], [r.strip() for r in row["requirement"].split(",") if r.strip()],
                                   row["scenario"], row["test_object"], row["known_defect"])
                cases.append(current)
            if current is None:
                raise ValueError(f"{path.name} line {line}: step before the first test case")
            if row["action"]:
                current.steps.append(Step(len(current.steps) + 1, row["action"], row["target"], row["value"],
                                          row.get("acceptance_criterion", "")))
    return cases


def read_requirements(path=SRS_FILE):
    """-> ({REQ-ID: title}, {AC-ID: (REQ-ID, criterion text)})"""
    from openpyxl import load_workbook
    workbook = load_workbook(path, read_only=True, data_only=True)
    requirements, criteria = {}, {}
    for row in workbook["Requirements"].iter_rows(min_row=5, values_only=True):
        if row[0] and str(row[0]).startswith("REQ-"):
            requirements[str(row[0])] = str(row[1])
    for row in workbook["Acceptance Criteria"].iter_rows(min_row=5, values_only=True):
        if row[0] and str(row[0]).startswith("AC-"):
            criteria[str(row[0])] = (str(row[1]), str(row[3]))
    workbook.close()
    return requirements, criteria


def coverage(cases, requirements, criteria, scenario):
    selected = [c for c in cases if c.in_scenario(scenario)]
    reqs = {r for c in selected for r in c.requirements}
    acs = {a for c in selected for a in c.criteria}
    return {
        "scenario": scenario,
        "test_cases": len(selected), "all_test_cases": len(cases),
        "test_case_share": len(selected) / len(cases) if cases else 0,
        "requirements": len(reqs & set(requirements)), "all_requirements": len(requirements),
        "requirement_coverage": len(reqs & set(requirements)) / len(requirements) if requirements else 0,
        "criteria": len(acs & set(criteria)), "all_criteria": len(criteria),
        "criteria_coverage": len(acs & set(criteria)) / len(criteria) if criteria else 0,
        "uncovered_requirements": sorted(set(requirements) - reqs),
        "uncovered_criteria": sorted(set(criteria) - acs),
        "steps": sum(len(c.steps) for c in selected),
    }
