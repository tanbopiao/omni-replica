"""OmniReplica CLI 入口。"""
import argparse
import json
import os
import sys

from .orchestrator import OmniOrchestrator
from .daemon import OmniDaemon
from .pipeline import AutoPipeline

_DEFAULT_SEED = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "seeds", "tech_seeds.json")


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    p = argparse.ArgumentParser(
        prog="omni",
        description="OmniReplica · 通用技术轻量复刻全能架构")
    p.add_argument("command",
                   choices=["scan", "round", "serve", "status", "lock",
                            "review", "auto", "creds"])
    p.add_argument("--workspace", default="./omni_workspace")
    p.add_argument("--seed", default=_DEFAULT_SEED)
    p.add_argument("--max-risk", default="medium",
                   choices=["low", "medium", "high"])
    p.add_argument("--interval", type=float, default=30.0)
    p.add_argument("--max-cycles", type=int, default=None)
    p.add_argument("--offline", action="store_true",
                   help="禁用网络采集，仅用离线种子")
    p.add_argument("--query", default="ai agent",
                   help="全域仓库搜索关键词")
    p.add_argument("--top-n", type=int, default=3)
    p.add_argument("--repo-name", default="omni-replica")
    p.add_argument("--publish", default="",
                   help="推送平台逗号列表：gitee,atomgit,github")
    p.add_argument("--no-deploy", action="store_true",
                   help="禁止部署到本地内核")
    args = p.parse_args(argv)

    orch = OmniOrchestrator(args.workspace, seed_path=args.seed,
                            max_risk=args.max_risk)

    if args.command == "scan":
        r = orch.run_cycle(phase="SCANNING",
                           allow_network=not args.offline)
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif args.command == "round":
        r = orch.run_round(allow_network=not args.offline)
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif args.command == "serve":
        d = OmniDaemon(args.workspace + "/state",
                       pipeline=orch.run_cycle, interval=args.interval)
        print("omni daemon pid=%s interval=%ss"
              % (__import__("os").getpid(), args.interval))
        d.serve(max_cycles=args.max_cycles)
    elif args.command == "status":
        d = OmniDaemon(args.workspace + "/state")
        print(json.dumps(d.status(), ensure_ascii=False, indent=2))
    elif args.command == "lock":
        lock = orch.ledger.lock()
        print(json.dumps({"root_hash": lock["root_hash"],
                          "file_count": lock["file_count"],
                          "total_bytes": lock["total_bytes"],
                          "anchor": lock["anchor"], "did": lock["did"]},
                         ensure_ascii=False, indent=2))
    elif args.command == "review":
        print(json.dumps(orch.review(), ensure_ascii=False, indent=2))
    elif args.command == "creds":
        from .publisher import GlobalPublisher
        print(json.dumps(GlobalPublisher.credential_status(),
                         ensure_ascii=False, indent=2))
    elif args.command == "auto":
        platforms = tuple(x.strip() for x in args.publish.split(",")
                          if x.strip())
        pipe = AutoPipeline(
            args.workspace, seed_path=args.seed, query=args.query,
            max_risk=args.max_risk, top_n=args.top_n,
            repo_name=args.repo_name,
            deploy_enabled=not args.no_deploy,
            publish_platforms=platforms)
        result = pipe.run(allow_network=not args.offline)
        print(json.dumps(result, ensure_ascii=False, indent=2,
                         default=str)[:8000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
