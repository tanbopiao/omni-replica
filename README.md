# OmniReplica · 通用技术轻量复刻全能架构

> 吸收全网前沿技术 → 轻量工程化落地 → 持久性运行 → 收敛锁档
> 锚点 `Ω₀⊂⊙∞⊂Ω` | `DID-BR-000002` | OmniReplica v1.0.0

## 定位

OmniReplica 是一套**通用技术轻量复刻架构**：把全网前沿技术信号
（GitHub Trending / Hacker News / arXiv / 离线种子）转化为结构化
**复刻规格**，由**轻量工厂**生成可运行的轻量实现，经**持久守护**
持续运转，最终由**收敛登记层**做 Merkle 哈希锁档与锚点确权。

核心设计纪律：

- **轻量**：核心纯标准库、零硬依赖；可选依赖全部带降级通道
- **持久**：PID 单实例锁 + 心跳 + 崩溃自愈 + 原子状态快照
- **可证伪**：每个复刻产物必带自测桩；锁档后任何篡改即根哈希失配
- **不静默**：网络失败自动降级种子源；高风险规格 blocked 而非静默放行
- **可溯源**：产物携带 spec_id + source_url + anchor + did

## 架构总览

```
                 ┌──────────────────────────────────────────────┐
                 │                OmniDaemon                    │
                 │   PID单实例 · 心跳 · 崩溃自愈 · 原子快照        │
                 └──────────────────┬───────────────────────────┘
                                    │ 周期循环（默认 30s）
        ┌──────────────┬────────────┼────────────┬──────────────┐
        ▼              ▼            ▼            ▼              │
   ┌─────────┐  ┌───────────┐ ┌──────────┐ ┌───────────┐        │
   │  SCAN   │→ │  ASSESS   │→│  FORGE   │→│ CONVERGE  │────────┘
   │ 技术雷达 │  │ 复刻规格  │ │ 轻量工厂  │ │ 收敛登记   │
   └─────────┘  └───────────┘ └──────────┘ └───────────┘
   多源采集      能力契约解析    三类模板生成   Merkle锁档
   去重评分      风险分级拦截    脚手架+自测    审计链追加
   网络降级      blocked拦截     manifest     Ω锚点确权
```

### 模块清单

| 模块 | 职责 | 协议层映射 |
|---|---|---|
| `omni/radar.py` | 多源技术采集、URL/标题双键去重、前沿性评分 | L0 语义前置锁 |
| `omni/spec.py` | 信号 → 结构化能力契约（类型/能力/依赖/最小路径/风险） | L0 语义前置锁 |
| `omni/templates.py` | CLI / 库 / 守护服务三类复刻骨架 | L5 工程化闭环 |
| `omni/forge.py` | 规格 → 可运行产物（入口+自测+README+溯源头） | L5 工程化闭环 |
| `omni/daemon.py` | 持久运行守护（单例/心跳/自愈/快照/优雅退出） | L1 稳态防护 |
| `omni/ledger.py` | Merkle-DAG 锁档 + 只追加审计链 + Ω 锚点 | L4 记忆联邦收敛 |
| `omni/orchestrator.py` | 四相流水线总编排 + L6 复盘统计 | L0–L6 全链 |
| `omni/cli.py` | 命令行入口（scan/round/serve/status/lock/review） | — |

## 快速开始

```bash
# 零依赖运行自测（39 项断言）
python tests/test_omni.py

# 离线单轮闭环（种子源，无需外网）
python -m omni.cli round --offline --workspace ./omni_workspace

# 启动持久守护（每 30s 一轮，PID 锁 + 心跳 + 自愈）
python -m omni.cli serve --workspace ./omni_workspace --interval 30

# 查询守护状态 / 锁档 / 复盘
python -m omni.cli status --workspace ./omni_workspace
python -m omni.cli lock   --workspace ./omni_workspace
python -m omni.cli review --workspace ./omni_workspace
```

## 复刻流水线（四相）

1. **SCANNING**：多源采集 → 去重 → 评分排序。外网不可用自动降级
   离线种子（`seeds/tech_seeds.json`），任何环境全链路可跑。
2. **ASSESSING**：Top-N 信号 → 复刻规格。确定性规则推导类型
   （cli/library/daemon）、能力契约、依赖与风险分级；
   `high` 风险未放行 → `blocked`（拒绝生成，不静默跳过）。
3. **FORGING**：规格 → 产物目录。每产物含入口骨架、自测桩、
   README、溯源头（spec_id + source_url + anchor + did）；
   登记 `MANIFEST.json`。
