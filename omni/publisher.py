"""OmniReplica 全域仓库推送器：多平台自动建仓 + 推送。

凭据纪律（最高优先级）：
    1. 令牌仅按序探测：环境变量 → git 凭据库（~/.git-credentials）
    2. 令牌只用于「一次性 remote URL」（https://user:token@host/...），
       绝不写入仓库配置、绝不写日志、绝不落盘
    3. 每个平台独立 try：单平台失败不中断其他平台
    4. 推送前强制敏感串扫描，命中即中止该平台

平台矩阵：Gitee / AtomGit / GitHub（魔搭经分支推送，CNB 需授权域）。
"""
import json
import os
import re
import subprocess

from .sources import _token_for, _git_credentials

SECRET_PATTERNS = re.compile(
    r"ZR-CAPTURE|9407c9b3|dU9DBgqg|rn9iRxnd|8fiPwxSG|d09e3759|"
    r"ms-673547|github_pat_|ghp_[A-Za-z0-9]{20,}|-----BEGIN|"
    r"api_keys_unified|DgnMbLqZia")


class PushResult:
    def __init__(self, platform, ok, url="", detail=""):
        self.platform = platform
        self.ok = ok
        self.url = url
        self.detail = detail

    def to_dict(self):
        return {"platform": self.platform, "ok": self.ok,
                "url": self.url, "detail": self.detail}


