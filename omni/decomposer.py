"""OmniReplica 全自动拆解器：技术信号 → 组件树 / 依赖图 / 接口清单。

拆解纪律（对应「全自动拆解」）：
    - 组件树：core（核心逻辑）/ interface（对外接口）/ adapter（外部适配）/
      persistence（持久化）/ daemon（常驻运行）五类节点
    - 依赖图：hard（核心必需）/ optional（可选增强，带 fallback）
    - 接口清单：从 topics + description 确定性推导
    - 最小复刻面：组件 ∩ 能力契约 的收敛集
    - 每项拆解结果带置信度（rule-hit 数归一化），低置信度标记需人工复核
"""
import re

ANCHOR = "Ω₀⊂⊙∞⊂Ω"
DID = "DID-BR-000002"

COMPONENT_TYPES = ("core", "interface", "adapter", "persistence", "daemon")

# 组件推导规则：关键词 → 组件类型
_COMPONENT_RULES = [
    (re.compile(r"\b(engine|core|kernel|logic|algorithm|model|infer)", re.I), "core"),
    (re.compile(r"\b(api|sdk|client|cli|interface|protocol|mcp)", re.I), "interface"),
    (re.compile(r"\b(integration|connector|webhook|adapter|plugin)", re.I), "adapter"),
    (re.compile(r"\b(storage|persist|database|vector|lake|ledger|cache)", re.I), "persistence"),
    (re.compile(r"\b(daemon|service|server|watchdog|monitor|scheduler)", re.I), "daemon"),
]

# 接口推导规则
_INTERFACE_RULES = [
    (re.compile(r"\b(cli|command)", re.I), "CLI:main(argv)"),
    (re.compile(r"\b(api|rest|http)", re.I), "HTTP:REST"),
    (re.compile(r"\b(sdk|library|python|typescript|rust|go)", re.I), "LIB:import"),
    (re.compile(r"\b(daemon|service|watchdog)", re.I), "SVC:start/stop/heartbeat"),
    (re.compile(r"\b(mcp|protocol)", re.I), "PROTO:JSON-RPC stdio"),
]

# 依赖推导：关键词 → (依赖名, 必需性, 降级通道)
_DEPENDENCY_RULES = [
    (re.compile(r"\b(embedding|bge|sentence-transformers|e5)", re.I),
     ("sentence-transformers", "optional", "lexical-hash-embedding")),
    (re.compile(r"\b(torch|gpu|cuda|inference)", re.I),
     ("torch", "optional", "cpu-lexical-degraded")),
    (re.compile(r"\b(scrape|crawl|beautifulsoup|parse html)", re.I),
     ("beautifulsoup4", "optional", "regex-parse")),
    (re.compile(r"\b(http request|requests|httpx)", re.I),
     ("httpx", "optional", "urllib-stdlib")),
    (re.compile(r"\b(z3|smt|solver|prover)", re.I),
     ("z3-solver", "optional", "pure-logic-fallback")),
]


class Decomposition:
    """技术拆解结果。"""

    def __init__(self, signal):
        self.signal_id = signal.sid
        self.signal_title = signal.title
        text = "%s %s %s" % (signal.title, signal.summary,
                             " ".join(signal.tags))
        self.components = self._components(text)
        self.dependencies = self._dependencies(text)
        self.interfaces = self._interfaces(text)
        self.min_replica_surface = self._min_surface(self.components)
        self.confidence = self._confidence(text, self.components)
        self.needs_review = self.confidence < 0.5
        self.anchor = ANCHOR
        self.did = DID

    @staticmethod
    def _components(text):
        found = []
        for pattern, comp in _COMPONENT_RULES:
            if pattern.search(text) and comp not in found:
                found.append(comp)
        return found or ["core"]

    @staticmethod
    def _dependencies(text):
        deps = []
        seen = set()
        for pattern, (name, kind, fallback) in _DEPENDENCY_RULES:
            if pattern.search(text) and name not in seen:
                seen.add(name)
                deps.append({"name": name, "kind": kind, "fallback": fallback})
        return deps

    @staticmethod
    def _interfaces(text):
        found = []
        for pattern, iface in _INTERFACE_RULES:
            if pattern.search(text) and iface not in found:
                found.append(iface)
        return found or ["LIB:import"]

    @staticmethod
    def _min_surface(components):
        """最小复刻面：核心组件优先，daemon 仅在检测到时纳入。"""
        priority = ["core", "interface", "persistence", "adapter", "daemon"]
        return [c for c in priority if c in components]

    @staticmethod
    def _confidence(text, components):
        """置信度 = 命中组件数 / 组件类型总数（归一化到 0.5-1.0）。"""
        hits = len(components)
        base = min(1.0, 0.5 + 0.5 * (hits / len(COMPONENT_TYPES)))
        # 标题过短（信息不足）降置信
        if len(text.strip()) < 20:
            base *= 0.8
        return round(base, 3)

    def to_dict(self):
        return {
            "signal_id": self.signal_id,
            "signal_title": self.signal_title,
            "components": self.components,
            "dependencies": self.dependencies,
            "interfaces": self.interfaces,
            "min_replica_surface": self.min_replica_surface,
            "confidence": self.confidence,
            "needs_review": self.needs_review,
            "anchor": ANCHOR, "did": DID,
        }


def decompose(signal):
    """信号 → 拆解结果。"""
    return Decomposition(signal)


def decomposition_summary(dec):
    return ("%s | comps=%s | deps=%d | ifaces=%s | conf=%.2f%s"
            % (dec.signal_title[:36], ",".join(dec.components),
               len(dec.dependencies), ",".join(dec.interfaces)[:40],
               dec.confidence, " [REVIEW]" if dec.needs_review else ""))
