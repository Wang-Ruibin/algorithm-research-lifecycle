"""Local evidence verification and single-writer dispatch tickets. No job submission."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROLES = {"tables", "instances", "rules", "provenance", "audit", "reproduce"}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(path, baseline):
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(doc, dict) or doc.get("version") != 1:
        raise ValueError("expected handoff version 1")
    if not baseline.strip() or doc.get("baseline") != baseline:
        raise ValueError("baseline mismatch")
    if doc.get("audited") is not True or doc.get("missing") != []:
        raise ValueError("unverified or missing results")
    files = doc.get("files")
    if not isinstance(files, dict) or not ROLES <= files.keys():
        raise ValueError("missing evidence roles")
    root = path.resolve().parent
    for role, entry in files.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise ValueError(role)
        rel = Path(entry["path"])
        target = (root / rel).resolve()
        if rel.anchor or root not in target.parents or not target.is_file():
            raise ValueError("invalid local file: " + role)
        if not target.stat().st_size or digest(target) != entry.get("sha256"):
            raise ValueError("empty or changed file: " + role)
    return doc


def route(path, baseline, action, request=None):
    doc = verify(path, baseline)
    if action == "check":
        return {"verified_files": sorted(doc["files"])}
    if action == "resume":
        if not request or not request.strip() or doc.get("request") != request:
            raise ValueError("wrong supplement request")
    elif action != "start" or request is not None or "request" in doc:
        raise ValueError("supplements can only resume their original request")
    ticket = {"skill": "paper-alchemist", "action": action, "request": request,
              "baseline": baseline, "manifest": str(path.resolve())}
    with path.resolve().with_name(".dispatch.json").open("x", encoding="utf-8") as stream:
        json.dump(ticket, stream, indent=2)
    return ticket


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "start", "resume"])
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--request")
    args = parser.parse_args()
    try:
        print(json.dumps(route(args.manifest, args.baseline, args.action, args.request)))
    except FileExistsError:
        sys.exit("Existing dispatch: inspect the original conversation before resuming.")
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
