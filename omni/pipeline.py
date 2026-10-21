"""OmniReplica 九阶段全自动流水线：全域搜索 → 联邦登记。

阶段序列（全自动，单阶段失败隔离不中断）：
    S1 SEARCH      全域仓库搜索（多平台聚合 + 降级）
    S2 DECOMPOSE   全自动拆解（组件树/依赖图/接口/最小复刻面）
    S3 REPLICA     复刻规格 + 轻量工厂产物
    S4 LAND        轻量工程落地（产物工程化补齐 + manifest）
    S5 WHITEPAPER  技术白皮书自动提炼
    S6 PUBLISH     全域仓库推送（Gitee/AtomGit/GitHub）
    S7 DEPLOY      本地内核部署（core/capabilities + 自测门禁）
    S8 VERIFY      端到端验证（门禁回归 + 锁档稳定性）
    S9 CONVERGE    全域锁档 + 联邦记忆内核登记 + 审计链

对应元规则：先锚定（S1-S2）→ 再校验逻辑（S8）→ 再生成内容（S3-S5）→
最后复核真值（S9）。任何阶段失败记入 faults，不静默跳过。
"""
import json
import os
import re
import time

from .sources import GlobalRepoRadar
from .decomposer import decompose, decomposition_summary
from .spec import build_spec, spec_summary
from .forge import ReplicaForge
from .whitepaper import write_whitepaper
from .publisher import GlobalPublisher, PushResult
from .deployer import KernelDeployer, DeployRecord
from .ledger import ReplicaLedger

ANCHOR = "Ω₀⊂⊙∞⊂Ω"
DID = "DID-BR-000002"

STAGES = ("SEARCH", "DECOMPOSE", "REPLICA", "LAND", "WHITEPAPER",
          "PUBLISH", "DEPLOY", "VERIFY", "CONVERGE")


def _slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return s[:48] or "unnamed-replica"


