"""OmniReplica 全域仓库搜索器：多平台最新技术采集。

平台矩阵（凭据纪律：绝不写死令牌，仅按序探测）：
    环境变量   → GITHUB_TOKEN / GITEE_TOKEN / ATOMGIT_TOKEN
    git 凭据库 → ~/.git-credentials（store helper，含 atomgit/gitee/cnb）
    匿名模式   → 无凭据亦可搜（限流更低），全部失败自动降级种子

输出统一为 radar.TechSignal，与既有雷达流水线无缝衔接。
"""
import json
import os
import re
import time
import urllib.parse
import urllib.request
import urllib.error

from .radar import TechSignal, _norm_url, _now

_TIMEOUT = 10


def _http_get(url, headers=None, timeout=_TIMEOUT):
    h = {"User-Agent": "omni-replica/1.0"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def _git_credentials():
    """读取 git store 凭据（只读，不解析回显）。返回 {host: (user, token)}。"""
    path = os.path.expanduser("~/.git-credentials")
    out = {}
    if not os.path.exists(path):
        return out
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or "://" not in line:
                    continue
                rest = line.split("://", 1)[1]
                if "@" not in rest:
                    continue
                cred, host = rest.rsplit("@", 1)
                if ":" in cred:
                    user, token = cred.split(":", 1)
                    out[host.strip()] = (user.strip(), token.strip())
    except OSError:
        pass
    return out


def _token_for(env_names, host):
    """凭据探测序：环境变量优先，git 凭据库兜底。绝不打印令牌。"""
    for name in env_names:
        v = os.environ.get(name)
        if v:
            return v
    creds = _git_credentials()
    if host in creds:
        return creds[host][1]
    return None


class RepoSearchSource:
    """全域仓库搜索源基类。"""

    name = "base"
    host = ""

    def __init__(self, query="ai agent", max_items=10, sort="updated"):
        self.query = query
        self.max_items = max_items
        self.sort = sort

    def fetch(self):
        raise NotImplementedError

    def _to_signals(self, items):
        out = []
        for it in items:
            out.append(TechSignal(
                title=it.get("title", ""),
                url=it.get("url", ""),
                source=self.name,
                summary=it.get("summary", ""),
                stars=it.get("stars", 0),
                language=it.get("language", ""),
                tags=it.get("tags", [])))
        return out


class GitHubSearchSource(RepoSearchSource):
    """GitHub Search API（匿名亦可，限流 10/min）。"""

    name = "github-search"
    host = "github.com"

    def fetch(self):
        token = _token_for(["GITHUB_TOKEN", "OMNI_GITHUB_TOKEN"], self.host)
        headers = {"Accept": "application/vnd.github+json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        q = urllib.parse.quote("%s sort:updated" % self.query)
        url = ("https://api.github.com/search/repositories?q=%s"
               "&sort=updated&order=desc&per_page=%d"
               % (q, self.max_items))
        data = json.loads(_http_get(url, headers=headers, timeout=15))
        items = []
        for repo in data.get("items", []):
            items.append({
                "title": repo.get("full_name", ""),
                "url": repo.get("html_url", ""),
                "summary": (repo.get("description") or "")[:400],
                "stars": repo.get("stargazers_count", 0),
                "language": repo.get("language") or "",
                "tags": repo.get("topics", [])[:6],
            })
        return self._to_signals(items)


class GiteeSearchSource(RepoSearchSource):
    """Gitee Search API v5。"""

    name = "gitee-search"
    host = "gitee.com"

    def fetch(self):
        token = _token_for(["GITEE_TOKEN", "OMNI_GITEE_TOKEN"], self.host)
        q = urllib.parse.quote(self.query)
        url = ("https://gitee.com/api/v5/search/repositories?q=%s"
               "&per_page=%d" % (q, self.max_items))
        headers = {}
        if token:
            headers["Authorization"] = "token " + token
        data = json.loads(_http_get(url, headers=headers))
        items = []
        for repo in data if isinstance(data, list) else []:
            items.append({
                "title": repo.get("full_name", ""),
                "url": repo.get("html_url", ""),
                "summary": (repo.get("description") or "")[:400],
                "stars": repo.get("stargazers_count", 0),
                "language": repo.get("language") or "",
                "tags": [],
            })
        return self._to_signals(items)


class AtomGitSearchSource(RepoSearchSource):
    """AtomGit Search API v5（query access_token 方案）。"""

    name = "atomgit-search"
    host = "atomgit.com"

    def fetch(self):
        token = _token_for(["ATOMGIT_TOKEN", "OMNI_ATOMGIT_TOKEN"], self.host)
        q = urllib.parse.quote(self.query)
        url = ("https://atomgit.com/api/v5/search/repositories?q=%s"
               "&per_page=%d" % (q, self.max_items))
        if token:
            url += "&access_token=" + token
        data = json.loads(_http_get(url))
        items = []
        for repo in data if isinstance(data, list) else []:
            items.append({
                "title": repo.get("path_with_namespace",
                                  repo.get("full_name", "")),
                "url": repo.get("html_url", ""),
                "summary": (repo.get("description") or "")[:400],
                "stars": repo.get("stargazers_count", 0),
                "language": repo.get("language") or "",
                "tags": [],
            })
        return self._to_signals(items)


class ModelScopeSearchSource(RepoSearchSource):
    """魔搭 ModelScope 模型库搜索（REST 经代理常 502，失败即降级）。"""

    name = "modelscope-search"
    host = "modelscope.cn"

    def fetch(self):
        token = _token_for(["MODELSCOPE_TOKEN", "OMNI_MODELSCOPE_TOKEN"],
                           self.host)
        q = urllib.parse.quote(self.query)
        url = ("https://api.modelscope.cn/api/v1/models?PageSize=%d"
               "&Name=%s" % (self.max_items, q))
        headers = {}
        if token:
            headers["Authorization"] = "Bearer " + token
        data = json.loads(_http_get(url, headers=headers, timeout=12))
        items = []
        models = (data.get("Data") or {}).get("Models") or []
        for m in models:
            path = "%s/%s" % (m.get("Path", ""), m.get("Name", ""))
            items.append({
                "title": path,
                "url": "https://modelscope.cn/models/" + path,
                "summary": (m.get("ChineseName") or "")[:200],
                "stars": m.get("Stars", 0) or 0,
                "language": "",
                "tags": ["model"],
            })
        return self._to_signals(items)


class GlobalRepoRadar:
    """全域仓库雷达：跨平台聚合搜索 → 跨平台去重 → 评分。"""

    def __init__(self, sources=None, seed_path=None):
        self.sources = list(sources) if sources is not None else [
            GitHubSearchSource(), GiteeSearchSource(),
            AtomGitSearchSource(), ModelScopeSearchSource()]
        self.seed_path = seed_path
        self.degraded = []
        self._seen_urls = set()
        self._seen_titles = set()

    def search(self, allow_network=True):
        signals = []
        for src in self.sources:
            if not allow_network:
                continue
            try:
                signals.extend(src.fetch())
            except Exception as exc:
                self.degraded.append({
                    "source": src.name, "error": type(exc).__name__,
                    "at": _now()})
        if self.seed_path and (self.degraded or not signals):
            try:
                from .radar import SeedSource
                signals.extend(SeedSource(self.seed_path).fetch())
            except Exception as exc:
                self.degraded.append({"source": "seed",
                                      "error": type(exc).__name__,
                                      "at": _now()})
        return self._dedupe(signals)

    def _dedupe(self, signals):
        out = []
        for sig in signals:
            nu = _norm_url(sig.url)
            tf = re.sub(r"[^a-z0-9]+", "", sig.title.lower())[:80]
            if not sig.title or not nu:
                continue
            if nu in self._seen_urls or tf in self._seen_titles:
                continue
            self._seen_urls.add(nu)
            self._seen_titles.add(tf)
            from .radar import score_signal
            score_signal(sig)
            out.append(sig)
        out.sort(key=lambda s: s.score, reverse=True)
        return out
