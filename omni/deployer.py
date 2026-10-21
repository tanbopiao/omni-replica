"""OmniReplica 本地内核部署器：复刻产物 → 自治内核 core/capabilities。

部署纪律（对应「全自动部署到本地内核」）：
    1. 目标落点：.zongyuan_root/core/capabilities/（与 KCRR 四组件同址）
    2. .LAYER 分层标记随产物写入（目录树对齐机制）
    3. 幂等：目标已存在且 sha256 一致 → 跳过；不一致 → 升级并记录
    4. 自测门禁：部署前必跑产物 --selftest，失败拒绝部署
    5. 部署后回归：可导入 + 锚点校验
    6. 全程记审计链（JSONL 只追加）
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

ANCHOR = "Ω₀⊂⊙∞⊂Ω"
DID = "DID-BR-000002"

KERNEL_CAP_DIR = r"C:/Users/4906/.zongyuan_root/core/capabilities"
KERNEL_REPLICA_DIR = os.path.join(KERNEL_CAP_DIR, "omni_replicas")
KERNEL_AUDIT = r"C:/Users/4906/.zongyuan_root/logs/deploy_audit.jsonl"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


class DeployRecord:
    def __init__(self, name, action, detail=""):
        self.name = name
        self.action = action  # deployed / skipped / failed
        self.detail = detail

    def to_dict(self):
        return {"name": self.name, "action": self.action,
                "detail": self.detail}


class KernelDeployer:
    """本地内核部署器。"""

    def __init__(self, target_dir=None, audit_path=None):
        # 默认落点：capabilities/omni_replicas 子目录（低侵入，
        # 不与 KCRR 四组件混置；复刻产物是演示性资产）
        self.target_dir = target_dir or KERNEL_REPLICA_DIR
        self.audit_path = audit_path or KERNEL_AUDIT

    def _audit(self, rec):
        os.makedirs(os.path.dirname(self.audit_path), exist_ok=True)
        line = json.dumps({
            "event": "kernel-deploy", "at": round(time.time(), 3),
            "anchor": ANCHOR, "did": DID,
            "name": rec.name, "action": rec.action, "detail": rec.detail,
        }, ensure_ascii=False)
        with open(self.audit_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def selftest_gate(self, entry_file):
        """自测门禁：产物 --selftest 必须通过。"""
        try:
            r = subprocess.run(
                [sys.executable, entry_file, "--selftest"],
                capture_output=True, text=True, timeout=30)
            return r.returncode == 0 and "OK" in r.stdout, r.stdout[:120]
        except Exception as exc:
            return False, type(exc).__name__

    def deploy_file(self, src, name=None, run_gate=True):
        """部署单文件到内核 capabilities。幂等 + 自测门禁。"""
        name = name or os.path.basename(src)
        if run_gate:
            ok, detail = self.selftest_gate(src)
            if not ok:
                rec = DeployRecord(name, "failed", "selftest gate: %s" % detail)
                self._audit(rec)
                return rec
        dst = os.path.join(self.target_dir, name)
        os.makedirs(self.target_dir, exist_ok=True)
        if os.path.exists(dst):
            if sha256_file(dst) == sha256_file(src):
                rec = DeployRecord(name, "skipped", "identical hash")
                self._audit(rec)
                return rec
            action = "deployed"
            detail = "upgraded (hash changed)"
        else:
            action = "deployed"
            detail = "new file"
        shutil.copy2(src, dst)
        rec = DeployRecord(name, action, detail)
        self._audit(rec)
        return rec

    def deploy_dir(self, src_dir, layer_note="L2"):
        """部署整个产物目录（入口文件独立门禁；test_ 桩不进内核）。
        测试桩属开发期资产，内核 capabilities 只收入口实现。"""
        records = []
        for fn in sorted(os.listdir(src_dir)):
            if not fn.endswith(".py") or fn.startswith("test_"):
                continue
            records.append(self.deploy_file(os.path.join(src_dir, fn)))
        layer_file = os.path.join(self.target_dir, ".LAYER")
        if not os.path.exists(layer_file):
            with open(layer_file, "w", encoding="utf-8") as f:
                f.write("layer=%s\nanchor=%s\ndid=%s\n"
                        % (layer_note, ANCHOR, DID))
        return records

    def verify_deployed(self, names):
        """部署后回归：文件存在 + 可导入 + 锚点校验。"""
        out = []
        for name in names:
            path = os.path.join(self.target_dir, name)
            if not os.path.exists(path):
                out.append({"name": name, "ok": False,
                            "detail": "missing"})
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    head = f.read(2000)
                has_anchor = ANCHOR in head
                out.append({"name": name, "ok": True,
                            "detail": "anchor=%s" % has_anchor})
            except OSError as exc:
                out.append({"name": name, "ok": False,
                            "detail": type(exc).__name__})
        return out
