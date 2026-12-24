"""Step 2a: light re-check of the selected official sites, then save each site's navigation for research.

    python scripts/site_check.py --kb I-001 [--all] [--timeout 20]

Reads 01_范围与大纲/候选项目.json (items with "selected": true; --all checks every item).
Writes 02_调研底稿/官网复核.md / .json, 02_调研底稿/官网导航/<domain>.md, and adds every checked
domain and company name to 01_范围与大纲/competitor-exclusions.json (scope sources only, never fact sources).
Only checks the 5–8 chosen sites; never re-checks the whole project list.
"""
from __future__ import annotations

import argparse
import gzip
import re
import ssl
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

from ikb_common import DEFAULT_REGISTRY, domain_of, now, read_json, resolve_kb, utf8_stdout, write_json

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
NAV_TAGS = {"nav", "header"}
SKIP_LINK = re.compile(r"^(#|mailto:|tel:|javascript:)|\.(jpg|jpeg|png|gif|webp|svg|pdf|zip|mp4)(\?|$)", re.I)


VOID = {"br", "img", "meta", "link", "input", "hr", "source", "area", "base", "col", "embed", "wbr", "track", "param"}


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title, self._in_title, self._a = "", False, None
        self._stack: list[tuple[str, bool]] = []
        self.links: list[tuple[str, str, bool]] = []
        self.lang = ""

    def _in_nav(self) -> bool:
        return any(is_nav for _, is_nav in self._stack)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang") or ""
        if tag == "title":
            self._in_title = True
        if tag not in VOID:
            cls = (a.get("class") or "") + " " + (a.get("id") or "")
            is_nav = tag in NAV_TAGS or (tag in ("div", "ul") and bool(re.search(r"(^|[\s_-])(nav|menu)", cls, re.I)))
            self._stack.append((tag, is_nav))
        if tag == "a" and a.get("href"):
            self._a = [a["href"], "", self._in_nav()]

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                break
        if tag == "a" and self._a:
            href, text, in_nav = self._a
            self.links.append((href, " ".join(text.split())[:80], in_nav))
            self._a = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._a is not None:
            self._a[1] += data


