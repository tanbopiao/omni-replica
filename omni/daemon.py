"""OmniReplica 持久运行守护：单实例 + 心跳 + 崩溃自愈 + 状态快照。

持久运行纪律（对应 L1 稳态防护层）：
    1. PID 单实例锁：已存活则拒绝重复启动；陈旧 PID 自动接管
    2. 心跳落盘：每轮循环写入 heartbeat 时间戳
    3. 崩溃自愈：单轮异常记录 faults.log 后继续，绝不静默退出
    4. 状态快照：原子写（tmp + rename）state.json，崩溃后可恢复
    5. 优雅退出：SIGTERM/SIGINT 置停机标志，当前轮完成后退出
"""
import json
import os
import signal
import time

ANCHOR = "Ω₀⊂⊙∞⊂Ω"
DID = "DID-BR-000002"

STATES = ("IDLE", "SCANNING", "ASSESSING", "FORGING", "CONVERGING", "STOPPED")


class OmniDaemon:
    """持久运行守护。pipeline 由外部注入（解耦，可插拔）。"""

    def __init__(self, state_dir, pipeline=None, interval=30.0):
        self.state_dir = state_dir
        self.pipeline = pipeline  # callable(daemon) -> dict，单轮闭环
        self.interval = interval
        self.state = "IDLE"
        self.cycles = 0
        self.faults = 0
        self._running = False
        self.pidfile = os.path.join(state_dir, "omni.pid")
        self.heartbeat_file = os.path.join(state_dir, "heartbeat")
        self.state_file = os.path.join(state_dir, "state.json")
        self.faults_file = os.path.join(state_dir, "faults.log")
        os.makedirs(state_dir, exist_ok=True)

    # ---- 单实例锁 ----
    def acquire(self):
        if os.path.exists(self.pidfile):
            with open(self.pidfile, "r", encoding="utf-8") as f:
                old = f.read().strip()
            if old.isdigit():
                try:
                    os.kill(int(old), 0)
                    raise RuntimeError("omni daemon already running pid=%s" % old)
                except OSError:
                    pass  # 陈旧 PID，接管
        with open(self.pidfile, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
        return True

    def release(self):
        """释放单实例锁。删除失败不冒泡（Windows 句柄占用偶发；
        进程退出后 os.kill 探测自然失败，下轮 acquire 自动接管）。"""
        if not os.path.exists(self.pidfile):
            return
        try:
            with open(self.pidfile, "r", encoding="utf-8") as f:
                if f.read().strip() == str(os.getpid()):
                    try:
                        os.remove(self.pidfile)
                    except OSError:
                        pass
        except OSError:
            pass

    # ---- 心跳 / 快照 ----
    def heartbeat(self):
        with open(self.heartbeat_file, "w", encoding="utf-8") as f:
            f.write(str(time.time()))

    def snapshot(self, extra=None):
        data = {
            "state": self.state, "cycles": self.cycles, "faults": self.faults,
            "pid": os.getpid(), "updated_at": round(time.time(), 3),
            "anchor": ANCHOR, "did": DID,
        }
        if extra:
            data.update(extra)
        tmp = self.state_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, self.state_file)  # 原子写

    def record_fault(self, exc):
        self.faults += 1
        with open(self.faults_file, "a", encoding="utf-8") as f:
            f.write("%s cycle=%d %s: %s\n"
                    % (round(time.time(), 3), self.cycles,
                       type(exc).__name__, exc))

    # ---- 主循环 ----
    def _handle_signal(self, signum, frame):
        self._running = False

    def run_once(self):
        """单轮闭环（供测试与 CLI 直接调用）。"""
        if self.pipeline is None:
            raise RuntimeError("no pipeline injected")
        result = {}
        for phase in ("SCANNING", "ASSESSING", "FORGING", "CONVERGING"):
            self.state = phase
            self.snapshot({"phase": phase})
            try:
                result[phase] = self.pipeline(self, phase)
            except Exception as exc:
                self.record_fault(exc)
                result[phase] = {"error": type(exc).__name__}
        self.cycles += 1
        self.state = "IDLE"
        self.heartbeat()
        self.snapshot(result)
        return result

    def serve(self, max_cycles=None):
        self.acquire()
        signal.signal(signal.SIGTERM, self._handle_signal)
        signal.signal(signal.SIGINT, self._handle_signal)
        self._running = True
        try:
            while self._running:
                if max_cycles is not None and self.cycles >= max_cycles:
                    break
                try:
                    self.run_once()
                except Exception as exc:  # 顶层自愈：永不静默退出
                    self.record_fault(exc)
                time.sleep(self.interval)
        finally:
            self.state = "STOPPED"
            self.snapshot()
            self.release()
        return self.cycles

    def status(self):
        if not os.path.exists(self.state_file):
            return {"state": "NEVER_RUN", "cycles": 0}
        with open(self.state_file, "r", encoding="utf-8") as f:
            return json.load(f)
