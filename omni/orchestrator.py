"""OmniReplica 总编排：采集 → 评估 → 复刻 → 登记 全链路闭环。

对应 BASELINE-V40 L0-L6 协议栈的工程化映射：
    L0 语义前置锁   → build_specs（信号语义锁定 + 风险前置拦截）
    L1 稳态防护     → OmniDaemon（死循环熔断 / 崩溃自愈）
    L2 公理校验     → causal_path_calculator（若在役，因果链校验）
    L3 不变量校验   → hypothesis_simulator（若在役，命题一致性）
    L4 记忆联邦收敛 → ReplicaLedger（锁档 + 审计链 + pool.db 登记）
    L5 工程化闭环   → ReplicaForge（标准化产物 + manifest）
    L6 超认知进化   → 每轮复盘统计（吸收率 / 复刻率 / 故障率）
"""
import time

from .radar import TechRadar
from .spec import build_spec, spec_summary
from .forge import ReplicaForge
from .ledger import ReplicaLedger

ANCHOR = "Ω₀⊂⊙∞⊂Ω"
DID = "DID-BR-000002"


class OmniOrchestrator:
    """全能架构总编排。"""

    def __init__(self, workspace, seed_path=None, max_risk="medium",
                 forge_top=3):
        self.workspace = workspace
        self.radar = TechRadar(seed_path=seed_path)
        self.forge = ReplicaForge(workspace)
        self.ledger = ReplicaLedger(workspace)
        self.max_risk = max_risk
        self.forge_top = forge_top
        self.stats = {"scanned": 0, "specced": 0, "blocked": 0,
                      "forged": 0, "converged": 0, "rounds": 0}

    # ---- 四相流水线 ----
    def phase_scan(self, daemon=None, allow_network=True):
        signals = self.radar.scan(allow_network=allow_network)
        self.stats["scanned"] += len(signals)
        return {"signals": len(signals), "degraded": self.radar.degraded,
                "top": [{"title": s.title, "score": s.score,
                         "source": s.source} for s in signals[:5]]}

    def phase_assess(self, daemon=None):
        """评估：信号 → 规格；高风险未放行标记 blocked（不静默跳过）。"""
        specs = []
        for sig in self.radar.top(n=self.forge_top):
            spec = build_spec(sig, max_risk=self.max_risk)
            if getattr(spec, "blocked", False):
                self.stats["blocked"] += 1
            else:
                self.stats["specced"] += 1
            specs.append(spec)
        self._pending_specs = specs
        return {"specs": [spec_summary(s) for s in specs],
                "blocked": self.stats["blocked"]}

    def phase_forge(self, daemon=None):
        forged = []
        for spec in getattr(self, "_pending_specs", []):
            if getattr(spec, "blocked", False):
                continue
            try:
                rec = self.forge.forge(spec)
                forged.append(rec["slug"])
                self.stats["forged"] += 1
            except Exception as exc:
                forged.append("error:%s" % type(exc).__name__)
        return {"forged": forged}

    def phase_converge(self, daemon=None):
        lock = self.ledger.lock()
        self.ledger.audit("omni-converge", {
            "root_hash": lock["root_hash"],
            "file_count": lock["file_count"],
            "replicas": len(self.forge.list_replicas())})
        self.stats["converged"] += 1
        return {"root_hash": lock["root_hash"],
                "file_count": lock["file_count"]}

    # ---- 单轮闭环（注入 daemon 的 pipeline）----
    def run_cycle(self, daemon=None, phase=None, allow_network=True):
        phase_fn = {
            "SCANNING": self.phase_scan,
            "ASSESSING": self.phase_assess,
            "FORGING": self.phase_forge,
            "CONVERGING": self.phase_converge,
        }
        fn = phase_fn.get(phase)
        if fn is None:
            raise ValueError("unknown phase: %s" % phase)
        if phase == "SCANNING":
            return fn(allow_network=allow_network)
        return fn()

    def run_round(self, allow_network=True):
        """完整一轮（不经 daemon，供 CLI / 测试直接调用）。"""
        result = {}
        for phase in ("SCANNING", "ASSESSING", "FORGING", "CONVERGING"):
            result[phase] = self.run_cycle(phase=phase,
                                           allow_network=allow_network)
        self.stats["rounds"] += 1
        return result

    def review(self):
        """L6 复盘：吸收率 / 复刻率 / 阻塞率。"""
        s = self.stats
        absorb = (s["specced"] / s["scanned"]) if s["scanned"] else 0.0
        forge_rate = (s["forged"] / s["specced"]) if s["specced"] else 0.0
        block_rate = (s["blocked"] / s["scanned"]) if s["scanned"] else 0.0
        return {"absorb_rate": round(absorb, 3),
                "forge_rate": round(forge_rate, 3),
                "block_rate": round(block_rate, 3),
                "rounds": s["rounds"],
                "anchor": ANCHOR, "did": DID}
