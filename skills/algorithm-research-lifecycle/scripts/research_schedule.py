"""Plan a host action using remaining work. Never submit, delegate, pause or set timers here."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path


def exploration(directions, consent=None, available=False, asked=False):
    if type(directions) is not int or directions < 1:
        raise ValueError("positive direction count required")
    if consent is not None and type(consent) is not bool:
        raise ValueError("consent must be true, false or null")
    if directions == 1 or available is not True or consent is False:
        return "single"
    if consent is True:
        return "delegate"
    return "single" if asked is True else "ask_once"


def seconds(value, name):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(name)
    return value


def next_step(data, now=None):
    if data.get("independent_work") is True:
        return {"action": "work"}
    if data.get("independent_work") is not False or data.get("state") not in ("running", "pending"):
        return {"action": "inspect"}
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("timezone required")
    key = data.get("key")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("need stable project, study and batch key")
    record_path = data.get("record_path")
    if record_path is not None and (not isinstance(record_path, str) or not record_path.strip()
                                    or any(c in record_path for c in "\r\n")):
        raise ValueError("record_path must be non-empty single-line text")
    extra = {"record_path": record_path} if record_path is not None else {}
    if data["state"] == "pending":
        delay = seconds(data["capacity_seconds"], "capacity_seconds")
    else:
        if "history_remaining_seconds" in data:
            delay = seconds(data["history_remaining_seconds"], "history_remaining_seconds")
        else:
            slots = data["effective_slots"]
            if type(slots) is not int or slots <= 0:
                raise ValueError("effective_slots")
            load = seconds(data["remaining_cpu_seconds"], "remaining_cpu_seconds")
            longest = seconds(data["longest_remaining_seconds"], "longest_remaining_seconds")
            delay = max(load / slots, longest)
        delay += seconds(data.get("overhead_seconds", 0), "overhead_seconds")
        if "project_check_seconds" in data:
            delay = seconds(data["project_check_seconds"], "project_check_seconds")
    due = now + timedelta(seconds=math.ceil(delay))
    if delay <= 0:
        return {"action": "inspect"}
    if data.get("scheduler_available") is not True:
        return {"action": "report_no_timer", "due": due.isoformat()}
    receipt = data.get("receipt")
    if isinstance(receipt, dict) and receipt.get("key") == key and receipt.get("verified") is True and receipt.get("id"):
        when = datetime.fromisoformat(receipt["due"])
        if when <= now:
            return {"action": "inspect"}
        if abs((when-due).total_seconds()) <= 60:
            if data.get("host") == "kimi":
                return {"action": "end_turn", "timer": receipt["id"], "due": when.isoformat(),
                        "pause_goal": False, "block_goal": data.get("goal_active") is True, **extra}
            return {"action": "end_turn", "timer": receipt["id"], "due": when.isoformat(),
                    "pause_goal": data.get("explicit_pause_for_current_goal") is True
                    and data.get("goal_active") is True and data.get("pause_supported") is True, **extra}
    return {"action": "upsert_one_check", "key": key, "due": due.isoformat(), **extra}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    data = json.loads(parser.parse_args().input.read_text(encoding="utf-8-sig"))
    result = {}
    if "exploration" in data:
        result["exploration"] = exploration(**data["exploration"])
    if "wait" in data:
        result["wait"] = next_step(data["wait"])
    if not result:
        parser.error("provide exploration or wait")
    print(json.dumps(result, ensure_ascii=False))