class GlobalPublisher:
    """全域推送器。"""

    def __init__(self, repo_dir, repo_name, description=""):
        self.repo_dir = repo_dir
        self.repo_name = repo_name
        self.description = description or ("%s · OmniReplica 轻量复刻"
                                           % repo_name)

    # ---- 安全门 ----
    def scan_secrets(self):
        """递归扫描仓库敏感串。命中返回清单，否则空列表。
        自排除：本文件（模式定义处）与测试夹具不算内容泄露。"""
        self_file = os.path.abspath(__file__)
        hits = []
        for dirpath, dirnames, filenames in os.walk(self.repo_dir):
            dirnames[:] = [d for d in dirnames
                           if d not in (".git", "__pycache__", "state",
                                        "omni_workspace")]
            for fn in filenames:
                p = os.path.join(dirpath, fn)
                if os.path.abspath(p) == self_file:
                    continue
                try:
                    with open(p, "r", encoding="utf-8",
                              errors="ignore") as f:
                        content = f.read()
                except OSError:
                    continue
                for m in SECRET_PATTERNS.finditer(content):
                    hits.append("%s:%s" % (
                        os.path.relpath(p, self.repo_dir), m.group(0)[:12]))
        return hits

    # ---- 平台推送 ----
    def _git(self, args, env=None):
        e = dict(os.environ)
        e["GIT_TERMINAL_PROMPT"] = "0"
        if env:
            e.update(env)
        return subprocess.run(
            ["git"] + args, cwd=self.repo_dir, capture_output=True,
            text=True, timeout=120, env=e)

    def _push_platform(self, platform, host, user, token, path,
                       create_api=None, api_headers=None):
        """通用推送：建仓（可选）→ inline-cred URL 推送 → ls-remote 校验。"""
        remote = "https://%s:%s@%s/%s.git" % (user, token, host, path)
        if create_api:
            ok, detail = create_api()
            if not ok:
                return PushResult(platform, False, "", detail)
        r = self._git(["push", remote, "HEAD:master", "-v"])
        if r.returncode != 0:
            # master 不存在时尝试 main
            r2 = self._git(["push", remote, "HEAD:main", "-v"])
            if r2.returncode != 0:
                return PushResult(platform, False, "",
                                  (r.stderr or r.stdout)[-200:])
        v = self._git(["ls-remote", remote])
        if v.returncode != 0:
            return PushResult(platform, False, "", "verify failed")
        return PushResult(platform, True,
                          "https://%s/%s" % (host, path),
                          "pushed+verified")

    def push_gitee(self):
        token = _token_for(["GITEE_TOKEN", "OMNI_GITEE_TOKEN"], "gitee.com")
        if not token:
            return PushResult("gitee", False, "", "no credential")
        user = "huodou-cloud-intelligence-aios"
        path = "%s/%s" % (user, self.repo_name)

        def create():
            return self._create_gitee(token, user)
        return self._push_platform("gitee", "gitee.com", user, token,
                                   path, create_api=create)

    def _create_gitee(self, token, user):
        import urllib.request
        import urllib.error
        # Gitee 建仓端点为 /api/v5/user/repos（非 /repos，404）
        url = ("https://gitee.com/api/v5/user/repos?access_token=" + token)
        body = json.dumps({
            "name": self.repo_name, "description": self.description,
            "private": False, "auto_init": False,
            "has_issues": True, "has_wiki": False}).encode()
        req = urllib.request.Request(
            url, data=body,
            headers={"Authorization": "token " + token,
                     "Content-Type": "application/json"},
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return True, "created-or-exists"
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:150]
            if "already exist" in msg.lower() or "已存在" in msg:
                return True, "exists"
            return False, "create failed: %s" % msg
        except Exception as exc:
            return False, "create exc: %s" % type(exc).__name__

    def push_atomgit(self):
        token = _token_for(["ATOMGIT_TOKEN", "OMNI_ATOMGIT_TOKEN"],
                           "atomgit.com")
        if not token:
            return PushResult("atomgit", False, "", "no credential")
        user = "zongyuangen"
        path = "%s/%s" % (user, self.repo_name)

        def create():
            return self._create_atomgit(token)
        return self._push_platform("atomgit", "atomgit.com", user, token,
                                   path, create_api=create)

    def _create_atomgit(self, token):
        import urllib.request
        import urllib.error
        # AtomGit 建仓端点为 /api/v5/user/repos（非 /repos，404）
        url = ("https://atomgit.com/api/v5/user/repos?access_token=" + token)
        body = json.dumps({
            "name": self.repo_name, "description": self.description,
            "private": False}).encode()
        req = urllib.request.Request(
            url, data=body,
            headers={"Content-Type": "application/json"},
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return True, "created-or-exists"
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:150]
            if "exist" in msg.lower() or "存在" in msg:
                return True, "exists"
            return False, "create failed: %s" % msg
        except Exception as exc:
            return False, "create exc: %s" % type(exc).__name__

    def push_github(self):
        token = _token_for(["GITHUB_TOKEN", "OMNI_GITHUB_TOKEN"],
                           "github.com")
        if not token:
            return PushResult("github", False, "", "no credential")
        # 用户名探测：git config 或默认
        user = "tanbopiao"
        path = "%s/%s" % (user, self.repo_name)

        def create():
            return self._create_github(token)
        return self._push_platform("github", "github.com", user, token,
                                   path, create_api=create)

    def _create_github(self, token):
        import urllib.request
        import urllib.error
        url = "https://api.github.com/user/repos"
        body = json.dumps({
            "name": self.repo_name, "description": self.description,
            "private": False, "auto_init": False}).encode()
        req = urllib.request.Request(
            url, data=body,
            headers={"Authorization": "Bearer " + token,
                     "Accept": "application/vnd.github+json",
                     "Content-Type": "application/json"},
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return True, "created-or-exists"
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:150]
            if "already exist" in msg.lower():
                return True, "exists"
            return False, "create failed: %s" % msg
        except Exception as exc:
            return False, "create exc: %s" % type(exc).__name__

    def push_all(self, platforms=("gitee", "atomgit", "github")):
        """全平台推送。先过安全门。"""
        hits = self.scan_secrets()
        if hits:
            return [PushResult("security", False, "",
                               "secrets detected: %s" % ",".join(hits[:3]))]
        results = []
        for p in platforms:
            try:
                if p == "gitee":
                    results.append(self.push_gitee())
                elif p == "atomgit":
                    results.append(self.push_atomgit())
                elif p == "github":
                    results.append(self.push_github())
            except Exception as exc:
                results.append(PushResult(p, False, "",
                                          type(exc).__name__))
        return results

    @staticmethod
    def credential_status():
        """凭据可用性体检（不回显令牌，仅报有无）。"""
        out = {}
        for name, host in (("gitee", "gitee.com"),
                           ("atomgit", "atomgit.com"),
                           ("github", "github.com")):
            tok = _token_for([name.upper() + "_TOKEN"], host)
            out[name] = "available" if tok else "missing"
        return out
