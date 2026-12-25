"""Deterministic failure triage; never executes jobs or mutates records."""
import argparse
import json
from pathlib import Path

AUTO_FIX = {"script_error", "orchestration_error", "verifier_error"}
PLATFORM = {"platform_transient"}
STOP = {
    "model_or_constraint_error", "invalid_solution", "protocol_change_required",
    "permission_or_budget_block", "unclear_failure",
}
COMMON_FLAGS = (
    "root_cause_known", "algorithm_and_protocol_unchanged", "duplicates_checked",
    "targeted_scope_known", "authorization_covers_rerun",
)
AUTO_REQUIREMENTS = [
    "Never rerun completed outputs that already passed independent verification.",
    "Resubmit only failed, missing, or never-submitted exact configuration keys after checking active jobs.",
    "Save old failure logs and terminal records before new jobs; record new submission receipts.",
    "Use a dated protocol/tool revision and its hashes when scripts or verifier code changed.",
    "Respect existing afterok edges or pre-register a remaining-scope chain; never release a failed dependency manually.",
]


def decide(case):
    if not isinstance(case, dict):
        raise ValueError("case must be an object")
    category = case.get("category")
    known = AUTO_FIX | PLATFORM | STOP | {"performance_regression", "capacity_wait"}
    if category not in known:
        raise ValueError(f"unknown failure category: {category!r}")
    base = {
        "category": category,
        "preserve_evidence": True,
        "blind_retry": False,
        "rerun": False,
        "scope": "none",
    }
    if category == "performance_regression":
        return {**base, "action": "record_negative", "reason": "Valid performance regression is evidence, not an execution fault; never rerun to cherry-pick."}
    if category == "capacity_wait":
        return {**base, "action": "wait_capacity", "reason": "Capacity is not a failure; retain queue state and schedule one bounded check."}
    if case.get("evidence_saved") is not True:
        return {**base, "action": "collect_evidence", "reason": "Save sacct state, exit codes, job IDs, and complete failure logs before any rerun decision."}
    if category in STOP:
        return {**base, "action": "stop_and_report", "reason": "Cause requires algorithm/protocol/user resolution or remains unclear; keep native dependencies closed."}
    missing = [name for name in COMMON_FLAGS if case.get(name) is not True]
    if category in PLATFORM and case.get("terminal_state_verified") is not True:
        missing.append("terminal_state_verified")
    if missing:
        return {**base, "action": "stop_and_report", "missing": missing,
                "reason": "Automatic correction is fail-closed until every required gate is true."}
    if category in AUTO_FIX:
        return {**base, "action": "repair_and_rerun_affected", "rerun": True, "scope": "affected_only",
                "requirements": list(AUTO_REQUIREMENTS),
                "reason": "Non-algorithm root cause is verified and model, budget, seeds, and comparison rules are unchanged."}
    return {**base, "action": "repair_platform_and_rerun_affected", "rerun": True, "scope": "affected_only",
            "requirements": list(AUTO_REQUIREMENTS) + ["Confirm whether failed dependencies cancelled downstream tasks before choosing requeue or a new remaining chain."],
            "reason": "Verified transient platform fault with confirmed terminal state and no duplicate active work."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    case = json.loads(args.input.read_text(encoding="utf-8-sig"))
    print(json.dumps(decide(case), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
