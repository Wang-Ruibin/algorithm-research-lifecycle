#!/usr/bin/env python3
"""Validate generic algorithm-research evidence structure without executing experiments."""

import argparse
import json
import math
from pathlib import Path
import re
import sys
import subprocess

if __package__:
    from .slurm_dependencies import plan, verify_snapshot, read_snapshot
else:
    from slurm_dependencies import plan, verify_snapshot, read_snapshot


PERFORMANCE_KINDS = {"pilot", "confirmation", "full", "ablation"}
EXPERIMENT_KINDS = PERFORMANCE_KINDS | {"component", "diagnostic"}
STAGES = {"prepared", "submitted", "running", "terminal_unverified", "audited", "closed"}
SHA256 = re.compile(r"[0-9a-f]{64}")
IDENTITY_FIELDS = ("source_archive_sha256", "binary_sha256", "protocol_sha256", "archive_sha256")


def _positive_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _nonnegative_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _require(errors, condition, message):
    if not condition:
        errors.append(message)


def _validate_policy(document, errors):
    policy = document.get("policy")
    _require(errors, isinstance(policy, dict), "policy must be an object")
    if not isinstance(policy, dict):
        return {}, []
    formal_opponent = policy.get("formal_opponent")
    _require(errors, formal_opponent in {"published_reference", "certified_external_reference"},
             "policy.formal_opponent must be published_reference or certified_external_reference")
    if formal_opponent == "certified_external_reference":
        reference_sha = policy.get("external_reference_sha256")
        _require(errors, isinstance(reference_sha, str) and SHA256.fullmatch(reference_sha) is not None,
                 "certified external reference needs external_reference_sha256")
    _require(errors, policy.get("internal_comparisons") == "diagnostic_only",
             "internal comparisons must be diagnostic_only")
    seeds = policy.get("seeds")
    _require(errors, isinstance(seeds, list) and seeds and all(isinstance(x, int) and not isinstance(x, bool) for x in seeds),
             "policy.seeds must be a nonempty list of integers")
    if isinstance(seeds, list):
        _require(errors, len(set(seeds)) == len(seeds), "policy.seeds contains duplicates")
        _require(errors, policy.get("runs_per_configuration") == len(seeds),
                 "runs_per_configuration must equal the fixed seed-list length")
    _require(errors, _nonnegative_int(policy.get("max_nonexempt_controls")),
             "max_nonexempt_controls must be a nonnegative integer")
    _require(errors, policy.get("parameter_cap_scope", "final_adoption") in {"final_adoption", "all_gates"},
             "parameter_cap_scope must be final_adoption or all_gates")
    exemptions = policy.get("exemptions", [])
    _require(errors, isinstance(exemptions, list), "policy.exemptions must be a list")
    authorized = set()
    if isinstance(exemptions, list):
        for index, entry in enumerate(exemptions):
            _require(errors, isinstance(entry, dict), f"exemption {index} must be an object")
            if not isinstance(entry, dict):
                continue
            name = entry.get("class")
            _require(errors, isinstance(name, str) and bool(name), f"exemption {index} needs a class")
            _require(errors, entry.get("authorized") is True, f"exemption {name} is not explicitly authorized")
            _require(errors, isinstance(entry.get("reason"), str) and bool(entry["reason"]),
                     f"exemption {name} needs a reason")
            if entry.get("authorized") is True and isinstance(name, str):
                authorized.add(name)
    return policy, authorized


def _validate_controls(document, authorized, errors, enforce_limit):
    controls = document.get("controls")
    _require(errors, isinstance(controls, dict), "controls must be an object")
    if not isinstance(controls, dict):
        return
    _require(errors, controls.get("complete_audit") is True,
             "a complete active/hard-coded control audit is required")
    entries = controls.get("entries")
    _require(errors, isinstance(entries, list), "controls.entries must be a list")
    if not isinstance(entries, list):
        return
    names = set()
    nonexempt = 0
    for index, entry in enumerate(entries):
        _require(errors, isinstance(entry, dict), f"control {index} must be an object")
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        _require(errors, isinstance(name, str) and bool(name), f"control {index} needs a name")
        if isinstance(name, str):
            _require(errors, name not in names, f"duplicate control: {name}")
            names.add(name)
        if entry.get("active") is not True:
            continue
        value = entry.get("value")
        _require(errors, isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value),
                 f"active control {name} needs a finite numeric value")
        category = entry.get("class")
        _require(errors, isinstance(category, str) and bool(category), f"active control {name} needs a class")
        if category not in authorized:
            nonexempt += 1
    policy = document.get("policy")
    limit = policy.get("max_nonexempt_controls") if isinstance(policy, dict) else None
    if enforce_limit and _nonnegative_int(limit):
        _require(errors, nonexempt <= limit,
                 f"active nonexempt controls {nonexempt} exceed the project limit {limit}")