class AutoPipeline:
    """九阶段全自动流水线。"""

    def __init__(self, workspace, seed_path=None, query="ai agent",
                 max_risk="medium", top_n=3, repo_name="omni-replica",
                 deploy_enabled=True, publish_platforms=(),
                 deployer=None, project_dir=None):
        self.workspace = workspace
        self.radar = GlobalRepoRadar(
            seed_path=seed_path,
            sources=None)  # 默认全平台
        self.forge = ReplicaForge(workspace)
        self.ledger = ReplicaLedger(workspace)
        self.deployer = deployer or KernelDeployer()
        self.project_dir = project_dir or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..")
        self.query = query
        self.max_risk = max_risk
        self.top_n = top_n
        self.repo_name = repo_name
        self.deploy_enabled = deploy_enabled
        self.publish_platforms = publish_platforms
        self.faults = []
        self.results = {}

    def _guard(self, stage, fn):
        """阶段守卫：异常隔离 + 记录。"""
        try:
            return fn()
        except Exception as exc:
            self.faults.append({"stage": stage, "error": type(exc).__name__,
                                "at": round(time.time(), 3)})
            return {"error": type(exc).__name__, "stage": stage}

    # ---- S1 全域搜索 ----
    def stage_search(self, allow_network=True):
        def run():
            signals = self.radar.search(allow_network=allow_network)
            self._signals = signals
            return {"signals": len(signals),
                    "degraded": self.radar.degraded,
                    "top": [{"title": s.title, "score": s.score,
                             "source": s.source}
                            for s in signals[:self.top_n]]}
        return self._guard("SEARCH", run)

    # ---- S2 全自动拆解 ----
    def stage_decompose(self):
        def run():
            decs = [decompose(s) for s in
                    getattr(self, "_signals", [])[:self.top_n]]
            self._decompositions = decs
            return {"decompositions": [decomposition_summary(d) for d in decs],
                    "needs_review": sum(1 for d in decs if d.needs_review)}
        return self._guard("DECOMPOSE", run)

    # ---- S3 复刻 ----
    def stage_replica(self):
        def run():
            specs = []
            for sig in getattr(self, "_signals", [])[:self.top_n]:
                specs.append(build_spec(sig, max_risk=self.max_risk))
            self._specs = specs
            return {"specs": [spec_summary(s) for s in specs],
                    "blocked": sum(1 for s in specs
                                   if getattr(s, "blocked", False))}
        return self._guard("REPLICA", run)

    # ---- S4 轻量工程落地 ----
    def stage_land(self):
        def run():
            forged = []
            for spec in getattr(self, "_specs", []):
                if getattr(spec, "blocked", False):
                    continue
                rec = self.forge.forge(spec)
                forged.append(rec["slug"])
            self._forged = forged
            return {"forged": forged}
        return self._guard("LAND", run)

    # ---- S5 白皮书提炼 ----
    def stage_whitepaper(self):
        def run():
            paths = []
            specs = getattr(self, "_specs", [])
            decs = getattr(self, "_decompositions", [])
            for i, spec in enumerate(specs):
                if getattr(spec, "blocked", False):
                    continue
                dec = decs[i] if i < len(decs) else None
                if dec is None:
                    continue
                slug = _slug(spec.name)
                artifacts = self.forge.manifest["replicas"]
                arts = [f for r in artifacts if r["slug"] == slug
                        for f in r["files"]]
                p = write_whitepaper(self.workspace, slug, spec, dec,
                                     artifacts=arts)
                paths.append(p)
            self._whitepapers = paths
            return {"whitepapers": [os.path.basename(p) for p in paths]}
        return self._guard("WHITEPAPER", run)

    # ---- S6 全域推送 ----
    def stage_publish(self):
        def run():
            if not self.publish_platforms:
                return {"skipped": "no platforms configured"}
            pub = GlobalPublisher(self.project_dir, self.repo_name)
            # 推送对象是本架构项目仓（含全部源码）
            results = pub.push_all(self.publish_platforms)
            self._publish_results = results
            return {"results": [r.to_dict() for r in results]}
        return self._guard("PUBLISH", run)

    # ---- S7 本地内核部署 ----
    def stage_deploy(self):
        def run():
            if not self.deploy_enabled:
                return {"skipped": "deploy disabled"}
            deployed = []
            for slug in getattr(self, "_forged", []):
                src_dir = os.path.join(self.workspace, slug)
                if not os.path.isdir(src_dir):
                    continue
                recs = self.deployer.deploy_dir(src_dir)
                deployed.extend(r.to_dict() for r in recs)
            self._deployed = deployed
            return {"deployed": deployed}
        return self._guard("DEPLOY", run)

    # ---- S8 端到端验证 ----
    def stage_verify(self):
        def run():
            checks = []
            # 1. 产物自测门禁回归
            for slug in getattr(self, "_forged", []):
                entry = os.path.join(self.workspace, slug,
                                     "%s.py" % slug)
                if os.path.exists(entry):
                    ok, detail = self.deployer.selftest_gate(entry)
                    checks.append({"check": "selftest:%s" % slug,
                                   "ok": ok})
            # 2. 部署回归（含 failed —— 不许被 all_ok 掩盖）
            for d in getattr(self, "_deployed", []):
                if d["action"] == "failed":
                    checks.append({"check": "deployed:%s" % d["name"],
                                   "ok": False})
                else:
                    v = self.deployer.verify_deployed([d["name"]])
                    checks.append({"check": "deployed:%s" % d["name"],
                                   "ok": bool(v) and v[0]["ok"]})
            # 3. 锁档稳定性（两次锁档根哈希一致）
            lock1 = self.ledger.lock()
            lock2 = self.ledger.lock()
            stable = lock1["root_hash"] == lock2["root_hash"]
            checks.append({"check": "merkle-stability", "ok": stable})
            all_ok = all(c["ok"] for c in checks) if checks else False
            return {"checks": checks, "all_ok": all_ok,
                    "root_hash": lock1["root_hash"],
                    "file_count": lock1["file_count"]}
        return self._guard("VERIFY", run)

    # ---- S9 全域收敛（锁档已在 VERIFY 完成，此处出总账）----
    def stage_converge(self):
        def run():
            lock = self.ledger.lock()
            self.ledger.audit("omni-auto-pipeline", {
                "query": self.query,
                "signals": len(getattr(self, "_signals", [])),
                "forged": len(getattr(self, "_forged", [])),
                "deployed": len(getattr(self, "_deployed", [])),
                "whitepapers": len(getattr(self, "_whitepapers", [])),
                "faults": len(self.faults),
                "root_hash": lock["root_hash"],
            })
            return {"root_hash": lock["root_hash"],
                    "file_count": lock["file_count"],
                    "total_bytes": lock["total_bytes"],
                    "faults": len(self.faults)}
        return self._guard("CONVERGE", run)

    # ---- 全自动执行 ----
    def run(self, allow_network=True):
        """执行九阶段全自动流水线。返回全量结果。"""
        plan = [
            ("SEARCH", lambda: self.stage_search(allow_network)),
            ("DECOMPOSE", self.stage_decompose),
            ("REPLICA", self.stage_replica),
            ("LAND", self.stage_land),
            ("WHITEPAPER", self.stage_whitepaper),
            ("PUBLISH", self.stage_publish),
            ("DEPLOY", self.stage_deploy),
            ("VERIFY", self.stage_verify),
            ("CONVERGE", self.stage_converge),
        ]
        for name, fn in plan:
            self.results[name] = fn()
        self.results["_summary"] = {
            "stages": len(plan),
            "faults": self.faults,
            "anchor": ANCHOR, "did": DID,
            "finished_at": round(time.time(), 3),
        }
        return self.results
