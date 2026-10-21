"""OmniReplica 白皮书提炼器：复刻产物 + 拆解 + 锁档 → 结构化技术白皮书。

对应「全自动提炼技术白皮书」：
    - 输入：spec（能力契约）+ decomposition（拆解）+ forge 产物 + lock（锁档）
    - 输出：Markdown 白皮书（技术画像 / 拆解 / 复刻实现 / 锁档证据 / 复现步骤）
    - 纯标准库生成，产物同样零硬依赖
"""
import os
import time

ANCHOR = "Ω₀⊂⊙∞⊂Ω"
DID = "DID-BR-000002"

WHITEPAPER_TEMPLATE = """# {title} · 轻量复刻技术白皮书

> 溯源：{source_url}
> 规格：`{spec_id}` | 拆解置信度：{confidence}
> 锚点：{anchor} | {did} | 生成于 {ts}

## 1. 技术画像

| 维度 | 值 |
|---|---|
| 技术名称 | {title} |
| 来源平台 | {source_platform} |
| 前沿性评分 | {score} |
| 星标 / 语言 | {stars} / {language} |
| 复刻类型 | {kind} |
| 风险分级 | {risk} |

## 2. 全自动拆解

**组件树**（{component_count} 节点）：

{component_tree}

**依赖图**（{dep_count} 项，核心零硬依赖纪律）：

{dependency_table}

**接口清单**：

{interface_list}

**最小复刻面**：{min_surface}

## 3. 复刻实现

能力契约：{capabilities}

产物文件：

{artifact_list}

## 4. 全域锁档证据

- Merkle 根哈希：`{root_hash}`
- 文件数 / 字节：{file_count} / {total_bytes}
- 锁档时间：{locked_at}
- 纪律：任何产物改写即根哈希失配，触发漂移反馈回退

## 5. 复现步骤

```bash
# 1. 自测验证
python tests/test_omni.py

# 2. 离线单轮闭环（种子降级）
python -m omni.cli round --offline --workspace ./omni_workspace

# 3. 全域锁档核验
python -m omni.cli lock --workspace ./omni_workspace
```

## 6. 工程边界（诚实声明）

- 本白皮书由 OmniReplica 全自动提炼，内容为轻量复刻规格与实现骨架，
  不搬运上游源码；复刻语义为「按能力契约重新轻量实现」。
- 拆解置信度 {confidence}{review_note}。
- 前沿性评分仅用于采集排序，不构成技术选型真值判断。
"""


def _tree_text(components):
    lines = []
    icons = {"core": "├─ core      核心逻辑",
             "interface": "├─ interface 对外接口",
             "adapter": "├─ adapter   外部适配",
             "persistence": "├─ persistence 持久化",
             "daemon": "└─ daemon    常驻运行"}
    for c in components:
        lines.append(icons.get(c, "├─ %s" % c))
    return "\n".join(lines) if lines else "（无）"


def _dep_table(deps):
    if not deps:
        return "（零依赖 —— 核心纯标准库）"
    rows = ["| 依赖 | 必需性 | 降级通道 |", "|---|---|---|"]
    for d in deps:
        rows.append("| %s | %s | %s |"
                    % (d["name"], d["kind"], d["fallback"]))
    return "\n".join(rows)


def _iface_list(ifaces):
    return "\n".join("- `%s`" % i for i in ifaces)


def _artifact_list(artifacts):
    if not artifacts:
        return "（待复刻）"
    return "\n".join("- `%s`" % a for a in artifacts)


def refine_whitepaper(spec, decomposition, lock=None, artifacts=None):
    """提炼白皮书 Markdown。返回文本。"""
    sig = spec.source_signal
    title = spec.name or "Unnamed Tech"
    text = WHITEPAPER_TEMPLATE.format(
        title=title,
        source_url=sig.get("url", ""),
        source_platform=sig.get("source", ""),
        score=sig.get("score", 0),
        stars=sig.get("stars", 0),
        language=sig.get("language") or "-",
        spec_id=spec.spec_id,
        confidence=decomposition.confidence,
        kind=spec.kind,
        risk=spec.risk,
        component_count=len(decomposition.components),
        component_tree=_tree_text(decomposition.components),
        dep_count=len(decomposition.dependencies),
        dependency_table=_dep_table(decomposition.dependencies),
        interface_list=_iface_list(decomposition.interfaces),
        min_surface=" → ".join(decomposition.min_replica_surface),
        capabilities=", ".join(spec.capabilities),
        artifact_list=_artifact_list(artifacts),
        root_hash=(lock or {}).get("root_hash", "（未锁档）"),
        file_count=(lock or {}).get("file_count", 0),
        total_bytes=(lock or {}).get("total_bytes", 0),
        locked_at=(lock or {}).get("locked_at", "—"),
        anchor=ANCHOR, did=DID,
        ts=time.strftime("%Y-%m-%d %H:%M:%S"),
        review_note="（低于 0.5，建议人工复核）"
        if decomposition.needs_review else "",
    )
    return text


def write_whitepaper(workspace, slug, spec, decomposition,
                     lock=None, artifacts=None):
    """写白皮书到工作区 whitepapers/ 目录。返回路径。"""
    wp_dir = os.path.join(workspace, "whitepapers")
    os.makedirs(wp_dir, exist_ok=True)
    path = os.path.join(wp_dir, "%s.md" % slug)
    with open(path, "w", encoding="utf-8") as f:
        f.write(refine_whitepaper(spec, decomposition, lock, artifacts))
    return path