def _validate_experiment(experiment, policy, errors):
    label = experiment.get("id", "<missing-id>") if isinstance(experiment, dict) else "<not-an-object>"
    if not isinstance(experiment, dict):
        errors.append("every experiment must be an object")
        return
    kind = experiment.get("kind")
    stage = experiment.get("stage")
    _require(errors, isinstance(experiment.get("id"), str) and bool(experiment["id"]), "experiment needs an id")
    _require(errors, kind in EXPERIMENT_KINDS, f"{label}: unsupported experiment kind {kind}")
    _require(errors, stage in STAGES, f"{label}: unsupported stage {stage}")
    _require(errors, isinstance(experiment.get("candidate"), str) and bool(experiment["candidate"]),
             f"{label}: candidate identity is required")
    _require(errors, experiment.get("cross_version_best_merged") is False,
             f"{label}: cross-version/node best merging is forbidden")
    if kind in PERFORMANCE_KINDS or "tasks" in experiment:
        batches = experiment.get("batch_count")
        _require(errors, _positive_int(batches) and _positive_int(experiment.get("tasks"))
                 and batches <= experiment["tasks"], f"{label}: invalid batch_count")
        if (_positive_int(batches) and batches > 1) or "continuation" in experiment:
            chain = _object(experiment, "continuation")
            _require(errors, chain.get("strategy") == "pre_submit"
                     and chain.get("dependency") == "afterok"
                     and chain.get("resident_process") is False
                     and all(chain.get(k) is True for k in ("whole_array","audit_required","fail_closed")),
                     f"{label}: native afterok chain with whole-array audit required")
            try:
                sizes = chain.get("sizes")
                graph = plan(sizes, chain.get("max_array_size"), chain.get("free_entries"))
                _require(errors, len(sizes) == batches and sum(sizes) == experiment.get("tasks"),
                         f"{label}: batch sizes do not cover all tasks")
                if stage != "prepared" or "release_snapshot" in chain:
                    verify_snapshot(graph, chain.get("release_snapshot"))
            except ValueError as exc:
                errors.append(f"{label}: {exc}")
            if stage != "prepared":
                _require(errors, chain.get("dependencies_verified") is True,
                         f"{label}: verify scheduler dependencies")
            if stage in ("audited", "closed"):
                _require(errors, _positive_int(chain.get("verified_batches"))
                         and chain.get("verified_batches") == batches,
                         f"{label}: incomplete batch audits")
        entries = experiment.get("scheduler_entries")
        _require(errors, experiment.get("slurm_layout") in ("array", "individual"),
                 f"{label}: use a Slurm array or individual jobs")
        _require(errors, _positive_int(entries) and _positive_int(experiment.get("tasks"))
                 and entries == experiment["tasks"],
                 f"{label}: scheduler_entries must equal tasks")
        solves = experiment.get("solves_per_entry")
        _require(errors, _positive_int(solves) and solves == 1,
                 f"{label}: exactly one solve per Slurm entry is required")
        if stage in {"running", "terminal_unverified", "audited", "closed"}:
            _require(errors, experiment.get("queue_verified") is True,
                     f"{label}: verify individual Slurm entries with squeue or accounting")
    if kind not in PERFORMANCE_KINDS:
        return

    seeds = policy.get("seeds", [])
    configurations = experiment.get("configurations")
    runs = experiment.get("runs_per_configuration")
    tasks = experiment.get("tasks")
    _require(errors, experiment.get("seeds") == seeds, f"{label}: seed set differs from the frozen policy")
    _require(errors, runs == len(seeds), f"{label}: runs per configuration differ from the seed policy")
    _require(errors, _positive_int(configurations), f"{label}: configurations must be positive")
    if _positive_int(configurations) and isinstance(runs, int):
        _require(errors, tasks == configurations * runs, f"{label}: tasks != configurations × runs")
    _require(errors, experiment.get("unique_seed_keys") == tasks,
             f"{label}: unique configuration/seed keys differ from tasks")
    for field in ("source_frozen", "binary_frozen", "budget_frozen", "protocol_frozen_before_results"):
        _require(errors, experiment.get(field) is True, f"{label}: {field} must be true")
    _require(errors, experiment.get("reference") == policy.get("formal_opponent"),
             f"{label}: formal performance must use the frozen external reference")
    node = experiment.get("node")
    _require(errors, isinstance(node, str) and bool(node), f"{label}: execution node is required")
    _require(errors, experiment.get("nodes_used") == [node],
             f"{label}: an experiment must use exactly one declared node")
    if kind == "full":
        _require(errors, node in policy.get("allowed_full_nodes", []),
                 f"{label}: node {node} is not authorized for full runs")
    if stage in {"audited", "closed"}:
        _require(errors, experiment.get("terminal_states_verified") is True,
                 f"{label}: all expected terminal states must be verified")
        _require(errors, experiment.get("independent_replays") == tasks,
                 f"{label}: independent replay count must equal tasks")
        _require(errors, experiment.get("invalid_published") == 0,
                 f"{label}: invalid published solutions are present")
        _require(errors, experiment.get("late_published") == 0,
                 f"{label}: late published solutions are present")
        for field in IDENTITY_FIELDS:
            value = experiment.get(field)
            _require(errors, isinstance(value, str) and SHA256.fullmatch(value) is not None,
                     f"{label}: {field} must be a SHA-256 hex digest")
        groups = experiment.get("groups")
        _require(errors, isinstance(groups, dict) and bool(groups), f"{label}: nonempty groups are required")
        losses = 0
        grouped_configurations = 0
        if isinstance(groups, dict):
            for group_name, group in groups.items():
                _require(errors, isinstance(group, dict), f"{label}/{group_name}: group must be an object")
                if not isinstance(group, dict):
                    continue
                count = group.get("configurations")
                outcomes = [group.get(key) for key in ("win", "tie", "loss")]
                _require(errors, _positive_int(count), f"{label}/{group_name}: invalid configuration count")
                _require(errors, all(_nonnegative_int(value) for value in outcomes),
                         f"{label}/{group_name}: outcomes must be nonnegative integers")
                if _positive_int(count) and all(_nonnegative_int(value) for value in outcomes):
                    _require(errors, sum(outcomes) == count,
                             f"{label}/{group_name}: win + tie + loss != configurations")
                    grouped_configurations += count
                    losses += group["loss"]
            _require(errors, grouped_configurations == configurations,
                     f"{label}: grouped configurations do not cover the experiment exactly once")
        negatives = experiment.get("negative_cases")
        _require(errors, isinstance(negatives, list), f"{label}: negative_cases must be a list")
        if isinstance(negatives, list):
            identifiers = [row.get("configuration_id") for row in negatives if isinstance(row, dict)]
            _require(errors, len(identifiers) == len(negatives) and len(set(identifiers)) == len(identifiers),
                     f"{label}: negative cases need unique configuration_id values")
            _require(errors, len(negatives) == losses,
                     f"{label}: negative-case table size must equal the group loss total")


def _rows(document):
    rows = document.get("experiments", [])
    return rows if isinstance(rows, list) else []


def _object(document, key):
    value = document.get(key, {})
    return value if isinstance(value, dict) else {}


def _audited(document, kind):
    return [row for row in _rows(document)
            if isinstance(row, dict) and row.get("kind") == kind and row.get("stage") in {"audited", "closed"}]


def _validate_gate(document, gate, errors):
    experiments = _rows(document)
    if gate == "release":
        pending = [row for row in experiments if isinstance(row, dict)
                   and row.get("stage") == "submitted" and "continuation" in row]
        _require(errors, len(pending) == 1, "release needs exactly one submitted chain")
        for row in pending:
            _require(errors, _positive_int(row.get("tasks")), "release needs a frozen task count")
            if row.get("kind") == "full":
                _require(errors, bool(_audited(document, "pilot")) and row.get("full_scale_authorized") is True,
                         "release needs an audited pilot and full-scale authorization")
    if gate == "pilot":
        _require(errors, bool(_audited(document, "pilot")), "pilot gate needs an audited pilot")
    if gate == "full-plan":
        _require(errors, bool(_audited(document, "pilot")), "full-plan gate needs an audited pilot")
        planned = [row for row in experiments if isinstance(row, dict)
                   and row.get("kind") == "full" and row.get("stage") == "prepared"]
        _require(errors, bool(planned), "full-plan gate needs a prepared full experiment")
        _require(errors, any(row.get("full_scale_authorized") is True for row in planned),
                 "full-plan gate needs explicit full-scale authorization")
    if gate in {"full", "adopt", "publish"}:
        _require(errors, bool(_audited(document, "full")), f"{gate} gate needs an audited full experiment")
    if gate in {"adopt", "publish"}:
        decisions = _object(document, "decisions")
        full = _audited(document, "full")
        _require(errors, decisions.get("quality_gate_passed") is True, "quality gate has not passed")
        _require(errors, decisions.get("parameter_gate_passed") is True, "parameter gate has not passed")
        _require(errors, decisions.get("adopted") is True, "adoption decision is not affirmative")
        if full:
            _require(errors, any(row.get("candidate") == decisions.get("candidate") for row in full),
                     "adopted candidate does not match an audited full candidate")
    if gate == "publish":
        claims = _object(document, "claims")
        _require(errors, _object(document, "decisions").get("innovation_review_passed") is True,
                 "innovation review has not passed")
        _require(errors, claims.get("literature_reviewed") is True, "direct literature review is missing")
        _require(errors, claims.get("same_budget_ablation") is True, "same-budget ablation is missing")
        _require(errors, claims.get("ablation_reference") == _object(document, "policy").get("formal_opponent"),
                 "ablation performance must use the frozen external reference")
        _require(errors, claims.get("bounded_scope") is True, "publication claim scope must be bounded")
        _require(errors, claims.get("global_first_claim") is False, "unsupported global-first claim is present")
    if gate == "close":
        _require(errors, all(isinstance(row, dict) and row.get("stage") in {"audited", "closed"}
                             for row in experiments), "all experiments must be audited before closure")
        closure = _object(document, "closure")
        _require(errors, closure.get("active_jobs") == 0, "active jobs remain")
        for field in ("raw_results_archived", "terminal_states_verified", "cleanup_evidence",
                      "pointer_and_losses_synchronized", "current_validation_passed", "git_synced"):
            _require(errors, closure.get(field) is True, f"closure.{field} must be true")


