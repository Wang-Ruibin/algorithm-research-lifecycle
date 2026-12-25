"""Verify array task terminal accounting without non-portable sacct fields."""
import argparse
import json
from pathlib import Path
import subprocess


def verify_array(parent, expected, node=None):
    if not str(parent).isdigit() or int(parent) <= 0:
        raise ValueError("parent must be a positive numeric job ID")
    if type(expected) is not int or expected < 1:
        raise ValueError("expected must be a positive integer")
    parent = str(parent)
    raw = subprocess.check_output(
        ["sacct", "-X", "--array", "-j", parent, "-nP", "--format=JobID,State,ExitCode,NodeList"],
        text=True, timeout=120,
    )
    selected = []
    for line in raw.splitlines():
        fields = line.split("|")
        if len(fields) < 4:
            continue
        job_id, state, exit_code, node_name = fields[:4]
        if job_id.startswith(parent + "_") and "." not in job_id:
            selected.append((job_id, state, exit_code, node_name))
    if len(selected) != expected:
        raise ValueError(f"{parent}: accounting rows {len(selected)} != expected {expected}")
    bad = [row for row in selected if row[1] != "COMPLETED" or row[2] != "0:0"]
    if bad:
        raise ValueError(f"{parent}: non-success tasks: {bad[:5]}")
    if node is not None:
        wrong_node = [row for row in selected if row[3] != node]
        if wrong_node:
            raise ValueError(f"{parent}: unexpected nodes: {wrong_node[:5]}")
    ids = {row[0] for row in selected}
    if len(ids) != expected:
        raise ValueError(f"{parent}: duplicate accounting IDs")
    return {
        "verified": True, "parent": parent, "expected": expected, "verified_rows": len(selected),
        "node": node, "state": "COMPLETED", "exit_code": "0:0",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parents", nargs="+", help="numeric whole array IDs")
    parser.add_argument("--expect", type=int, nargs="+", required=True)
    parser.add_argument("--node")
    args = parser.parse_args()
    if len(args.parents) != len(args.expect):
        parser.error("--expect must appear once per parent ID")
    results = [verify_array(parent, count, args.node) for parent, count in zip(args.parents, args.expect)]
    print(json.dumps(results[0] if len(results) == 1 else results, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"accounting verification failed: {exc}")
