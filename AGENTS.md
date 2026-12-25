# Repository instructions: algorithm-research-lifecycle

## Scope and layout

- Canonical portable skill: `skills/algorithm-research-lifecycle/` (`SKILL.md`, `references/`, `scripts/`, `templates/`, `examples/`). Root `SKILL.md` is only a pointer.
- Native distributions: `.codex-plugin/` and `.claude-plugin/` plus marketplaces in `.agents/plugins/marketplace.json` and `.claude-plugin/marketplace.json`.
- Project installer: `install.py`. Supported `--host` values: `kimi`, `antigravity`, `codex` (all use `.agents/skills`), `claude` (`.claude/skills`), `gemini` (`.gemini/skills`), `opencode` (`.opencode/skills`). It never overwrites an existing skill directory.
- Tests are tracked and public under `tests/` and use only Python's standard library (`unittest`). Supported Python baseline is 3.10+.
- `.local/` is an ignored local workspace (including a nested unrelated checkout). Never stage, commit, copy into packages, or delete it during normal maintenance. Never commit credentials, research outputs, or machine-specific state.

## Multi-agent contracts

- Write shared scripts in host-neutral Python. Pure scripts may validate data, compute decisions, or return structured tool requests, but must never call Kimi-, Codex-, or Claude-specific APIs themselves.
- Keep host-specific request helpers clearly named (for example `kimi_goal.py` is Kimi-only). Put shared host semantics in `scripts/host_policy.py` and `references/host-recovery.md`.
- Do not assume every agent has goals, pause, resume, or cron tools. Discover capabilities in the running host and pass only verified capabilities into `host_policy.py`.
- Verified distinctions that must remain covered by tests:
  - Kimi `UpdateGoal` supports `active`, `blocked`, `complete`, not `pause`; external-wait `block` and authorized `resume` follow `references/kimi-recovery.md`.
  - Codex `goals__update_goal` supports `complete`, `blocked`, `paused`, never `active`. `paused` requires an explicit user request; `blocked` requires Codex's repeated-impasse rule. A timer prompt is not a native goal-resume event.
  - Other hosts (`claude`, `gemini`, `opencode`, `antigravity`, generic) are installation-layout supported unless host-internal tests were actually run. Never report them as live-verified from file tests alone.
- Native Slurm `afterok` chains perform continuation. Local agents never run persistent sleep loops or login-node watchers to submit the next batch.

## Recovery state and failure triage

- Do not create `.allwork`, `recovery_point.json`, or hidden sidecar directories to hold recovery state. Store `recovery` inside an existing experiment record JSON via `scripts/recovery_state.py`. Submission receipts stay in their existing receipt record.
- Failure handling is fail-closed but not "report only" by default:
  - Use `scripts/failure_policy.py` to classify.
  - Clear non-algorithm implementation/orchestration/verifier causes or proven transient platform faults may be repaired and rerun only for failed/missing/unsubmitted keys after evidence, duplicate, invariant, scope, and authorization checks.
  - Never rerun verified valid results, never rerun merely to improve an objective value, never manually bypass failed `afterok` dependencies, and never switch model/budget/seed rules to make a failure pass.
  - Unknown causes, algorithm/constraint bugs, invalid solutions without a non-algorithm cause, and budget/permission blocks stop and report.
- For `sacct` compatibility prefer `scripts/slurm_accounting.py` (no `ArrayJobID` field assumption). Keep `slurm_dependencies.py` compatible with both aggregate array lines and per-task numeric lines from `scontrol`.

## Editing and release

1. Check `git status` and preserve unrelated work. Read current README and relevant tests before editing.
2. Keep public user-facing documentation synchronized: `README.md` and `README.zh-CN.md` must keep matching heading levels/order, fenced code blocks, and Star History links, and keep the Star History block at the end.
3. When releasing plugin behavior changes, bump `"version"` in both `.codex-plugin/plugin.json` and `.claude-plugin/plugin.json` to the same value. Do not put developer notes into user-facing prose.
4. Add or update `unittest` regression tests for every new helper, failure branch, and host-specific rule. Do not delete existing assertions to make changes pass.
5. Under the user's machine-wide compute rules, run tests, static checks, installer checks, and package checks on the authorized Slurm environment, never by falling back to local Windows or WSL test execution. Local Windows work is limited to editing, Git, transfer, read-only hashes, and knowledge-base updates.
6. After Slurm verification passes, sync the canonical skill into the verified local Kimi skill directory and update the local Codex plugin installation through supported Codex plugin mechanisms or verified cache/manifest paths. Do not touch unrelated agent installations or claim an uninstalled host was live-tested.
7. Commit and push only authorized files to `git@github.com:Wang-Ruibin/algorithm-research-lifecycle.git` on `main` (or the user's explicitly requested branch). Fetch first and preserve newer remote commits. Verify `origin/main` and the remote tree after push.
8. Update Obsidian project memory at `D:\obsidian\agent\20-项目\algorithm-research-lifecycle\` with the actual release commit, verified test count, local installation state, and honest live-host verification boundaries. Shared notes require the memory protocol's claim step. In the final user response include a visible knowledge-base writeback review listing every modified memory file and its facts.
