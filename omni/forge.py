"""OmniReplica 轻量工厂：复刻规格 → 可运行实现。

工厂纪律：
    - 只生成轻量骨架（脚手架），不搬运上游源码（版权与体量边界）
    - 每个产物必带：入口 + 自测桩 + README + 溯源头（spec_id/source）
    - 生成即写产物清单（manifest），供收敛登记层锁档
    - blocked 规格（高风险未放行）一律拒绝生成，不静默跳过
"""
import json
import os
import re
import time

from .templates import TEMPLATES, TEST_TEMPLATE, README_TEMPLATE

ANCHOR = "Ω₀⊂⊙∞⊂Ω"
DID = "DID-BR-000002"


def _slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return s[:48] or "unnamed-replica"


def _cls(name):
    parts = re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).split()
    return "".join(p.capitalize() for p in parts) or "Replica"


class ReplicaForge:
    """轻量复刻工厂。"""

    def __init__(self, workspace):
        self.workspace = workspace
        os.makedirs(workspace, exist_ok=True)
        self.manifest_path = os.path.join(workspace, "MANIFEST.json")
        self.manifest = self._load_manifest()

    def _load_manifest(self):
        if os.path.exists(self.manifest_path):
            with open(self.manifest_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {"replicas": [], "anchor": ANCHOR, "did": DID}

    def _save_manifest(self):
        with open(self.manifest_path, "w", encoding="utf-8") as f:
            json.dump(self.manifest, f, ensure_ascii=False, indent=2)

    def forge(self, spec):
        """规格 → 产物目录。返回产物描述；blocked 规格抛错。"""
        if getattr(spec, "blocked", False):
            raise PermissionError(
                "spec %s 风险分级 %s 未放行，拒绝生成" % (spec.spec_id, spec.risk))
        slug = _slug(spec.name)
        out_dir = os.path.join(self.workspace, slug)
        os.makedirs(out_dir, exist_ok=True)
        kw = {
            "name": spec.name, "slug": slug, "cls": _cls(spec.name),
            "spec_id": spec.spec_id, "kind": spec.kind,
            "source_url": spec.source_signal.get("url", ""),
            "summary": spec.source_signal.get("summary", "")[:120] or spec.name,
            "caps": ", ".join(spec.capabilities),
            "mods": ", ".join(spec.min_impl_path),
            "risk": spec.risk, "anchor": ANCHOR, "did": DID,
        }
        entry_file = os.path.join(out_dir, "%s.py" % slug)
        with open(entry_file, "w", encoding="utf-8") as f:
            f.write(TEMPLATES[spec.kind].format(**kw))
        test_file = os.path.join(out_dir, "test_%s.py" % slug)
        with open(test_file, "w", encoding="utf-8") as f:
            f.write(TEST_TEMPLATE.format(**kw))
        readme_file = os.path.join(out_dir, "README.md")
        with open(readme_file, "w", encoding="utf-8") as f:
            f.write(README_TEMPLATE.format(**kw))
        record = {
            "slug": slug, "spec_id": spec.spec_id, "kind": spec.kind,
            "capabilities": spec.capabilities, "risk": spec.risk,
            "files": ["%s.py" % slug, "test_%s.py" % slug, "README.md"],
            "forged_at": round(time.time(), 3),
            "anchor": ANCHOR, "did": DID,
        }
        self.manifest["replicas"].append(record)
        self._save_manifest()
        return record

    def list_replicas(self):
        return list(self.manifest["replicas"])
