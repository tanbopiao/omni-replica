"""OmniReplica 吸收演示：离线单轮闭环（外网不可用亦可运行）。

演示四相流水线：SCANNING（种子降级）→ ASSESSING（规格）→
FORGING（产物）→ CONVERGING（锁档）。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from omni import OmniOrchestrator


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    orch = OmniOrchestrator(
        workspace=os.path.join(root, "omni_workspace"),
        seed_path=os.path.join(root, "seeds", "tech_seeds.json"),
        max_risk="medium")
    print("=== OmniReplica 离线单轮闭环 ===")
    result = orch.run_round(allow_network=False)
    for phase in ("SCANNING", "ASSESSING", "FORGING", "CONVERGING"):
        r = result[phase]
        if phase == "SCANNING":
            print("[SCAN]     signals=%d degraded=%d"
                  % (r["signals"], len(r["degraded"])))
        elif phase == "ASSESSING":
            print("[ASSESS]   specs=%d" % len(r["specs"]))
            for s in r["specs"]:
                print("           - %s" % s)
        elif phase == "FORGING":
            print("[FORGE]    %s" % ", ".join(r["forged"]))
        else:
            print("[CONVERGE] root_hash=%s files=%d"
                  % (r["root_hash"][:16] + "...", r["file_count"]))
    print("=== L6 复盘 ===")
    print(json.dumps(orch.review(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
