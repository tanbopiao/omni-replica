"""OmniReplica 复刻规格：技术信号 → 结构化能力契约。

复刻规格是「轻量工程化」的中枢：把模糊的技术信号转化为
可执行的能力契约（capability contract），供工厂按模板落地。

风险分级纪律：
    low    —— 纯标准库可实现，无外部服务依赖
    medium —— 需可选依赖（如嵌入模型），有降级通道
    high   —— 依赖外部服务/重资源，须人工复核后放行
"""
import re
import time

ANCHOR = "Ω₀⊂⊙∞⊂Ω"
DID = "DID-BR-000002"

KINDS = ("cli", "library", "daemon")

# 信号文本 → 复刻类型 推导规则（确定性）
_KIND_RULES = [
    (re.compile(r"\b(cli|command[- ]line|terminal|shell)\b", re.I), "cli"),
    (re.compile(r"\b(daemon|service|server|watchdog|monitor)\b", re.I), "daemon"),
    (re.compile(r"\b(library|sdk|framework|engine|toolkit)\b", re.I), "library"),
]

# 能力契约抽取：关键词 → 能力域
_CAPABILITY_RULES = [
    (re.compile(r"\b(agent|autonomous|planner|orchestrat)", re.I), "agent-control"),
    (re.compile(r"\b(rag|retriev|embedding|vector|search)", re.I), "retrieval"),
    (re.compile(r"\b(causal|graph|path|reasoning)", re.I), "reasoning"),
    (re.compile(r"\b(monitor|observ|metric|log)", re.I), "observability"),
    (re.compile(r"\b(persist|storage|lake|ledger|hash|lock)", re.I), "persistence"),
    (re.compile(r"\b(circuit|breaker|fault|heal|resilien)", re.I), "resilience"),
    (re.compile(r"\b(scrape|crawl|fetch|radar|trending)", re.I), "collection"),
]


def _slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return s[:48] or "unnamed-replica"


class ReplicaSpec:
    """结构化复刻规格（能力契约）。"""

    def __init__(self, signal):
        self.spec_id = "spec-%s-%d" % (_slug(signal.title), int(signal.discovered_at))
        self.name = signal.title
        self.source_signal = signal.to_dict()
        self.kind = self._derive_kind(signal)
        self.capabilities = self._derive_capabilities(signal)
        self.interfaces = self._derive_interfaces(self.kind)
        self.deps = self._derive_deps(signal)
        self.min_impl_path = self._derive_min_path(self.capabilities, self.kind)
        self.risk = self._derive_risk(self.deps, signal)
        self.est_loc = self._estimate_loc(self.capabilities)
        self.created_at = round(time.time(), 3)
        self.anchor = ANCHOR
        self.did = DID

    @staticmethod
    def _derive_kind(sig):
        text = "%s %s" % (sig.title, sig.summary)
        for pattern, kind in _KIND_RULES:
            if pattern.search(text):
                return kind
        return "library"

    @staticmethod
    def _derive_capabilities(sig):
        text = "%s %s %s" % (sig.title, sig.summary, " ".join(sig.tags))
        caps = []
        for pattern, cap in _CAPABILITY_RULES:
            if pattern.search(text) and cap not in caps:
                caps.append(cap)
        return caps or ["generic"]

    @staticmethod
    def _derive_interfaces(kind):
        base = ["run()"]
        if kind == "cli":
            base = ["main(argv)", "run(args)"]
        elif kind == "daemon":
            base = ["start()", "stop()", "heartbeat()", "status()"]
        return base

    @staticmethod
    def _derive_deps(sig):
        """依赖推导：轻量优先，仅可选依赖登记，核心恒零硬依赖。"""
        deps = []
        text = ("%s %s" % (sig.title, sig.summary)).lower()
        if "embedding" in text or "bge" in text or "sentence" in text:
            deps.append({"name": "sentence-transformers", "optional": True,
                         "fallback": "lexical-hash-embedding"})
        if "scrape" in text or "crawl" in text or "trending" in text:
            deps.append({"name": "beautifulsoup4", "optional": True,
                         "fallback": "regex-parse"})
        return deps

    def _derive_min_path(self, caps, kind):
        """最小实现路径：能力域 → 模块清单（单文件优先）。"""
        mods = ["core"]
        if "retrieval" in caps:
            mods.append("retrieval")
        if "reasoning" in caps:
            mods.append("reasoning")
        if "persistence" in caps:
            mods.append("persistence")
        if kind == "daemon":
            mods.append("daemon")
        return mods

    @staticmethod
    def _derive_risk(deps, sig):
        if any(not d.get("optional", True) for d in deps):
            return "high"
        if deps:
            return "medium"
        if sig.stars > 50000:
            return "medium"  # 大体量项目复刻须人工复核
        return "low"

    def _estimate_loc(self, caps):
        return 80 + 60 * len(caps)

    def to_dict(self):
        return {
            "spec_id": self.spec_id, "name": self.name, "kind": self.kind,
            "capabilities": self.capabilities, "interfaces": self.interfaces,
            "deps": self.deps, "min_impl_path": self.min_impl_path,
            "risk": self.risk, "est_loc": self.est_loc,
            "source_signal": self.source_signal,
            "created_at": self.created_at,
            "anchor": ANCHOR, "did": DID,
        }

    @classmethod
    def from_dict(cls, d):
        from .radar import TechSignal
        sig = TechSignal.from_dict(d.get("source_signal", {}))
        spec = cls(sig)
        spec.spec_id = d.get("spec_id", spec.spec_id)
        spec.kind = d.get("kind", spec.kind)
        spec.capabilities = d.get("capabilities", spec.capabilities)
        spec.interfaces = d.get("interfaces", spec.interfaces)
        spec.deps = d.get("deps", spec.deps)
        spec.min_impl_path = d.get("min_impl_path", spec.min_impl_path)
        spec.risk = d.get("risk", spec.risk)
        spec.est_loc = d.get("est_loc", spec.est_loc)
        spec.created_at = d.get("created_at", spec.created_at)
        return spec


def build_spec(signal, max_risk="medium"):
    """信号 → 规格；超风险阈值的规格标记 blocked（不静默放行）。"""
    spec = ReplicaSpec(signal)
    spec.blocked = spec.risk == "high" and max_risk != "high"
    return spec


def spec_summary(spec):
    return ("[%s] %s | kind=%s | caps=%s | risk=%s | ~%d LOC"
            % (spec.spec_id[:24], spec.name[:40], spec.kind,
               ",".join(spec.capabilities), spec.risk, spec.est_loc))
