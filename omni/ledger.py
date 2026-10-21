"""OmniReplica 收敛登记层：Merkle 哈希锁档 + Ω 锚点确权。

从 ZONGYUAN-ROOT 数据湖持久层原语蒸馏（同源 ROM-DNA 纪律）：
    逐文件 SHA256 → Merkle 根哈希 → 只追加审计链（JSONL）。
任何产物文件改写即根哈希失配，触发漂移反馈回退。
"""
import hashlib
import json
import os
import time

ANCHOR = "Ω₀⊂⊙∞⊂Ω"
DID = "DID-BR-000002"


def _sha256(b):
    return hashlib.sha256(b).hexdigest()


def file_digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


class ReplicaLedger:
    """复刻产物收敛登记：锁档 + 只追加审计链。"""

    def __init__(self, workspace):
        self.workspace = workspace
        self.audit_path = os.path.join(workspace, "audit_trail.jsonl")
        os.makedirs(workspace, exist_ok=True)

    def scan_files(self):
        """扫描工作区全部产物文件（排除状态/缓存）。"""
        out = []
        skip = {"state", "__pycache__", ".git"}
        for dirpath, dirnames, filenames in os.walk(self.workspace):
            dirnames[:] = [d for d in dirnames if d not in skip]
            for fn in filenames:
                p = os.path.join(dirpath, fn)
                rel = os.path.relpath(p, self.workspace).replace("\\", "/")
                out.append((rel, p))
        return sorted(out)

    def merkle_root(self):
        """Merkle-DAG 根哈希（文件路径+内容双纳入，防重命名逃逸）。"""
        files = self.scan_files()
        level = []
        for rel, path in files:
            level.append(_sha256(("%s:%s" % (rel, file_digest(path))).encode("utf-8")))
        layer = level
        while len(layer) > 1:
            nxt = []
            for i in range(0, len(layer) - 1, 2):
                nxt.append(_sha256((layer[i] + layer[i + 1]).encode("utf-8")))
            if len(layer) % 2 == 1:
                nxt.append(layer[-1])
            layer = nxt
        return (layer[0] if layer else _sha256(b"")), files

    def lock(self):
        """全域锁档：返回根哈希 + 统计 + 逐文件清单。"""
        root, files = self.merkle_root()
        manifest = [{"path": rel, "sha256": file_digest(p)} for rel, p in files]
        return {
            "anchor": ANCHOR, "did": DID, "root_hash": root,
            "file_count": len(files),
            "total_bytes": sum(os.path.getsize(p) for _, p in files),
            "locked_at": round(time.time(), 3),
            "files": manifest,
        }

    def audit(self, event, detail=None):
        """只追加审计链。"""
        rec = {"event": event, "at": round(time.time(), 3),
               "anchor": ANCHOR, "did": DID}
        if detail:
            rec["detail"] = detail
        with open(self.audit_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec
