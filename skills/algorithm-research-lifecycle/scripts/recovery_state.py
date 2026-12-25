"""Store recovery metadata inside an existing experiment record, never a sidecar folder."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import tempfile

REQUIRED = ("key", "plan_path", "reason", "goal_status", "next_check_due", "jobs", "updated_at")


def validate_state(state):
    if not isinstance(state, dict):
        raise ValueError("recovery state must be an object")
    missing = [name for name in REQUIRED if name not in state]
    if missing:
        raise ValueError(f"missing recovery fields: {missing}")
    for name in ("key", "plan_path", "reason", "goal_status"):
        if not isinstance(state[name], str) or not state[name].strip() or any(c in state[name] for c in "\r\n"):
            raise ValueError(f"{name} must be non-empty single-line text")
    if not isinstance(state["jobs"], dict) or not state["jobs"]:
        raise ValueError("jobs must be a non-empty mapping of job roles to IDs or metadata")
    for name in ("next_check_due", "updated_at"):
        try:
            value = datetime.fromisoformat(state[name])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be an ISO timestamp") from exc
        if value.tzinfo is None:
            raise ValueError(f"{name} needs a timezone offset")
    if state.get("fingerprint") is not None:
        fp = state["fingerprint"]
        if not isinstance(fp, str) or len(fp) != 64 or any(c not in "0123456789abcdef" for c in fp):
            raise ValueError("fingerprint must be 64 lowercase hex characters")
    json.dumps(state)
    return state


def put(record_path, state):
    record_path = Path(record_path).resolve(strict=True)
    if not record_path.is_file():
        raise ValueError("record_path must be an existing file")
    document = json.loads(record_path.read_text(encoding="utf-8-sig"))
    if not isinstance(document, dict):
        raise ValueError("experiment record must be a JSON object")
    document["recovery"] = validate_state(state)
    temporary_name = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=record_path.parent,
                                         prefix=record_path.name + ".", suffix=".tmp", delete=False) as stream:
            temporary_name = stream.name
            json.dump(document, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, record_path)
        temporary_name = None
    finally:
        if temporary_name and os.path.exists(temporary_name):
            os.unlink(temporary_name)
    return document["recovery"]


def prompt(record_path):
    path = Path(record_path).resolve(strict=True)
    if not path.is_file():
        raise ValueError("record_path must be an existing file")
    return (
        f"Read the existing experiment record at {path} (including its recovery section and submission receipts). "
        "Do not create recovery_point.json, a separate recovery sidecar, or a hidden state folder. "
        "Apply the current host-specific algorithm-research-lifecycle recovery procedure."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    write = sub.add_parser("put")
    write.add_argument("record", type=Path)
    show = sub.add_parser("prompt")
    show.add_argument("record", type=Path)
    args = parser.parse_args()
    if args.command == "put":
        result = put(args.record, json.loads(__import__("sys").stdin.read()))
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(prompt(args.record))


if __name__ == "__main__":
    main()