def validate(document, gate):
    errors = []
    _require(errors, isinstance(document, dict), "document must be an object")
    if not isinstance(document, dict):
        return ["document must be an object"]
    _require(errors, document.get("schema_version") == 1, "schema_version must be 1")
    _require(errors, document.get("objective") in {"maximize", "minimize"},
             "objective must be maximize or minimize")
    policy, authorized = _validate_policy(document, errors)
    cap_scope = policy.get("parameter_cap_scope", "final_adoption")
    enforce_limit = cap_scope == "all_gates" or gate in {"adopt", "publish"}
    _validate_controls(document, authorized, errors, enforce_limit)
    experiments = document.get("experiments")
    _require(errors, isinstance(experiments, list) and bool(experiments), "experiments must be a nonempty list")
    if isinstance(experiments, list):
        identifiers = [row.get("id") for row in experiments if isinstance(row, dict)]
        _require(errors, len(identifiers) == len(experiments) and len(set(identifiers)) == len(identifiers),
                 "experiment ids must be present and unique")
        for experiment in experiments:
            _validate_experiment(experiment, policy, errors)
    _validate_gate(document, gate, errors)
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, help="UTF-8 JSON experiment record")
    parser.add_argument("--gate", required=True, choices=("release", "pilot", "full-plan", "full", "adopt", "publish", "close"))
    args = parser.parse_args(argv)
    try:
        document = json.loads(args.record.read_text(encoding="utf-8"))
        errors = validate(document, args.gate)
        if args.gate == "release" and not errors:
            row = next(r for r in document["experiments"]
                       if r.get("stage") == "submitted" and "continuation" in r)
            chain = row["continuation"]
            graph = plan(chain["sizes"], chain["max_array_size"], chain["free_entries"])
            read_snapshot(graph, chain["release_snapshot"]["receipts"])
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(json.dumps({"gate": args.gate, "passed": False, "errors": [str(exc)]}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "gate": args.gate,
        "passed": not errors,
        "errors": errors,
        "scope": ("Live check of held dependencies only. Does not release jobs or certify results."
                  if args.gate == "release" else
                  "structural checks only; not scientific correctness, originality, scheduler state or proof of quality"),
    }, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
