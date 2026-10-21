"""OmniReplica 技术雷达：多源前沿技术采集、去重、评分、排序。

多源策略（轻量工程化）：
    - SeedSource        离线种子清单（零依赖保底，任何环境可运行）
    - HackerNewsSource  HN Firebase 公开 JSON API
    - GitHubTrendingSource  GitHub Trending 页面解析
    - ArxivSource       arXiv 公开 API

纪律：网络采集失败自动降级种子源，绝不因外网不可用而中断；
评分只用于排序，不构成真值判断；采集记录带 anchor + did 锚点。
"""
import json
import os
import re
import time
import urllib.request
import urllib.error

ANCHOR = "Ω₀⊂⊙∞⊂Ω"
DID = "DID-BR-000002"

# 前沿性关键词权重（技术雷达评分用）
FRONTIER_KEYWORDS = {
    "agent": 3.0, "llm": 2.5, "ai": 1.5, "inference": 2.0, "rag": 2.5,
    "mcp": 2.5, "wasm": 2.0, "rust": 1.5, "autonomous": 2.5, "kernel": 1.5,
    "vector": 1.5, "embedding": 2.0, "quantum": 1.5, "zk": 1.5,
    "copilot": 2.0, "transformer": 1.5, "diffusion": 1.5,
}

_TIMEOUT = 8


