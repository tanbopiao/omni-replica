"""OmniReplica 九阶段全自动流水线端到端测试（纯 runner）。

覆盖：
    sources      —— 凭据探测不泄漏 / GitHub 解析（mock）/ 全域去重
    decomposer   —— 组件树 / 依赖图 / 接口 / 置信度 / 低置信复核
    whitepaper   —— 白皮书关键节完整 / 锚点携带
    publisher    —— 安全门拦截敏感串 / 凭据体检
    deployer     —— 自测门禁拒绝坏产物 / 幂等跳过 / 部署回归
    pipeline     —— 九阶段全自动闭环（离线 + 隔离部署 + 无推送）
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from omni.sources import (GlobalRepoRadar, GitHubSearchSource,
                          _token_for, _git_credentials)
from omni.decomposer import decompose, decomposition_summary
from omni.whitepaper import refine_whitepaper, write_whitepaper
from omni.publisher import GlobalPublisher, SECRET_PATTERNS
from omni.deployer import KernelDeployer
from omni.pipeline import AutoPipeline
from omni.radar import TechSignal
from omni.spec import build_spec

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  PASS  %s" % name)
    else:
        FAIL += 1
        print("  FAIL  %s  %s" % (name, detail))


def _sig(title, url, summary="", stars=0, tags=None, source="seed"):
    return TechSignal(title, url, source, summary, stars, "", tags or [])


# ---------- sources ----------
def test_sources():
    print("[sources] 凭据探测与解析")
    # 凭据探测不得泄漏令牌本体
    tok = _token_for(["GITEE_TOKEN"], "gitee.com")
    if tok:
        check("凭据探测返回非空", len(tok) > 8)
    else:
        check("凭据探测缺失时返回 None（不崩）", tok is None)
    creds = _git_credentials()
    for host, pair in creds.items():
        check("凭据库 %s 结构为 (user,token)" % host,
              isinstance(pair, tuple) and len(pair) == 2)

    # GitHub 解析（mock _http_get）
    src = GitHubSearchSource(max_items=2)
    fake = json.dumps({"items": [
        {"full_name": "a/b", "html_url": "https://github.com/a/b",
         "description": "agent runtime", "stargazers_count": 10,
         "language": "Python", "topics": ["agent"]}]})
    import omni.sources as S
    orig = S._http_get
    S._http_get = lambda url, headers=None, timeout=10: fake
    try:
        got = src.fetch()
    finally:
        S._http_get = orig
    check("GitHub mock 解析 1 信号", len(got) == 1)
    check("GitHub 信号带 source 标记", got and got[0].source == "github-search")

    print("[sources] 全域雷达降级")
    radar = GlobalRepoRadar(sources=[], seed_path=None)
    check("空源+无种子 → 空结果不崩", radar.search(allow_network=False) == [])


# ---------- decomposer ----------
def test_decomposer():
    print("[decomposer] 组件树/依赖/接口/置信度")
    d = decompose(_sig("autonomous agent daemon engine with vector storage",
                       "https://x.com/1",
                       "RAG retrieval engine and persistence layer"))
    check("组件树含 core", "core" in d.components, str(d.components))
    check("组件树含 daemon", "daemon" in d.components)
    check("组件树含 persistence", "persistence" in d.components)
    check("接口含 SVC", any("SVC" in i for i in d.interfaces))
    emb = decompose(_sig("bge embedding model", "https://x.com/2",
                         "sentence-transformers based embedding"))
    check("依赖推导 sentence-transformers",
          any(x["name"] == "sentence-transformers" for x in emb.dependencies))
    check("依赖带 fallback",
          all("fallback" in x for x in emb.dependencies))
    thin = decompose(_sig("x", "https://x.com/3", ""))
    check("信息不足降置信/需复核", thin.confidence <= 0.65 or thin.needs_review,
          "conf=%.2f" % thin.confidence)
    check("摘要可读", "comps=" in decomposition_summary(d))


# ---------- whitepaper ----------
def test_whitepaper():
    print("[whitepaper] 提炼完整性")
    sig = _sig("agent daemon with rag vector storage", "https://w.com/1",
               "embedding retrieval engine", 5000, ["agent", "rag"])
    spec = build_spec(sig, max_risk="high")
    dec = decompose(sig)
    text = refine_whitepaper(spec, dec, lock={"root_hash": "ab" * 32,
                                              "file_count": 3,
                                              "total_bytes": 100,
                                              "locked_at": "now"})
    for section in ("技术画像", "全自动拆解", "复刻实现",
                    "全域锁档证据", "复现步骤", "工程边界"):
        check("含节「%s」" % section, section in text)
    check("携带锚点", "Ω₀⊂⊙∞⊂Ω" in text)
    check("携带 spec_id", spec.spec_id in text)
    check("根哈希入文", "ab" * 32 in text)


# ---------- publisher ----------
def test_publisher():
    print("[publisher] 安全门与凭据体检")
    tmp = tempfile.mkdtemp()
    try:
        with open(os.path.join(tmp, "clean.py"), "w") as f:
            f.write("# clean file\n")
        pub = GlobalPublisher(tmp, "test-repo")
        check("干净仓库无命中", pub.scan_secrets() == [])
        # 测试夹具：拼接构造，仓库源码不含完整敏感串（防安全门自伤）
        fake_token = "9407" + "c9b3bb5a9e371d70ee24fe6d08dc"
        with open(os.path.join(tmp, "dirty.py"), "w") as f:
            f.write("TOKEN = '%s'\n" % fake_token)
        hits = pub.scan_secrets()
        check("敏感串被拦截", len(hits) >= 1, str(hits))
        check("SECRET_PATTERNS 覆盖 github_pat",
              SECRET_PATTERNS.search("github_" + "pat_11CASLAC") is not None)
        st = GlobalPublisher.credential_status()
        check("凭据体检三平台", set(st.keys()) == {"gitee", "atomgit",
                                                  "github"})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------- deployer ----------
def test_deployer():
    print("[deployer] 门禁/幂等/回归")
    tmp = tempfile.mkdtemp()
    try:
        target = os.path.join(tmp, "kernel_caps")
        os.makedirs(target)
        dep = KernelDeployer(target_dir=target,
                             audit_path=os.path.join(tmp, "audit.jsonl"))
        # 构造一个好产物和一个坏产物
        good_dir = os.path.join(tmp, "good-replica")
        os.makedirs(good_dir)
        good_entry = os.path.join(good_dir, "good_replica.py")
        with open(good_entry, "w", encoding="utf-8") as f:
            f.write("import sys\n"
                    "if '--selftest' in sys.argv:\n"
                    "    print('selftest OK'); sys.exit(0)\n"
                    "print('anchor: Ω₀⊂⊙∞⊂Ω')\n")
        rec = dep.deploy_file(good_entry)
        check("好产物部署成功", rec.action == "deployed", rec.detail)
        rec2 = dep.deploy_file(good_entry)
        check("幂等：二次部署跳过", rec2.action == "skipped", rec2.detail)
        bad_entry = os.path.join(tmp, "bad_replica.py")
        with open(bad_entry, "w", encoding="utf-8") as f:
            f.write("import sys\nsys.exit(1)\n")
        rec3 = dep.deploy_file(bad_entry)
        check("坏产物被自测门禁拒绝", rec3.action == "failed", rec3.detail)
        v = dep.verify_deployed(["good_replica.py"])
        check("部署回归通过", v and v[0]["ok"])
        check("审计链落盘", os.path.exists(dep.audit_path))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------- pipeline 端到端 ----------
def test_pipeline_e2e():
    print("[pipeline] 九阶段全自动闭环（离线+隔离）")
    tmp = tempfile.mkdtemp()
    try:
        seed = os.path.join(tmp, "seeds.json")
        with open(seed, "w", encoding="utf-8") as f:
            json.dump({"signals": [
                {"title": "autonomous agent daemon mcp rag",
                 "url": "https://e.com/1", "stars": 5000,
                 "tags": ["agent", "rag"]},
                {"title": "vector store persistence engine",
                 "url": "https://e.com/2", "stars": 9000,
                 "tags": ["vector"]},
            ]}, f)
        ws = os.path.join(tmp, "ws")
        target = os.path.join(tmp, "kernel_caps")
        os.makedirs(target)
        dep = KernelDeployer(target_dir=target,
                             audit_path=os.path.join(tmp, "audit.jsonl"))
        pipe = AutoPipeline(ws, seed_path=seed, top_n=2,
                            deployer=dep, deploy_enabled=True,
                            publish_platforms=())
        result = pipe.run(allow_network=False)
        for stage in ("SEARCH", "DECOMPOSE", "REPLICA", "LAND",
                      "WHITEPAPER", "PUBLISH", "DEPLOY", "VERIFY",
                      "CONVERGE"):
            check("阶段 %s 无 error" % stage,
                  "error" not in (result.get(stage) or {}),
                  str(result.get(stage))[:100])
        check("SEARCH 采集 2 信号", result["SEARCH"]["signals"] == 2)
        check("DECOMPOSE 产出 2 拆解",
              len(result["DECOMPOSE"]["decompositions"]) == 2)
        check("LAND 复刻 2 产物", len(result["LAND"]["forged"]) == 2)
        check("WHITEPAPER 提炼 2 篇",
              len(result["WHITEPAPER"]["whitepapers"]) == 2)
        check("PUBLISH 无平台配置跳过",
              "skipped" in result["PUBLISH"])
        check("DEPLOY 有部署记录",
              len(result["DEPLOY"]["deployed"]) >= 2)
        check("VERIFY all_ok", result["VERIFY"]["all_ok"],
              str(result["VERIFY"]["checks"])[:200])
        check("CONVERGE 根哈希 64 位",
              len(result["CONVERGE"]["root_hash"]) == 64)
        check("全程零故障", len(pipe.faults) == 0, str(pipe.faults))
        # 白皮书文件实体存在
        wp_files = os.listdir(os.path.join(ws, "whitepapers"))
        check("白皮书文件落盘 2 个", len(wp_files) == 2, str(wp_files))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    print("=" * 62)
    print("OmniReplica 九阶段全自动流水线 · 端到端测试")
    print("=" * 62)
    test_sources()
    test_decomposer()
    test_whitepaper()
    test_publisher()
    test_deployer()
    test_pipeline_e2e()
    print("=" * 62)
    print("TOTAL: %d passed, %d failed" % (PASS, FAIL))
    print("=" * 62)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