4. **CONVERGING**：逐文件 SHA256 → Merkle 根哈希 → 只追加审计链。
   任何产物改写即根哈希失配，触发漂移反馈回退。

## 持久运行守护

```python
from omni import OmniDaemon, OmniOrchestrator

orch = OmniOrchestrator("./omni_workspace", seed_path="seeds/tech_seeds.json")
daemon = OmniDaemon("./omni_workspace/state", pipeline=orch.run_cycle,
                    interval=30.0)
daemon.serve()  # PID 单实例 + SIGTERM 优雅退出 + 崩溃自愈
```

守护纪律：

| 机制 | 行为 |
|---|---|
| PID 单实例锁 | 已存活拒绝重复启动；陈旧 PID 自动接管 |
| 心跳 | 每轮写 `state/heartbeat` 时间戳 |
| 崩溃自愈 | 单轮异常记 `faults.log` 后继续，绝不静默退出 |
| 原子快照 | `state.json` 经 tmp+rename 写入，崩溃不写坏 |
| 优雅退出 | SIGTERM/SIGINT 置停机标志，当前轮完成后退出 |

## 复刻规格（能力契约）示例

```json
{
  "spec_id": "spec-bge-m3-embedding-model-1729550400",
  "name": "BGE-M3 embedding model",
  "kind": "library",
  "capabilities": ["retrieval"],
  "deps": [{"name": "sentence-transformers", "optional": true,
            "fallback": "lexical-hash-embedding"}],
  "min_impl_path": ["core", "retrieval"],
  "risk": "medium",
  "est_loc": 140
}
```

## 工程边界（诚实声明）

- 工厂生成的是**轻量骨架**（脚手架 + 能力契约 + 自测桩），不搬运
  上游源码——复刻的语义是「按能力契约重新轻量实现」，而非镜像分发。
- 前沿性评分只用于采集排序，不构成技术选型的真值判断。
- 高风险复刻（外部服务依赖 / 超大体量）默认 blocked，须人工复核
  后以 `--max-risk high` 显式放行。
- maxdepth/广度优先的外网采集为轻量实现，深度语义理解留给下游
  复刻规格消费方。

## 依赖

核心**零硬依赖**（纯 Python 3.8+ 标准库）。可选增强：

```
sentence-transformers>=2.2   # BGE-m3 生产嵌入（懒加载，缺失自动降级）
```

## 许可证

MIT，见 [LICENSE](LICENSE)。

## 消费方清单 (2026-10-24)

- **待评估: 与 Replicore 重叠度评估中 (M5), 暂列候选消费方=节点轻量复刻场景**

> 通道纪律: 本仓占最大化利用方案通道B(自动消费)/A; 无消费方=空转, 触发降级评审。规划: REPO-MAX-UTILIZATION-PLAN-V1.0-20261024 M3。真值源: ZONGYUAN-ROOT converge-20260928。

<!-- PORTAL:START (auto portal links, do not remove) -->

---

<p align="center">
  🌐 <a href="https://www.huodouai.com">火斗云智AIOS · 官网</a> ｜
  🧩 <a href="https://www.modelscope.cn/profile/zongyuanroot">魔搭 · ModelScope</a> ｜
  🧭 <a href="https://github.com/tanbopiao#从这里开始--start-here">更多作品 · 门面导航</a>
</p>

<p align="center"><sub>Portal links auto-appended · 只增不覆盖 · Powered by 火斗云智AIOS</sub></p>
<!-- PORTAL:END -->


## FAQ

**What is omni-replica?**
OmniReplica (omni-replica) — 通用技术轻量复刻架构：把全网前沿技术信号（GitHub Trending / Hacker News / arXiv）转化为结构化复刻. It is an original work of the tanbopiao preservation network, aligned with the network's curation standard and actively maintained.

**Who maintains this repository?**
The [tanbopiao preservation network](https://github.com/tanbopiao) — maintainer site: [huodouai.com](https://huodouai.com).

**Is this part of a larger network?**
Yes. It belongs to the [tanbopiao preservation network](https://github.com/tanbopiao), whose curation standard this repository follows; see [huodouai.com](https://huodouai.com) for the maintainer site.

## Agent 一键接入

```bash
python tests/test_omni.py
```

- 自装手册：[docs/agent-setup.md](docs/agent-setup.md)
- 技能卡：[SKILL.md](SKILL.md)
