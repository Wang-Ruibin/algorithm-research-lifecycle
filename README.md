<div align="center">

# Algorithm Research Lifecycle

Turn optimization experiments into audited local tables and a draft with Paper Alchemist.

[![MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

**English** · [简体中文](README.zh-CN.md) · [Quick start](#quick-start) · [Paper Alchemist](https://github.com/Wang-Ruibin/paper-alchemist)

</div>

## Quick start

Use an agent with local file access. Bring your project plan, baseline and available results. Python 3.10+ runs the installer and local file checks. New solver work needs authorized Slurm resources.

### Kimi Code · Antigravity · Codex

Ask your agent to install this skill in your project, or run the following from its parent directory. Replace PROJECT with the existing project path. The three clients share one workspace installation.

```sh
git clone https://github.com/Wang-Ruibin/algorithm-research-lifecycle.git
python algorithm-research-lifecycle/install.py PROJECT
```

Reopen the project. Check discovery under `.agents/skills` in [Kimi Code](https://moonshotai.github.io/kimi-code/en/customization/skills) · [Antigravity](https://antigravity.google/docs/skills/) · [Codex](https://developers.openai.com/codex/skills/)

For Gemini CLI or OpenCode, append `--host gemini` or `--host opencode`. To add the public writer alongside the research skill in Kimi Code or Antigravity, use a Python 3.11+ virtual environment and the same PROJECT path. The writer’s codex option selects the shared `.agents/skills` folder. Use this interpreter for subsequent writing commands.

```sh
git clone https://github.com/Wang-Ruibin/paper-alchemist.git
python -m pip install -r paper-alchemist/runtime/requirements.txt
python paper-alchemist/skills/paper-alchemist/scripts/run.py install --agent codex --scope project --project-root PROJECT
```

### Native plugins

Alternatively install once with Codex, without a second workspace copy.

```sh
codex plugin marketplace add Wang-Ruibin/algorithm-research-lifecycle
codex plugin add algorithm-research-lifecycle@algorithm-research-tools
```

In Claude Code use

```text
/plugin marketplace add Wang-Ruibin/algorithm-research-lifecycle
/plugin install algorithm-research-lifecycle@algorithm-research-tools
```

### Try a read-only check

> Use algorithm-research-lifecycle to identify the adopted baseline, missing comparisons and running jobs. Do not edit or submit anything.

Expect a summary of evidence, unknowns and permitted next steps. If the skill is missing, restart the client and check workspace trust and the installation path. The installer refuses to overwrite an existing directory.

## Exploring alternatives and waiting for runs

When several frameworks or components are worth exploring, the agent asks whether to split the directions across subagents. It works alone unless you opt in. Parallel exploration needs host support and shares the approved compute budget.

While experiments run, the agent handles independent work first. If only waiting remains, it estimates the next useful check and schedules it in the same conversation where supported. A goal pause requires your explicit request and a verified check. Resuming a goal depends on the host. Slurm starts each new batch only after the previous batch and its audit succeed. Once the dependencies are registered, you can disconnect without leaving a computer or a login-node process running. The first job stays on hold until every batch, audit and final check is registered and verified. If the queue cannot accommodate the entire study, the agent reports the shortfall before starting. It never relies on a running job to submit the next batch.

In Kimi Code, the main agent blocks the goal when only an external dependency remains and a one-time check is verified. It cannot pause the goal. Ask explicitly for automatic resumption once the dependency clears. Keep the session open and idle. Budget limits and later stop requests take precedence.

## Failure recovery and host capabilities

- Failure handling is fail-closed, not blindly automatic and not report-only. For a verified non-algorithm cause (scripts, paths, CRLF, verifier parsing, tool interfaces) or a proven transient platform fault, the agent can fix and rerun only failed or missing items after checking that model, budget, seeds and comparison rules are unchanged and that no active duplicates exist. Completed verified runs are never repeated.
- Performance regressions on valid solutions are recorded as results, never rerun to cherry-pick better values. Unknown causes, model or constraint errors, invalid solutions without a non-algorithm explanation, and budget or protocol changes stop and report. Failed `afterok` dependencies are never bypassed manually.
- Recovery metadata belongs in the `recovery` field of an existing experiment record JSON through `scripts/recovery_state.py`. The skill does not create `recovery_point.json`, `.allwork` recovery folders, or separate hidden state directories.
- Host tools are capability-checked by `scripts/host_policy.py`. Kimi and Codex goal/timer rules are live-verified: Kimi `UpdateGoal` has `active`, `blocked` and `complete` (no `pause`); Codex `goals__update_goal` has `complete`, `blocked` and `paused` (never `active`) and a Codex timer does not itself resume a goal. Codex check-ins use thread heartbeat automations and delete them when done.
- Project installation is available for Kimi, Codex, Antigravity, Claude Code, Gemini CLI and OpenCode, and native plugin manifests are provided for Codex and Claude Code. Installation tests cover all six project layouts. Host-internal goal/timer behavior for agents other than Kimi and Codex is used only when the tools and parameters exist in that host.

## From research to a manuscript

For automatic handoff, make Paper Alchemist 0.9.2 or later and its runtime available in the same session. The public edition needs your writing sources or a prepared profile. On a host without plugin invocation, give the agent access to both trusted skill files and the full writing plugin, including its runtime.

> Complete the authorized study, aggregate all audited results locally and draft the full paper. If a control is missing, return to research and resume this draft.

| Owner | What you receive |
| --- | --- |
| Algorithm Research Lifecycle | Frozen comparisons, experiments and independent replay on Slurm. Local aggregation of all statistics, per-instance rows, figure data, source links and reproduction commands. |
| Paper Alchemist | Prose, citations, tables and figures from supplied values, local PDF compilation, rendering and page review. |

A full study starts writing in the active session once all required evidence is local and verified. Ask for research only, one stage or one section to limit scope. Missing totals go back for local aggregation. Missing runs require separate coverage under the project authorization. Only the affected claims wait.

## Limits and contributions

The agent follows the workflow while the session is active. If the writer is unavailable, keep the verified files and resume after installation. File checks cannot prove scientific correctness. The helpers never submit jobs, upload data or submit manuscripts. Keep project results and credentials private.

Report an issue with a minimal synthetic example or propose a change with a regression test. [Issues](https://github.com/Wang-Ruibin/algorithm-research-lifecycle/issues) · [MIT](LICENSE)

---

<div align="center">

If Algorithm Research Lifecycle helped you check an experiment, a ⭐ Star would make our day. ✨

[![Star History Chart](https://api.star-history.com/svg?repos=Wang-Ruibin/algorithm-research-lifecycle&type=Date)](https://star-history.com/#Wang-Ruibin/algorithm-research-lifecycle&Date)

</div>