def _http_get(url, timeout=_TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": "omni-replica/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def _now():
    return round(time.time(), 3)


def _norm_url(url):
    """URL 规范化：去协议/尾斜杠/查询串，用于去重。"""
    u = (url or "").strip().lower()
    u = re.sub(r"^https?://", "", u)
    u = u.split("?")[0].rstrip("/")
    return u


def _title_fingerprint(title):
    """标题指纹：小写去非字母数字，用于跨源去重。"""
    return re.sub(r"[^a-z0-9]+", "", (title or "").lower())[:80]


class TechSignal:
    """统一技术信号结构。"""

    __slots__ = ("sid", "title", "url", "source", "summary", "stars",
                 "language", "tags", "discovered_at", "score")

    def __init__(self, title, url, source, summary="", stars=0,
                 language="", tags=None):
        self.sid = "%s:%s" % (source, _norm_url(url))
        self.title = (title or "").strip()
        self.url = (url or "").strip()
        self.source = source
        self.summary = (summary or "").strip()[:400]
        self.stars = int(stars or 0)
        self.language = language or ""
        self.tags = list(tags or [])
        self.discovered_at = _now()
        self.score = 0.0

    def to_dict(self):
        return {
            "sid": self.sid, "title": self.title, "url": self.url,
            "source": self.source, "summary": self.summary,
            "stars": self.stars, "language": self.language,
            "tags": self.tags, "discovered_at": self.discovered_at,
            "score": round(self.score, 3),
            "anchor": ANCHOR, "did": DID,
        }

    @classmethod
    def from_dict(cls, d):
        s = cls(d.get("title", ""), d.get("url", ""), d.get("source", "unknown"),
                d.get("summary", ""), d.get("stars", 0),
                d.get("language", ""), d.get("tags", []))
        s.discovered_at = d.get("discovered_at", _now())
        s.score = d.get("score", 0.0)
        return s


# 源可信度权重：seed 为保底源（0.6 折扣），真实平台 1.0
SOURCE_WEIGHT = {"seed": 0.6}


def score_signal(sig):
    """评分 = 前沿关键词加权 + 对数星标 + 语言加成 × 源权重。
    纯确定性函数；seed 保底源折扣，确保真实平台信号不被保底数据霸榜。"""
    text = ("%s %s %s" % (sig.title, sig.summary, " ".join(sig.tags))).lower()
    kw = 0.0
    for word, weight in FRONTIER_KEYWORDS.items():
        if word in text:
            kw += weight
    star_term = 0.0
    if sig.stars > 0:
        star_term = min(6.0, 1.0 + 3.0 * (len(str(sig.stars)) - 1))
    lang_bonus = 1.0 if sig.language.lower() in ("rust", "python", "typescript", "go") else 0.0
    source_w = SOURCE_WEIGHT.get(getattr(sig, "source", ""), 1.0)
    sig.score = round((kw + star_term + lang_bonus) * source_w, 3)
    return sig.score


class SeedSource:
    """离线种子源：读取本地 JSON 清单，零依赖保底。"""

    name = "seed"

    def __init__(self, path):
        self.path = path

    def fetch(self):
        if not os.path.exists(self.path):
            return []
        with open(self.path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        out = []
        for item in raw.get("signals", []):
            out.append(TechSignal(
                title=item.get("title", ""), url=item.get("url", ""),
                source=self.name, summary=item.get("summary", ""),
                stars=item.get("stars", 0), language=item.get("language", ""),
                tags=item.get("tags", [])))
        return out


class HackerNewsSource:
    """HN Algolia 公开 API 前沿故事采集。"""

    name = "hackernews"

    def __init__(self, query="AI agent", max_items=15):
        self.query = query
        self.max_items = max_items

    def fetch(self):
        import urllib.parse
        q = urllib.parse.quote(self.query)
        url = ("https://hn.algolia.com/api/v1/search?query=%s"
               "&tags=story&hitsPerPage=%d" % (q, self.max_items))
        data = json.loads(_http_get(url))
        out = []
        for hit in data.get("hits", []):
            out.append(TechSignal(
                title=hit.get("title", ""),
                url=hit.get("url") or ("https://news.ycombinator.com/item?id=%s"
                                       % hit.get("objectID", "")),
                source=self.name,
                summary=(hit.get("story_text") or "")[:400],
                stars=hit.get("points", 0),
                tags=["hn"]))
        return out


class GithubTrendingSource:
    """GitHub Trending 页面正则解析（轻量，不引第三方解析器）。"""

    name = "github"

    def __init__(self, max_items=15):
        self.max_items = max_items

    def fetch(self):
        html = _http_get("https://github.com/trending")
        # <h2 class="h3 lh-condensed"> ... <a href="/owner/repo" ...>
        repos = re.findall(
            r'<h2[^>]*>\s*<a[^>]*href="(/[^"/]+/[^"/]+)"[^>]*>\s*([^<]+?)\s*</a>',
            html)
        out = []
        for path, name in repos[:self.max_items]:
            out.append(TechSignal(
                title=name.strip().replace("\n", " "),
                url="https://github.com" + path,
                source=self.name,
                summary="GitHub Trending repository",
                language="", tags=["trending"]))
        return out


class ArxivSource:
    """arXiv 公开 API 近期论文采集。"""

    name = "arxiv"

    def __init__(self, query="ai agent", max_items=10):
        self.query = query
        self.max_items = max_items

    def fetch(self):
        import urllib.parse
        q = urllib.parse.quote(self.query)
        url = ("http://export.arxiv.org/api/query?search_query=all:%s"
               "&start=0&max_results=%d&sortBy=submittedDate&sortOrder=descending"
               % (q, self.max_items))
        xml = _http_get(url, timeout=12)
        entries = re.findall(r"<entry>(.*?)</entry>", xml, re.S)
        out = []
        for ent in entries:
            t = re.search(r"<title>(.*?)</title>", ent, re.S)
            l = re.search(r'<id>(.*?)</id>', ent, re.S)
            s = re.search(r"<summary>(.*?)</summary>", ent, re.S)
            if t and l:
                out.append(TechSignal(
                    title=re.sub(r"\s+", " ", t.group(1)).strip(),
                    url=l.group(1).strip(),
                    source=self.name,
                    summary=re.sub(r"\s+", " ", s.group(1)).strip()[:400] if s else "",
                    tags=["paper"]))
        return out


class TechRadar:
    """技术雷达：多源采集 → 去重 → 评分 → 排序。"""

    def __init__(self, seed_path=None, sources=None):
        self.sources = list(sources) if sources is not None else [
            HackerNewsSource(), GithubTrendingSource(), ArxivSource()]
        self.seed_path = seed_path
        self._seen_urls = set()
        self._seen_titles = set()
        self.degraded = []

    def dedupe(self, signals):
        """去重：URL 规范化 + 标题指纹双键；评分后按分降序。"""
        out = []
        for sig in signals:
            nu = _norm_url(sig.url)
            tf = _title_fingerprint(sig.title)
            if not sig.title or not nu:
                continue
            if nu in self._seen_urls or tf in self._seen_titles:
                continue
            self._seen_urls.add(nu)
            self._seen_titles.add(tf)
            score_signal(sig)
            out.append(sig)
        out.sort(key=lambda s: s.score, reverse=True)
        return out

    def scan(self, allow_network=True):
        """执行一轮采集。任何单源失败仅记录降级，不中断整体。"""
        signals = []
        for src in self.sources:
            if not allow_network:
                continue  # 离线模式：跳过网络源，不计降级
            try:
                got = src.fetch()
                for s in got:
                    signals.append(s)
            except Exception as exc:  # 外网不可用 → 自动降级
                self.degraded.append({"source": getattr(src, "name", "?"),
                                      "error": type(exc).__name__,
                                      "at": _now()})
        if self.seed_path and (self.degraded or not signals):
            try:
                signals.extend(SeedSource(self.seed_path).fetch())
            except Exception as exc:
                self.degraded.append({"source": "seed",
                                      "error": type(exc).__name__, "at": _now()})
        self._last = self.dedupe(signals)
        return self._last

    def top(self, n=10, min_score=0.0):
        """取上一轮 scan 的 Top-N（按评分降序）。"""
        last = getattr(self, "_last", [])
        return [s for s in last if s.score >= min_score][:n]
