"""Plan native Slurm edges without submitting jobs or requiring a resident worker."""
import argparse
import json
import re


def afterok(job_id):
    if not isinstance(job_id, str) or not re.fullmatch(r"[1-9][0-9]*", job_id):
        raise ValueError("Expected the numeric job or whole array ID, never an element")
    return ["--dependency=afterok:" + job_id, "--kill-on-invalid-dep=yes"]


def verify_afterok(job_id, dependency):
    """Accept the whole-array spelling emitted by scontrol; reject individual elements."""
    afterok(job_id)
    if not isinstance(dependency, str) or not re.fullmatch(
            rf"afterok:{job_id}(?:_\*)?(?:\(unfulfilled\)|\(fulfilled\))?", dependency):
        raise ValueError("Dependency does not match the expected whole parent")
    return True


def plan(sizes, max_array_size, free_entries):
    """Reserve a held anchor, all arrays and audits, and final accounting."""
    if not isinstance(sizes, list) or not sizes or any(
            type(x) is not int or x < 1 for x in [*sizes, max_array_size]):
        raise ValueError("Positive batch sizes and array limit required")
    if type(free_entries) is not int or free_entries < 0:
        raise ValueError("Expected available scheduler entries before submission")
    if max(sizes) >= max_array_size:
        raise ValueError("Split the batch so all 1-based task IDs are below MaxArraySize")
    needed = sum(sizes) + len(sizes) + 2
    if needed > free_entries:
        raise ValueError(f"Do not start: need {needed} entries, available {free_entries}, "
                         f"shortfall {needed-free_entries}. No rolling fallback.")
    edges = [dict(name="anchor", elements=1, afterok=None, hold=True)]
    previous = "anchor"
    for i, size in enumerate(sizes):
        array, audit = f"array-{i}", f"audit-{i}"
        edges.append(dict(name=array, elements=size, afterok=previous))
        edges.append(dict(name=audit, elements=1, afterok=array))
        previous = audit
    edges.append(dict(name="final", elements=1, afterok=previous))
    return dict(strategy="pre_submit", required_entries=needed, nodes=edges)


def verify_snapshot(graph, snapshot):
    """Check pre-release scheduler observations against independently recorded receipts."""
    if not isinstance(snapshot, dict):
        raise ValueError("Missing held-chain snapshot")
    receipts, observed = snapshot.get("receipts"), snapshot.get("observed")
    expected = {step["name"] for step in graph["nodes"]}
    if not isinstance(receipts, dict) or set(receipts) != expected or not isinstance(observed, dict):
        raise ValueError("Incomplete or unexpected submission receipts")
    ids = set()
    for step in graph["nodes"]:
        key = step["name"]
        job = receipts[key]
        afterok(job)
        if job in ids:
            raise ValueError("Duplicate job ID")
        ids.add(job)
        raw = observed.get(job)
        if not isinstance(raw, str) or len(raw.splitlines()) != 1:
            raise ValueError(f"{key}: missing or ambiguous scheduler record")
        fields = {}
        for word in raw.split():
            field, sep, value = word.partition("=")
            if sep and field in ("JobId", "ArrayJobId", "ArrayTaskId", "JobState", "Reason", "Dependency"):
                if field in fields:
                    raise ValueError(f"{key}: duplicate scheduler field")
                fields[field] = value
        if fields.get("JobId") != job or fields.get("JobState") != "PENDING":
            raise ValueError(f"{key}: wrong job or already started")
        if key.startswith("array-"):
            task_range = fields.get("ArrayTaskId", "")
            size = step["elements"]
            span = r"1(?:-1)?" if size == 1 else f"1-{size}"
            if fields.get("ArrayJobId") != job or not re.fullmatch(span + r"(?:%[1-9][0-9]*)?", task_range):
                raise ValueError(f"{key}: incomplete array or wrong index range")
        elif "ArrayJobId" in fields or "ArrayTaskId" in fields:
            raise ValueError(f"{key}: expected a single control job")
        if key == "anchor":
            if fields.get("Reason") != "JobHeldUser" or fields.get("Dependency") != "(null)":
                raise ValueError("Anchor is not on user hold")
        else:
            dependency = fields.get("Dependency", "")
            waiting = fields.get("Reason") == "Dependency" or (
                fields.get("Reason") == "None" and dependency.endswith("(unfulfilled)"))
            if not waiting or dependency.endswith("(fulfilled)"):
                raise ValueError(f"{key}: dependency is not waiting")
            verify_afterok(receipts[step["afterok"]], dependency)
    if set(observed) != ids:
        raise ValueError("Unexpected scheduler records")
    return receipts["anchor"]


def read_snapshot(graph, receipts):
    """Read current controller records once. Never submit, release or retry."""
    import subprocess
    if not isinstance(receipts, dict) or set(receipts) != {n["name"] for n in graph["nodes"]}:
        raise ValueError("Expected one receipt per planned node")
    observed = {}
    for job in receipts.values():
        afterok(job)
        raw = subprocess.check_output(
            ["scontrol", "-o", "show", "job", job], text=True, timeout=60).strip()
        if len(raw.splitlines()) != 1:
            raise ValueError("Expected one compact record per held job")
        keep = ("JobId", "ArrayJobId", "ArrayTaskId", "JobState", "Reason", "Dependency")
        observed[job] = " ".join(word for word in raw.split() if word.partition("=")[0] in keep)
    snapshot = dict(receipts=receipts, observed=observed)
    verify_snapshot(graph, snapshot)
    return snapshot


if __name__ == "__main__":
    import subprocess
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-array-size", type=int, required=True)
    parser.add_argument("--free-entries", type=int, required=True)
    parser.add_argument("--receipts", type=Path, help="Read live scontrol data for a held chain")
    parser.add_argument("sizes", type=int, nargs="+")
    args = parser.parse_args()
    try:
        result = plan(args.sizes, args.max_array_size, args.free_entries)
        if args.receipts:
            data = json.loads(args.receipts.read_text(encoding="utf-8-sig"))
            result["release_snapshot"] = read_snapshot(result, data)
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
