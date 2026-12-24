<div align="center">

# Algorithm Research Lifecycle

从优化实验到可核验的本机结果表，再交给 Paper Alchemist 起草论文。

[![MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[English](README.md) · **简体中文** · [快速开始](#快速开始) · [Paper Alchemist](https://github.com/Wang-Ruibin/paper-alchemist/blob/main/README.zh-CN.md)

</div>

## 快速开始

使用能访问项目文件的 Agent，准备好项目计划、基线和已有结果。安装脚本和本机文件检查需要 Python 3.10 及以上版本。运行新的求解任务需要获授权的 Slurm 资源。

### Kimi Code · Antigravity · Codex

请 Agent 将此技能安装到你的项目，或在项目上一级目录运行以下命令。把 PROJECT 换成已有项目的路径。三个客户端共用一份项目级安装。

```sh
git clone https://github.com/Wang-Ruibin/algorithm-research-lifecycle.git
python algorithm-research-lifecycle/install.py PROJECT
```

重新打开项目，在以下客户端检查是否发现了 `.agents/skills` 中的技能。 [Kimi Code](https://moonshotai.github.io/kimi-code/en/customization/skills) · [Antigravity](https://antigravity.google/docs/skills/) · [Codex](https://developers.openai.com/codex/skills/)

Gemini CLI 或 OpenCode 用户可在安装命令末尾加上 `--host gemini` 或 `--host opencode`。要在 Kimi Code 或 Antigravity 中同时装入公开版写作插件，请使用 Python 3.11 或以上版本的虚拟环境，并沿用同一个 PROJECT 路径。写作插件的 codex 选项会选择共享的 `.agents/skills` 目录。后续写作沿用这个 Python 环境。

```sh
git clone https://github.com/Wang-Ruibin/paper-alchemist.git
python -m pip install -r paper-alchemist/runtime/requirements.txt
python paper-alchemist/skills/paper-alchemist/scripts/run.py install --agent codex --scope project --project-root PROJECT
```

### 原生插件

也可以在 Codex 中直接安装插件，免去项目级复制。

```sh
codex plugin marketplace add Wang-Ruibin/algorithm-research-lifecycle
codex plugin add algorithm-research-lifecycle@algorithm-research-tools
```

在 Claude Code 中执行以下命令。

```text
/plugin marketplace add Wang-Ruibin/algorithm-research-lifecycle
/plugin install algorithm-research-lifecycle@algorithm-research-tools
```

### 先试一次只读检查

> 用 algorithm-research-lifecycle 只读检查正式基线、缺失的对照和在途任务，不改文件、不提交作业。

你会看到证据来源、尚未确认的信息和已获授权的下一步。如果找不到技能，重启客户端并检查项目可信设置和安装路径。安装器会保留已有目录，避免覆盖本地改动。

## 探索不同方向与等待实验

有多个框架或组件值得尝试时，Agent 会先询问是否让子 Agent 分方向并行探索。默认由单个 Agent 完成。多 Agent 需要宿主支持，各方向共享已批准的计算预算。

实验运行期间，Agent 先完成其他独立工作。只剩等待时，在宿主支持的情况下按预计耗时安排原会话回查。暂停当前目标需要你明确提出并且回查任务已核验。恢复目标取决于宿主能力，Slurm 在前一批全部成功且通过审计后才启动下一批。依赖登记完成后可以断开连接，无需保持本机或登录节点后台进程运行。所有批次、审计和收尾作业登记并核验通过后才释放起点。排队名额不足时，Agent 会在启动前报告缺口，避免实验途中临时提交下一批。

使用 Kimi Code 时，请明确要求实验就绪后自动恢复当前目标，并保留原会话打开且空闲。Kimi Code 2.10.2 的主 Agent 可在单次回查后恢复已暂停的目标或已解除外部阻碍的目标。暂停活动目标使用 `/goal pause`。预算限制仍然有效。

## 从科研到论文

自动交接需要在同一会话中提供 Paper Alchemist 0.9.2 或以上版本及其运行环境。公开版需要你提供写作参考资料或已准备好的写作配置。宿主没有插件调用接口时，让 Agent 能读取两个可信的技能入口及完整写作插件和运行环境。

> 按授权完成研究，在本机汇总全部已审结果并起草全文。缺少对照时交回研究插件，补齐后接着写同一篇稿子。

| 负责方 | 交付内容 |
| --- | --- |
| Algorithm Research Lifecycle | 冻结对照，在 Slurm 执行实验与独立重放。在本机汇总所有统计量，交付逐例明细、图表数据、来源和复现命令。 |
| Paper Alchemist | 依据交付值撰写正文、核对引用、编排图表，在本机编译和渲染 PDF，逐页检查。 |

完整研究任务在所需证据全部到达本机并核验后，直接在当前会话启动写作。可以指定只做研究、单个阶段或某一章。缺合计交回本机汇总，缺实验则核对项目授权后补跑。等待期间仅暂停相关论断。

## 限制与贡献

工作流由当前会话中的 Agent 执行。写作插件不可用时保留已核验文件，安装后再继续。文件检查无法证明科学结论。辅助脚本不会提交作业、上传数据或投稿。请妥善保管项目结果和凭据。

欢迎用最小合成示例反馈问题，或附回归测试提交改进。 [Issues](https://github.com/Wang-Ruibin/algorithm-research-lifecycle/issues) · [MIT](LICENSE)

---

<div align="center">

如果 Algorithm Research Lifecycle 帮你核清了一组实验，点颗 ⭐ Star 给它一点鼓励吧。✨

[![Star 历史趋势图](https://api.star-history.com/svg?repos=Wang-Ruibin/algorithm-research-lifecycle&type=Date)](https://star-history.com/#Wang-Ruibin/algorithm-research-lifecycle&Date)

</div>
