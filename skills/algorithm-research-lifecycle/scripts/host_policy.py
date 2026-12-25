"""Host capability descriptions and pure goal-wait decisions; no host API calls."""
import argparse
import json
from pathlib import Path

ALL_CAPS = {
    "goal_read", "goal_pause", "goal_block", "goal_resume",
    "schedule_once", "schedule_list", "schedule_delete",
}

ALIASES = {
    "kimi-code": "kimi", "claude-code": "claude", "gemini-cli": "gemini",
}
DEFAULT_CAPS = {
    "kimi": set(ALL_CAPS) - {"goal_pause"},
    "codex": {"goal_read", "goal_pause", "goal_block", "schedule_once", "schedule_list", "schedule_delete"},
}


def profile(host, capabilities=None):
    if not isinstance(host, str) or not host.strip():
        raise ValueError("host must be a non-empty name")
    key = ALIASES.get(host.lower().strip(), host.lower().strip())
    if key not in {"kimi", "codex", "claude", "antigravity", "gemini", "opencode", "generic"}:
        key = "generic"
    caps = (DEFAULT_CAPS[key] if key in DEFAULT_CAPS else set()) if capabilities is None else set(capabilities)
    unknown = caps - ALL_CAPS
    if unknown:
        raise ValueError(f"unknown capability names: {sorted(unknown)}")
    if key == "kimi":
        goal_rule = {
            "tools": {"get": "GetGoal", "update": "UpdateGoal"},
            "settable_statuses": ["active", "blocked", "complete"],
            "pause_supported": False,
            "block_for_external_wait": True,
            "resume_via_update_active": True,
        }
    elif key == "codex":
        goal_rule = {
            "tools": {"get": "goals__get_goal", "update": "goals__update_goal"},
            "settable_statuses": ["complete", "blocked", "paused"],
            "pause_requires_explicit_user": True,
            "block_requires_repeated_impasse": True,
            "resume_via_update_active": False,
            "resume_note": "Resume is a user/client goal event. Never call goals__update_goal with status active.",
        }
    else:
        goal_rule = {
            "settable_statuses": None,
            "resume_via_update_active": False,
            "note": "Discover tools in the running host. Do not infer goal or cron tool names from another agent.",
        }
    schedule_rule = {
        "kimi": {"kind": "one_shot_cron", "tool": "CronCreate", "list_tool": "CronList"},
        "codex": {"kind": "thread_heartbeat", "tool": "mcp__codex_app__automation_update",
                  "delete_mode": "delete", "note": "Prefer an existing automation by id, include stopping conditions, and delete it when work ends."},
    }.get(key, {"kind": "capability_dependent", "fallback": "Native Slurm afterok plus host/user session resume; never a local daemon or sleep loop."})
    return {
        "host": key,
        "verified_goal_and_schedule_rules": key in {"kimi", "codex"},
        "capabilities": {name: name in caps for name in sorted(ALL_CAPS)},
        "goal": goal_rule,
        "schedule": schedule_rule,
    }


def goal_wait_action(*, host, goal_status, only_external_wait=False, timer_verified=False,
                     user_explicit_pause=False, user_explicit_resume=False,
                     cause_cleared=False, repeated_impasse=False, capabilities=None):
    p = profile(host, capabilities)
    caps = p["capabilities"]
    keep = {"action": "keep_status", "goal_status": goal_status}
    if p["host"] == "kimi":
        if goal_status == "active" and only_external_wait and timer_verified:
            if caps["goal_block"]:
                return {"action": "update_goal", "tool": "UpdateGoal", "status": "blocked", "reason": "only_external_wait"}
            return {**keep, "reason": "UpdateGoal unavailable"}
        if goal_status in ("blocked", "paused") and cause_cleared and user_explicit_resume:
            if caps["goal_resume"]:
                return {"action": "update_goal", "tool": "UpdateGoal", "status": "active"}
            return {**keep, "reason": "UpdateGoal unavailable; perform authorized current-turn work without claiming goal is active"}
        return keep
    if p["host"] == "codex":
        if goal_status == "active" and user_explicit_pause:
            if caps["goal_pause"]:
                return {"action": "update_goal", "tool": "goals__update_goal", "status": "paused"}
            return {**keep, "reason": "goals__update_goal unavailable"}
        if goal_status == "active" and repeated_impasse:
            if caps["goal_block"]:
                return {"action": "update_goal", "tool": "goals__update_goal", "status": "blocked"}
            return {**keep, "reason": "goals__update_goal unavailable"}
        if goal_status in ("paused", "blocked") and cause_cleared and user_explicit_resume:
            return {
                "action": "continue_authorized_work_or_native_resume",
                "resume_via_tool": False,
                "instruction": "Perform authorized current-turn work. Only if active goal mode itself is required, ask the user to resume through the native client (for example /goal resume); never call goals__update_goal with active.",
            }
        return {**keep, "schedule_note": "Use native automation only as a check-in; a timer prompt does not itself resume a Codex goal."}
    return {**keep, "host_capability_dependent": True, "can_schedule_once": caps["schedule_once"],
            "note": "No goal status change without verified host-specific support and user authorization."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("op", choices=["profile", "goal"])
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    result = profile(**data) if args.op == "profile" else goal_wait_action(**data)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
