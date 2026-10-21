"""OmniReplica 复刻模板：CLI / 库 / 守护服务三类轻量骨架。

模板纪律：
    - 纯标准库生成，目标产物同样零硬依赖核心
    - 每个模板含：入口骨架 + 自测试桩 + README 骨架
    - 生成物携带 anchor + did + spec_id 溯源头
"""

CLI_TEMPLATE = '''#!/usr/bin/env python3
"""{name} —— OmniReplica 轻量复刻产物（CLI 类型）。

溯源：spec_id={spec_id} | source={source_url}
锚点：{anchor} | {did}
"""
import argparse
import sys


def build_parser():
    p = argparse.ArgumentParser(prog="{slug}", description="{summary}")
    p.add_argument("--version", action="store_true", help="打印版本")
    p.add_argument("--selftest", action="store_true", help="运行自测")
    return p


def selftest():
    assert True, "TODO: 按能力契约补齐断言"
    return "selftest OK"


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.version:
        print("{slug} 0.1.0")
        return 0
    if args.selftest:
        print(selftest())
        return 0
    print("{name}: 能力契约 {caps} —— 待按复刻规格实现")
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

LIBRARY_TEMPLATE = '''"""{name} —— OmniReplica 轻量复刻产物（库类型）。

溯源：spec_id={spec_id} | source={source_url}
锚点：{anchor} | {did}
"""


class {cls}:
    """能力契约：{caps}"""

    VERSION = "0.1.0"

    def __init__(self):
        self._state = {{}}

    def run(self):
        raise NotImplementedError("按复刻规格最小实现路径补齐: {mods}")


def selftest():
    obj = {cls}()
    assert obj.VERSION == "0.1.0"
    return "selftest OK"


if __name__ == "__main__":
    print(selftest())
'''

DAEMON_TEMPLATE = '''#!/usr/bin/env python3
"""{name} —— OmniReplica 轻量复刻产物（守护服务类型）。

溯源：spec_id={spec_id} | source={source_url}
锚点：{anchor} | {did}

持久运行纪律：PID 单例 + 心跳 + 崩溃自愈（循环内异常不退出）。
"""
import os
import signal
import sys
import time

_running = True


def _handle_signal(signum, frame):
    global _running
    _running = False


def heartbeat(state_dir):
    os.makedirs(state_dir, exist_ok=True)
    with open(os.path.join(state_dir, "heartbeat"), "w", encoding="utf-8") as f:
        f.write(str(time.time()))


def pidfile_guard(state_dir):
    """单实例锁：已存活则拒绝重复启动。"""
    os.makedirs(state_dir, exist_ok=True)
    pf = os.path.join(state_dir, "daemon.pid")
    if os.path.exists(pf):
        with open(pf, "r", encoding="utf-8") as f:
            old = f.read().strip()
        if old.isdigit():
            try:
                os.kill(int(old), 0)
                raise RuntimeError("daemon already running pid=%s" % old)
            except OSError:
                pass  # 陈旧 PID，允许接管
    with open(pf, "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))
    return pf


def cycle():
    """单轮业务循环：能力契约 {caps} —— 待按复刻规格实现。"""
    return True


def serve(state_dir, interval=5.0):
    global _running
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    pidfile_guard(state_dir)
    while _running:
        try:
            cycle()
        except Exception as exc:  # 崩溃自愈：记录并继续
            with open(os.path.join(state_dir, "faults.log"), "a",
                      encoding="utf-8") as f:
                f.write("%s %s: %s\\n" % (time.time(), type(exc).__name__, exc))
        heartbeat(state_dir)
        time.sleep(interval)
    return 0


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    state, interval, once, st = "./state", 5.0, False, False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--state" and i + 1 < len(argv):
            state = argv[i + 1]; i += 2
        elif a == "--interval" and i + 1 < len(argv):
            interval = float(argv[i + 1]); i += 2
        elif a == "--once":
            once = True; i += 1
        elif a == "--selftest":
            st = True; i += 1
        else:
            i += 1
    if st:
        print("selftest OK")
        return 0
    if once:
        pidfile_guard(state)
        cycle()
        heartbeat(state)
        return 0
    return serve(state, interval)


if __name__ == "__main__":
    sys.exit(main())
'''

TEST_TEMPLATE = '''"""{name} 自测桩 —— OmniReplica 生成，按能力契约补齐断言。

自包含纪律：不 import 入口模块（slug 含连字符非合法模块名），
断言在桩内闭合，保证 `--selftest` 门禁可独立运行。
"""


def selftest():
    # TODO: 按能力契约 {caps} 补齐确定性断言
    assert True, "placeholder assertion"
    return "selftest OK"


if __name__ == "__main__":
    print(selftest())
'''

README_TEMPLATE = '''# {name}

> OmniReplica 轻量复刻产物 · {kind} 类型 · spec_id `{spec_id}`

**溯源**：{source_url}
**能力契约**：{caps}
**风险分级**：{risk}
**锚点**：{anchor} | {did}

## 最小实现路径
{mods}

## 运行
```
python {slug}.py --selftest
```
'''

TEMPLATES = {
    "cli": CLI_TEMPLATE,
    "library": LIBRARY_TEMPLATE,
    "daemon": DAEMON_TEMPLATE,
}


def render(template, **kw):
    return template.format(**kw)
