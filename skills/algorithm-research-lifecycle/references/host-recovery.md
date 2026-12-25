# 跨宿主等待、恢复与失败处置

本文件适用于 Codex、Kimi Code 及其他主流 Agent。核心原则是：**Slurm 原生依赖负责续批，Agent 只负责有边界的观察和授权范围内的异常处置**。任何脚本只生成结构化请求或做只读核验，不伪造宿主 API。

## 1. 先发现能力，不按宿主名称猜工具

- 只调用当前会话工具列表中真实存在的工具。工具名称、参数枚举和权限以当前会话 schema 为准；下表中的已验证接口也需先核对。
- `scripts/host_policy.py` 只做纯函数判断。传入 `capabilities` 后只根据已确认存在的能力返回决策；未确认的能力返回 `keep_status`。
- 区分三种支持程度：规则已实测、安装结构已测、完全未验证。未在本机安装的宿主只能写“安装布局已测，宿主内 goal/定时能力未实测”。

| 宿主 | 已核实的 goal 接口 | 已核实的定时/自动化接口 | 关键限制 |
| --- | --- | --- | --- |
| Kimi Code | `GetGoal`、`UpdateGoal`；`UpdateGoal` 状态为 `active`、`blocked`、`complete` | `CronCreate`、`CronList` | 模型不能设置 `pause`；只剩外部等待且单次回查已核验时 `block`，条件解除且有用户授权后 `resume` |
| Codex（0.179 会话 schema） | `goals__get_goal`、`goals__update_goal`；状态为 `complete`、`blocked`、`paused` | `mcp__codex_app__automation_update`（`mode: create/update/view/delete`），当前会话跟进默认用 `heartbeat` | `goals__update_goal` **不能设置 `active`**；`paused` 只能在用户明确要求时设置；`blocked` 必须满足同一阻断连续出现和真实无解的门槛；恢复是用户/客户端事件 |
| Claude Code、Gemini CLI、OpenCode、Antigravity 等 | 当前会话 schema 决定，不猜工具名 | 当前会话 schema 决定，不猜工具名 | `install.py` 已覆盖目录安装；安装路径正确不等于宿主的 goal/定时能力已实测。无定时能力时依赖 Slurm 原生链和宿主/用户正常恢复 |

## 2. 外部等待怎么做

1. 先做完不依赖结果的授权内工作，并用 `scripts/research_schedule.py` 估算下一次有效检查。长任务不把客户端轮询当续批器。
2. 优先预登记完整 Slurm `afterok` 链。依赖已生效后，会话退出或 Agent 结束等待不影响远端作业。
3. 需要回查时只用宿主原生的一次性/可停止定时机制：
   - **Kimi**：用 `kimi_goal.py` 的 `schedule` 生成一次性 `CronCreate` 参数，核验 `CronList`。只剩外部等待时按 `block` 流程设为 `blocked`；到点仍只有外部等待则保持 `blocked` 并更新下一次回查。
   - **Codex**：优先用当前线程的 `heartbeat`，或复用已有 automation 的 ID 更新时间和提示词，不按名称重复新建。提示词写清检查对象、停止条件和授权来源。到点用 `mode: "view"` 核实，实验结束后用 `mode: "delete"` 删除。
   - **其他宿主**：有明确的一次性定时工具才使用；没有定时工具就不伪造工具、不启动后台 sleep 或常驻 watcher。保留原生 Slurm 依赖，告知用户下一次正常会话/用户消息如何继续检查。
4. Codex 的 goal 状态处理必须单独遵守：
   - 模型永不调用 `goals__update_goal({status: "active"})`（该枚举不存在）。
   - 模型不主动设置 `paused`；只有用户明确要求暂停时才调用 `paused`。
   - 不为单纯等待直接把 goal 设为 `blocked`；`blocked` 必须满足 Codex 自身的重复阻断和无进展门槛。
   - 若 goal 已为 `paused`/`blocked`，定时消息本身不等于用户恢复事件。Agent 可以做当前回合获准的实质工作；如果任务必须处于 active goal 模式，提示用户执行原生恢复（如 `/goal resume`），不得改写数据库或调用不存在的 active 状态。

## 3. 恢复状态放在已有实验记录，不建临时状态目录

- 不把恢复状态写进 `recovery_point.json`、`.allwork` 或额外隐藏目录。正式实验已有记录文件（如 `experiment_record.json`、`PLAN.md` 关联的审计记录或 receipts JSON）时，在其中一个已有 JSON 记录内维护 `"recovery"` 字段。
- 使用 `scripts/recovery_state.py put EXISTING_RECORD.json`（状态 JSON 从 stdin 读入）原子写入；脚本拒绝直接修改不存在的记录，并在失败时保留原内容。
- 用 `scripts/recovery_state.py prompt EXISTING_RECORD.json` 生成定时提示，或向 `research_schedule.py`、`kimi_goal.py` 传入可选 `record_path`。定时提示只引用该已有记录，记录中包含回执索引、当前协议/计划路径、goal 状态、阻塞原因、下次检查时间和作业 ID 映射。
- 用户明确要求删除临时文件时，交付完成后的正式清理规则优先；长期证据与纯运行临时状态必须区分。

## 4. 失败分级与受限自动纠错

插件本身不后台执行纠错；执行者是当前会话的 Agent。先运行 `scripts/failure_policy.py CASE.json` 得到纯函数建议，再由 Agent 核实证据并执行允许的动作。原生 `afterok` 和 `--kill-on-invalid-dep=yes` 失败关闭链不得绕过。

- **先留证**：`sacct` 终态、退出码、完整数组 ID、失败日志、输入/ELF/脚本哈希必须存在。SSH 超时、查询非零退出或 `squeue` 为空都不是求解失败的充分证据。
- **可主动纠错补跑**：明确属于脚本、路径、CRLF、参数传递、验证器解析、工具兼容性等非算法问题，或已证实的平台瞬时错误；且模型、预算、种子和比较规则不变。必须同时满足：根因已知、无活动重复任务、目标影响范围精确、当前授权覆盖补跑。只处理失败、缺失或从未提交的配置；已通过独立验证的结果绝不重跑。脚本或验证器修改写入日期化修订链并记录哈希，旧失败日志保留到新作业验证完成。
- **平台瞬时错误**：还必须确认失败任务已达到终态。若失败依赖已取消下游，按剩余未完成任务重新预登记完整剩余链；不要简单释放失败依赖或重复提交整批。
- **不自动重跑**：模型/约束实现错误、非法解且原因未排除、根因不清、需修改预算/种子/协议才能通过、权限或预算硬限制。此时保留证据、停止扩链并报告，需要用户决策的明确提出。
- **性能下降不是失败**：合法结果低于旧基线必须如实入账，禁止为追求更好数值复跑挑优。

## 5. 跨 Slurm 版本的查询兼容

- 用 `scripts/slurm_accounting.py PARENT --expect N --node NODE` 核对数组终态。它只请求通用的 `JobID,State,ExitCode,NodeList`，不依赖部分站点不支持的 `sacct` `ArrayJobID` 字段，并过滤 `.batch` 等步骤行。
- `slurm_dependencies.py` 的 `read_snapshot` 同时支持两类 `scontrol` 返回：
  1. 聚合数组记录，如 `ArrayTaskId=1-1240%64`；
  2. 逐任务数字索引记录（按 `ArrayJobId` 分组并核对任务号恰好为 `1..size`、全部 `PENDING`、Reason 与 Dependency 一致）。
- 非数组控制作业只输出非数组字段，避免 `ArrayJobId=0` 干扰判断。放行前仍须通过 `workflow_gate.py --gate release`。
