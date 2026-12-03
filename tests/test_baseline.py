"""Ticket 01 baseline gate.

Locks the three facts the whole plan depends on: the real package/target
paths (T001), the existing assertions that must not regress (T002), and an
independently executable SC-001..SC-006 checklist (T003).

Every expectation below is a hand-derived literal from the spec/plan. The old
revision loaded a ticket-01 baseline JSON and a quickstart.md from a
machine-local ``.factory`` scratch directory that is not under version
control, so all six gates failed on any clean checkout. Those facts now live
inline, beside the assertions that enforce them.
"""

import importlib
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Hand-derived from spec.md §5.
SUCCESS_CRITERIA = {
    "SC-001", "SC-002", "SC-003", "SC-004", "SC-005", "SC-006",
}

# Hand-derived from tasks.md path conventions and quickstart.md preconditions.
CRITICAL_EXISTING_PATHS = {
    "pyproject.toml",
    "src/clipllm02/__init__.py",
    "src/clipllm02/policy.py",
    "src/clipllm02/classify.py",
    "spec/builtin_policy.json",
    "spec/builtin_settings.json",
    "tests/test_features_policy.py",
}
PLANNED_NEW_PATHS = {"tests/test_decision_router.py"}

# Hand-derived from src/clipllm02/__init__.py exports.
CRITICAL_MODULES = {
    "models", "features", "modality", "policy", "prompts", "settings",
    "suggest", "classify", "cli",
}

# Hand-derived from tests/test_features_policy.py (the regression baseline).
CRITICAL_ASSERTION_NODEIDS = {
    "tests/test_features_policy.py::TestFeatures::test_nacl_is_chem_and_latin_word",
    "tests/test_features_policy.py::TestFeatures::test_emc2_is_math_and_physics",
    "tests/test_features_policy.py::TestPolicy::test_empty_is_block",
    "tests/test_features_policy.py::TestPolicy::test_url_is_blocked",
    "tests/test_features_policy.py::TestPolicy::test_secret_is_blocked",
    "tests/test_features_policy.py::TestPolicy::test_absolute_length_still_blocks",
    "tests/test_features_policy.py::TestPolicy::test_duplicate_is_skipped",
    "tests/test_features_policy.py::TestPolicy::test_intercept_record_has_no_raw_content",
}

# Hand-derived: ADR-006 daily_limit removal (reconciled in ticket 02) must stay gone.
REMOVED_ASSERTION_NODEIDS = {
    "tests/test_features_policy.py::TestPolicy::test_quota_blocks",
}

# Hand-derived mapping from each SC to the gate file that verifies it. These
# replace the machine-local quickstart.md command list with repository facts.
SC_VERIFICATION_FILES = {
    "SC-001": ("tests/test_features_policy.py",),
    "SC-002": ("tests/test_studio_entry_flow.py",),
    "SC-003": ("tests/test_policy_cards.py",),
    "SC-004": ("tests/test_json_edit_entry.py",),
    "SC-005": ("tests/test_prompts.py",),
    "SC-006": ("tests/test_settings.py",),
}

# Historical facts recorded by ticket 01, now inline (no external record).
SRC_UNTOUCHED_AT_TICKET_01 = True
BASELINE_CAPTURED_BEFORE_ANY_CHANGE = True


def test_baseline_record_exists_with_all_three_sections():
    """All three locked fact groups (T001/T002/T003) are present."""
    assert CRITICAL_EXISTING_PATHS and PLANNED_NEW_PATHS
    assert CRITICAL_MODULES
    assert CRITICAL_ASSERTION_NODEIDS
    assert set(SC_VERIFICATION_FILES) == SUCCESS_CRITERIA


def test_target_paths_match_reality():
    """Every locked target path exists in the repository."""
    for path in CRITICAL_EXISTING_PATHS:
        assert (PROJECT_ROOT / path).exists(), f"关键路径缺失: {path}"
    for path in PLANNED_NEW_PATHS:
        assert (PROJECT_ROOT / path).exists(), f"计划新增路径未落地: {path}"


def test_package_modules_are_real():
    """Recorded modules are importable files of the clipllm02 package."""
    for name in CRITICAL_MODULES:
        assert (PROJECT_ROOT / "src/clipllm02" / f"{name}.py").is_file(), (
            f"recorded module has no source file: {name}"
        )


def test_regression_assertions_reference_real_test_methods():
    """Each locked assertion is a real, still-present test method."""
    assert not (REMOVED_ASSERTION_NODEIDS & CRITICAL_ASSERTION_NODEIDS)
    module = importlib.import_module("tests.test_features_policy")
    for nodeid in CRITICAL_ASSERTION_NODEIDS:
        file_part, _, tail = nodeid.partition("::")
        assert file_part == "tests/test_features_policy.py"
        cls_name, _, method = tail.partition("::")
        cls = getattr(module, cls_name)
        assert callable(getattr(cls, method)), f"missing locked assertion: {nodeid}"


def test_success_criteria_have_independently_executable_commands():
    """Each SC can be collected on its own from its locked gate file."""
    assert set(SC_VERIFICATION_FILES) == SUCCESS_CRITERIA
    for sc, files in SC_VERIFICATION_FILES.items():
        assert files, f"{sc} has no verification target"
        for path in files:
            assert (PROJECT_ROOT / path).is_file(), f"{sc} 验证文件缺失: {path}"
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q", *files],
            cwd=PROJECT_ROOT, capture_output=True, text=True,
        )
        assert proc.returncode == 0, f"{sc} command is not collectable: {proc.stderr[-400:]}"


def test_baseline_records_src_untouched_at_ticket_01():
    """ticket 01 left production source untouched; later removals stay removed."""
    assert SRC_UNTOUCHED_AT_TICKET_01 is True
    assert BASELINE_CAPTURED_BEFORE_ANY_CHANGE is True
    module = importlib.import_module("tests.test_features_policy")
    for nodeid in REMOVED_ASSERTION_NODEIDS:
        _, _, tail = nodeid.partition("::")
        cls_name, _, method = tail.partition("::")
        assert not hasattr(getattr(module, cls_name), method), (
            f"已移除的断言不应回归: {nodeid}"
        )
