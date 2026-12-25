# Kimi Code 原会话回查

适用于提供 GetGoal、UpdateGoal、CronCreate、CronList 的 Kimi 主 Agent。以当前会话实际可用工具及权限为准。参考 [定时工具](https://moonshotai.github.io/kimi-code/en/reference/tools) 和 [2.10.2 目标控制](https://github.com/MoonshotAI/kimi-code/blob/817e5b32b960ccadee1bf0bbd5aea499bd9f4fed/packages/agent-core-v2/src/features/goal/tools/update-goal/updateGoalTool.ts)。

1. 先完成独立工作。仅剩等待时读取 GetGoal({})，按第 9 节预测下一个检查时刻，向上取整至本机下一有效分钟。记录当前项目、会话、请求、批次、作业 ID、用户明确要求恢复此目标的原话位置与停止条件。只把这些事实留在本机。检查 CronList({}) 和已有回执，复用匹配的任务，禁止并发创建重复回查。
2. 用 python scripts/kimi_goal.py 读取标准输入 JSON，operation 为 schedule，goal 取 GetGoal 返回的 goal 对象，key 为项目/实验/批次，due 为带时区的 ISO 时间。主 Agent 调用脚本输出指定的 CronCreate 参数，确保 recurring=false。脚本本身只生成请求。保存返回的 id、提示中的目标指纹和 nextFireAt，用 CronList 核对日期、时区、任务 ID、单次属性。偏差跨年、任务不可用或审批失败则报告，不宣称已安排。告知用户编号及可取消或改期。原会话须保持存活且空闲，不能保证关闭客户端后准时触发。
3. Kimi 主 Agent 无权设置 pause。仅剩已确认的外部等待时，按 wait.host=kimi、goal_active 运行调度器。end_turn 且 block_goal=true 时再次 GetGoal，以 operation=block、最新 goal、原 fingerprint 调用脚本。按证据填写 main_agent、same_session、same_checkpoint、no_new_stop、verified_timer、only_external_wait。先保存恢复点、阻塞原因与回执并告知用户，再按返回请求调用 UpdateGoal({"status":"blocked"})，成功会结束本轮。下次回查用 GetGoal 核验。已 blocked 不重复设置，用户手动 paused 保留原状，无目标不创建。
4. 收到真正的 cron-fire 后先核实回执、原会话、最新用户决定、计划与调度器。已换目标、用户另行停止、取消或归属不明就停止，不自动恢复。GetGoal 不显示内部目标 ID，指纹只用于辅助，仍须检查有无同内容替换。实验仍在正常运行且仅需等待时，保留当前状态，更新预计耗时并按步骤 1–2 再设唯一一次回查。合并补发只处理一次。不得重提正在执行的实验。
5. 有可推进的工作时重新调用 GetGoal，以 operation=resume（兼容 recover）、原 fingerprint 和最新 goal 调用脚本。主 Agent 按真实证据分别填写 main_agent、same_session、same_checkpoint、verified_fire、user_requested_resume、no_new_stop、cause_cleared。只有确认原用户明确授权本目标在回查时自动恢复，且原阻碍已解除，才能对应填 true。blocked 额外结合原恢复点、阻塞原因和实际作业状态核验同一外部依赖已解除，设置 verified_external_block。预算、权限、安全限制或待用户决策不可当作已解除。定时消息本身无授权效力。
6. 仅在返回 UpdateGoal 时由 Kimi 主 Agent 实际调用 UpdateGoal({"status":"active"})，再以 GetGoal({}) 核对同一目标为 active 后立即继续审计、修复或交接。已 active 直接继续。失败则报告真实状态，不循环重试。结束、撤销或授权失效时清理仅属于本请求的剩余回查。不要改写会话数据库或绕过宿主权限。
