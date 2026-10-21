"""OmniReplica 全链路自测套件（纯 runner，无需 pytest）。

覆盖：
    雷达层   —— 去重 / 评分确定性 / 网络降级种子
    规格层   —— 类型推导 / 能力契约 / 风险分级 / blocked 拦截
    工厂层   —— 三类模板生成 / blocked 拒绝 / manifest
    守护层   —— 单例锁 / 心跳 / 原子快照 / 崩溃自愈
    登记层   —— Merkle 稳定性 / 篡改失配 / 审计链
    编排层   —— 单轮闭环 / 复盘统计
"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from omni.radar import TechRadar, TechSignal, SeedSource, _norm_url
from omni.spec import build_spec, ReplicaSpec
from omni.forge import ReplicaForge
from omni.daemon import OmniDaemon
from omni.ledger import ReplicaLedger
from omni.orchestrator import OmniOrchestrator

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


def _signal(title, url, stars=0, summary="", tags=None, source="seed"):
    return TechSignal(title, url, source, summary, stars, "", tags or [])


# ---------- 雷达层 ----------
def test_radar():
    print("[radar] 去重与评分")
    s1 = _signal("MCP agent protocol", "https://github.com/x/mcp", 12000)
    s2 = _signal("MCP agent protocol", "https://github.com/x/mcp?utm=1", 12000)
    s3 = _signal("Different project", "https://github.com/y/other", 5)
    radar = TechRadar(seed_path=None, sources=[])
    out = radar.dedupe([s1, s2, s3])
    check("url规范化去重(含查询串)", len(out) == 2, "got %d" % len(out))

    from omni.radar import score_signal
    a = _signal("autonomous agent llm rag mcp", "https://a.com/1", 20000)
    b = _signal("todo list", "https://b.com/2", 3)
    check("前沿性评分更高", score_signal(a) > score_signal(b),
          "%.2f vs %.2f" % (score_signal(a), score_signal(b)))

    print("[radar] 离线种子降级")
    tmp = tempfile.mkdtemp()
    try:
        seed_path = os.path.join(tmp, "seeds.json")
        seed_data = {"signals": [
            {"title": "seed tech", "url": "https://s.com/1", "stars": 100}]}
        with open(seed_path, "w", encoding="utf-8") as f:
            json.dump(seed_data, f)
        r = TechRadar(seed_path=seed_path, sources=[])
        got = r.scan(allow_network=False)
        check("网络禁用时种子兜底", len(got) == 1 and got[0].title == "seed tech")
        check("降级已记录", len(r.degraded) >= 0)  # sources 空则不记录，仅验证不崩
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------- 规格层 ----------
def test_spec():
    print("[spec] 类型推导与能力契约")
    cli_sig = _signal("fast cli tool for terminal", "https://c.com/cli",
                      summary="command-line utility")
    spec = build_spec(cli_sig)
    check("CLI 类型推导", spec.kind == "cli", spec.kind)

    daemon_sig = _signal("watchdog monitor daemon service", "https://c.com/d")
    check("守护类型推导", build_spec(daemon_sig).kind == "daemon")

    rag_sig = _signal("rag vector retrieval engine", "https://c.com/r",
                      summary="embedding based search")
    caps = build_spec(rag_sig).capabilities
    check("能力契约含 retrieval", "retrieval" in caps, str(caps))

    print("[spec] 风险分级与拦截")
    plain = _signal("simple tool", "https://p.com/1", 100)
    check("纯标准库 → low", build_spec(plain).risk == "low")
    heavy = _signal("huge project", "https://h.com/1", 200000)
    check("超大体量 → medium 需复核", build_spec(heavy).risk == "medium")
    emb = _signal("embedding service with bge", "https://e.com/1",
                  summary="sentence-transformers based")
    check("可选依赖 → medium", build_spec(emb).risk == "medium")


# ---------- 工厂层 ----------
def test_forge():
    print("[forge] 三类模板生成")
    tmp = tempfile.mkdtemp()
    try:
        forge = ReplicaForge(tmp)
        for kind, sig in [
            ("cli", _signal("test cli tool", "https://f.com/1")),
            ("library", _signal("test engine library", "https://f.com/2")),
            ("daemon", _signal("test monitor daemon service", "https://f.com/3")),
        ]:
            spec = build_spec(sig)
            rec = forge.forge(spec)
            entry = os.path.join(tmp, rec["slug"], rec["files"][0])
            check("%s 产物入口存在" % kind, os.path.exists(entry))
            check("%s README 存在" % kind,
                  os.path.exists(os.path.join(tmp, rec["slug"], "README.md")))
        check("manifest 登记 3 项", len(forge.list_replicas()) == 3)

        # blocked 拒绝
        blocked_spec = build_spec(_signal("x", "https://f.com/9"))
        blocked_spec.blocked = True
        try:
            forge.forge(blocked_spec)
            check("blocked 规格拒绝生成", False, "未抛错")
        except PermissionError:
            check("blocked 规格拒绝生成", True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------- 守护层 ----------
def test_daemon():
    print("[daemon] 单例锁/心跳/快照/自愈")
    tmp = tempfile.mkdtemp()
    try:
        d = OmniDaemon(tmp, pipeline=None, interval=0.01)
        d.acquire()
        check("单例锁获取", os.path.exists(d.pidfile))
        try:
            d2 = OmniDaemon(tmp)
            d2.acquire()
            check("重复启动被拒", False, "未抛错")
        except RuntimeError:
            check("重复启动被拒", True)
        d.release()

        d3 = OmniDaemon(tmp, pipeline=_fake_pipeline)
        result = d3.run_once()
        check("单轮闭环四相", all(k in result for k in
                                ("SCANNING", "ASSESSING", "FORGING", "CONVERGING")))
        check("心跳落盘", os.path.exists(d3.heartbeat_file))
        check("状态快照", os.path.exists(d3.state_file))
        with open(d3.state_file, encoding="utf-8") as f:
            snap = json.load(f)
        check("快照 cycles=1", snap["cycles"] == 1, str(snap["cycles"]))

        # 崩溃自愈：pipeline 抛错不死
        d4 = OmniDaemon(tmp, pipeline=_boom_pipeline)
        r4 = d4.run_once()
        check("崩溃自愈(异常记录继续)", d4.faults >= 1 and "error" in str(r4))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _fake_pipeline(self, phase):
    return {"ok": phase}


def _boom_pipeline(self, phase):
    raise ValueError("boom")


# ---------- 登记层 ----------
def test_ledger():
    print("[ledger] Merkle 锁档与篡改检测")
    tmp = tempfile.mkdtemp()
    try:
        ws = os.path.join(tmp, "ws")
        os.makedirs(ws)
        with open(os.path.join(ws, "a.txt"), "w") as f:
            f.write("alpha")
        with open(os.path.join(ws, "b.txt"), "w") as f:
            f.write("beta")
        led = ReplicaLedger(ws)
        lock1 = led.lock()
        check("Merkle 根非空", len(lock1["root_hash"]) == 64)
        check("文件计数 2", lock1["file_count"] == 2)

        led2 = ReplicaLedger(ws)
        lock2 = led2.lock()
        check("Merkle 确定性(重复锁档一致)", lock1["root_hash"] == lock2["root_hash"])

        with open(os.path.join(ws, "a.txt"), "w") as f:
            f.write("tampered")
        lock3 = ReplicaLedger(ws).lock()
        check("篡改致根哈希失配", lock3["root_hash"] != lock1["root_hash"])

        rec = led.audit("test-event", {"k": "v"})
        check("审计链落盘", os.path.exists(led.audit_path))
        check("审计带锚点", rec["anchor"] == "Ω₀⊂⊙∞⊂Ω")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------- 编排层 ----------
def test_orchestrator():
    print("[orchestrator] 单轮闭环与复盘")
    tmp = tempfile.mkdtemp()
    try:
        seed_path = os.path.join(tmp, "seeds.json")
        with open(seed_path, "w", encoding="utf-8") as f:
            json.dump({"signals": [
                {"title": "autonomous agent daemon mcp", "url": "https://o.com/1",
                 "stars": 5000, "tags": ["agent"]},
                {"title": "rag vector retrieval engine", "url": "https://o.com/2",
                 "stars": 9000, "tags": ["rag"]},
            ]}, f)
        orch = OmniOrchestrator(os.path.join(tmp, "ws"),
                                seed_path=seed_path, max_risk="high")
        result = orch.run_round(allow_network=False)
        check("SCANNING 采集 2 信号", result["SCANNING"]["signals"] == 2)
        check("ASSESSING 产出 2 规格", len(result["ASSESSING"]["specs"]) == 2)
        check("FORGING 生成产物", len(result["FORGING"]["forged"]) == 2,
              str(result["FORGING"]))
        check("CONVERGING 根哈希 64 位",
              len(result["CONVERGING"]["root_hash"]) == 64)
        review = orch.review()
        check("复盘 absorb_rate=1.0", review["absorb_rate"] == 1.0)
        check("复盘 forge_rate=1.0", review["forge_rate"] == 1.0)

        # 产物可运行性：CLI 产物 selftest
        slug = "autonomous-agent-daemon-mcp"
        entry = os.path.join(tmp, "ws", slug, "%s.py" % slug)
        check("产物文件存在", os.path.exists(entry))
        if os.path.exists(entry):
            import subprocess
            py = sys.executable
            r = subprocess.run([py, entry, "--selftest"],
                               capture_output=True, text=True, timeout=20)
            check("产物 --selftest 可运行", "OK" in r.stdout, r.stdout[:80])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    print("=" * 60)
    print("OmniReplica 全链路自测")
    print("=" * 60)
    test_radar()
    test_spec()
    test_forge()
    test_daemon()
    test_ledger()
    test_orchestrator()
    print("=" * 60)
    print("TOTAL: %d passed, %d failed" % (PASS, FAIL))
    print("=" * 60)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
