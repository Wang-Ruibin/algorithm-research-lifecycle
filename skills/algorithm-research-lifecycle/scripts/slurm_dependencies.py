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
    """Use one-based arrays and reserve a verification job for each submitted batch."""
    if not isinstance(sizes, list) or not sizes or any(
            type(x) is not int or x < 1 for x in [*sizes, max_array_size, free_entries]):
        raise ValueError("Positive batch sizes and scheduler limits required")
    if max(sizes) >= max_array_size:
        raise ValueError("Split the batch so all 1-based task IDs are below MaxArraySize")
    strategy = "pre_submit" if sum(sizes) + len(sizes) <= free_entries else "rolling"
    if strategy == "rolling" and max(sizes)+2 > free_entries:
        raise ValueError("Insufficient room for an array, audit and dispatcher")
    edges = []
    previous = None
    for i, size in enumerate(sizes):
        array = f"array-{i}"
        audit = f"audit-{i}"
        edges.append(dict(name=array, elements=size, afterok=previous))
        edges.append(dict(name=audit, elements=1, afterok=array))
        previous = audit
        if strategy == "rolling" and i+1 < len(sizes):
            previous = f"dispatch-{i}"
            edges.append(dict(name=previous, elements=1, afterok=audit))
    return dict(strategy=strategy, nodes=edges)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-array-size", type=int, required=True)
    parser.add_argument("--free-entries", type=int, required=True)
    parser.add_argument("sizes", type=int, nargs="+")
    args = parser.parse_args()
    print(json.dumps(plan(args.sizes, args.max_array_size, args.free_entries), indent=2))