def fetch(url: str, timeout: int) -> tuple[int, str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en,zh;q=0.8"})
    ctx = ssl.create_default_context()
    try:
        resp = urllib.request.urlopen(req, timeout=timeout, context=ctx)
    except ssl.SSLError:
        ctx = ssl._create_unverified_context()  # 记录为证书问题，仍尝试读取导航
        resp = urllib.request.urlopen(req, timeout=timeout, context=ctx)
    raw = resp.read(3_000_000)
    if resp.headers.get("Content-Encoding") == "gzip":
        raw = gzip.decompress(raw)
    charset = resp.headers.get_content_charset() or ""
    if not charset:
        m = re.search(rb"charset=[\"']?([\w-]+)", raw[:4000])
        charset = m.group(1).decode() if m else "utf-8"
    return resp.status, resp.geturl(), raw.decode(charset, errors="replace")


def sitemap_count(base: str, timeout: int) -> int | None:
    try:
        _, _, text = fetch(urljoin(base, "/sitemap.xml"), timeout)
    except Exception:
        return None
    return len(re.findall(r"<loc>", text)) or None


def name_tokens(*names: str) -> list[str]:
    out = []
    for n in names:
        n = re.sub(r"(有限公司|有限责任公司|股份|公司|科技|集团|-悉知|Co\.?,? ?Ltd\.?|Inc\.?)", " ", n or "", flags=re.I)
        out += [t for t in re.split(r"[\s()（）,，·]+", n) if len(t) >= 2]
    return out


def check(item: dict, timeout: int) -> dict:
    site = (item.get("site") or "").split()[0] if item.get("site") else ""
    res = {"project": item["project"], "registered": site, "domain": item.get("domain") or domain_of(site),
           "checked_at": now(), "flags": []}
    if not site:
        res["flags"].append("没有登记官网")
        return res
    url = site if "://" in site else "https://" + site
    try:
        status, final, html = fetch(url, timeout)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        if url.startswith("https://"):
            try:
                status, final, html = fetch("http://" + url[8:], timeout)
            except Exception as exc2:  # noqa: BLE001
                res.update(status="打不开", error=str(exc2)[:200])
                res["flags"].append("打不开，换一家或人工看")
                return res
        else:
            res.update(status="打不开", error=str(exc)[:200])
            res["flags"].append("打不开，换一家或人工看")
            return res
    page = Page()
    try:
        page.feed(html)
    except Exception:  # noqa: BLE001
        pass
    final_domain = domain_of(final)
    res.update(status=status, final_url=final, final_domain=final_domain, title=" ".join(page.title.split())[:160], lang=page.lang)
    if final_domain and final_domain != res["domain"]:
        res["flags"].append(f"跳到了别的域名：{final_domain}")
    toks = name_tokens(item.get("project", ""), item.get("en_name", ""))
    hay = (page.title + " " + html[:200000]).casefold()
    if toks and not any(t.casefold() in hay for t in toks):
        res["flags"].append("页面上找不到公司名，确认还是不是这家")
    seen, nav, other = set(), [], []
    for href, text, in_nav in page.links:
        if SKIP_LINK.search(href):
            continue
        absu = urljoin(final, href)
        if domain_of(absu) != final_domain or absu in seen or not text:
            continue
        seen.add(absu)
        (nav if in_nav else other).append((text, absu))
    res["nav"] = nav[:150]
    res["other_links"] = other[:150]
    res["sitemap_urls"] = sitemap_count(final, timeout)
    if len(nav) < 3:
        res["flags"].append("首页导航读不出来（可能是脚本渲染），调研时用浏览器看")
    return res


def write_nav(out: Path, item: dict, res: dict) -> None:
    lines = [f"# 官网导航：{item['project']}", "", f"- 官网：{res.get('final_url') or res.get('registered')}",
             f"- 标题：{res.get('title', '')}", f"- 语言：{res.get('lang', '')}", f"- 站点地图 URL 数：{res.get('sitemap_urls')}",
             f"- 登记的产品：{item.get('products', '')}", f"- 抓取时间：{res['checked_at']}", "", "## 导航链接", ""]
    lines += [f"- [{t}]({u})" for t, u in res.get("nav", [])] or ["（读不出来）"]
    lines += ["", "## 首页其他站内链接", ""] + [f"- [{t}]({u})" for t, u in res.get("other_links", [])[:80]]
    (out / f"{res.get('final_domain') or res.get('domain') or 'unknown'}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", required=True)
    ap.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--timeout", type=int, default=20)
    args = ap.parse_args()
    kb = resolve_kb(args.kb, Path(args.registry))
    cand = read_json(kb / "01_范围与大纲" / "候选项目.json")
    if not cand:
        raise SystemExit("没有 01_范围与大纲/候选项目.json，先跑 select_candidates.py。")
    items = cand["items"] if args.all else [i for i in cand["items"] if i.get("selected")]
    if not items:
        raise SystemExit("候选项目.json 里没有 selected: true 的项。先选 5–8 家，或加 --all。")
    nav_dir = kb / "02_调研底稿" / "官网导航"
    nav_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for item in items:
        print(f"复核 {item['project']} …", flush=True)
        res = check(item, args.timeout)
        results.append(res)
        if res.get("nav") is not None:
            write_nav(nav_dir, item, res)
    write_json(kb / "02_调研底稿" / "官网复核.json", {"checked_at": now(), "results": results})
    lines = ["# 官网复核", "", f"> {now()}。只查本次选中的官网。导航明细在 `官网导航/`。", "",
             "| 项目 | 登记官网 | 现在 | 状态 | 导航链接数 | 需要看 |", "| --- | --- | --- | --- | --- | --- |"]
    for r in results:
        lines.append(f"| {r['project']} | {r.get('domain', '')} | {r.get('final_domain', '')} | {r.get('status', '')} | "
                     f"{len(r.get('nav') or [])} | {'；'.join(r['flags']) or '—'} |")
    lines += ["", "产品范围有没有变：对照 `官网导航/` 里的导航和“登记的产品”，有大变化的在第 1 步定范围时提出来。"]
    (kb / "02_调研底稿" / "官网复核.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    exc_path = kb / "01_范围与大纲" / "competitor-exclusions.json"
    exc = read_json(exc_path, {"domains": [], "names": []})
    for item, r in zip(items, results):
        for d in (r.get("domain"), r.get("final_domain")):
            if d and d not in exc["domains"]:
                exc["domains"].append(d)
        for n in (item.get("project"), item.get("en_name")):
            if n and n not in exc["names"]:
                exc["names"].append(n)
    write_json(exc_path, exc)
    flagged = sum(1 for r in results if r["flags"])
    print(f"复核 {len(results)} 家，{flagged} 家要人看：{kb / '02_调研底稿' / '官网复核.md'}")


if __name__ == "__main__":
    main()
