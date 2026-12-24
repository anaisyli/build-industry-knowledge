"""Search and read neutral sources from a plain terminal, for agents without a web-search tool of their own.

preflight  once before step 4: which search routes answer from this computer.
search     openalex / crossref (papers, standards bodies' publications), wiki, web (Bing, then DuckDuckGo HTML).
fetch      one page or PDF as plain text paragraphs, optionally only those containing a word; quotes and numbers are
           copied from this output, never from memory.

Copied from enrich-external-knowledge/scripts/research_run.py (search / fetch only) so this skill keeps running on
its own. Fix a bug in both places. Writes nothing.
"""
from __future__ import annotations

import argparse
import base64
import html
import io
import json
import re
import sys
import urllib.parse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (research for an industry knowledge base; contact: kb-team)"}
PROBES = {"openalex": "https://api.openalex.org/works?search=vacuum%20drying&per_page=1",
          "crossref": "https://api.crossref.org/works?query=vacuum%20drying&rows=1",
          "wiki": "https://en.wikipedia.org/w/api.php?action=opensearch&search=vacuum%20drying&limit=1&format=json",
          "web": "https://www.bing.com/search?q=vacuum+drying&setlang=en-US&cc=US&ensearch=1&mkt=en-US"}


def get(url: str, timeout: int = 15) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:  # noqa: S310
        return r.read(6_000_000)


def preflight() -> dict:
    routes = {}
    for name, url in PROBES.items():
        try:
            get(url, timeout=8)
            routes[name] = "ok"
        except Exception as exc:  # noqa: BLE001
            routes[name] = f"不通：{str(exc)[:80]}"
    ok = [k for k, v in routes.items() if v == "ok"]
    return {"search_routes": routes,
            "next": ("先用你自己的联网搜索工具；没有就用 web_research.py search（可用：" + "、".join(ok) + "）。"
                     if ok else "终端连不上任何搜索入口：只能用 Agent 自己的联网工具；都没有就停下告诉用户。")}


def strip_html(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|nav|footer|header|noscript)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h\d|tr|section|article)>", "\n", raw)
    return html.unescape(re.sub(r"<[^>]+>", " ", raw))


def relevant(rows: list[dict], query: str) -> list[dict]:
    """Search pages scraped from a terminal sometimes answer with unrelated trending results; keep only titles that
    share a word (4+ letters) with the query."""
    words = set(re.findall(r"[a-z]{4,}", query.casefold()))
    return [r for r in rows if words & set(re.findall(r"[a-z]{4,}", f"{r.get('title', '')} {r.get('url', '')}".casefold()))]


def web_search(query: str, limit: int) -> list[dict]:
    q = urllib.parse.quote(query)
    out = []
    page = get(f"https://www.bing.com/search?q={q}&setlang=en-US&cc=US&ensearch=1&mkt=en-US").decode("utf-8", "replace")
    for m in re.finditer(r'<li class="b_algo"[^>]*>.*?<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', page, re.S):
        url = html.unescape(m.group(1))
        hit = re.search(r"[?&]u=a1([^&]+)", url)
        if hit:  # Bing's click-tracking link: the real address is base64url after "a1"
            try:
                url = base64.urlsafe_b64decode(hit.group(1) + "=" * (-len(hit.group(1)) % 4)).decode("utf-8")
            except ValueError:
                pass
        out.append({"title": strip_html(m.group(2)).strip(), "url": url})
        if len(out) >= limit:
            return out
    page = get(f"https://html.duckduckgo.com/html/?q={q}").decode("utf-8", "replace")
    for m in re.finditer(r'class="result__a" href="([^"]+)"[^>]*>(.*?)</a>', page):
        url = m.group(1)
        if "uddg=" in url:
            url = urllib.parse.unquote(re.search(r"uddg=([^&]+)", url).group(1))
        out.append({"title": strip_html(m.group(2)).strip(), "url": url})
        if len(out) >= limit:
            break
    return out


def search(query: str, source: str, limit: int) -> list[dict]:
    if source == "web":
        return relevant(web_search(query, limit * 2), query)[:limit]
    q = urllib.parse.quote(query)
    if source == "openalex":
        data = json.loads(get(f"https://api.openalex.org/works?search={q}&per_page={limit}"))
        return [{"title": w.get("title"), "year": w.get("publication_year"),
                 "url": (w.get("primary_location") or {}).get("landing_page_url") or w.get("doi"),
                 "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name"),
                 "open_pdf": (w.get("open_access") or {}).get("oa_url")} for w in data.get("results", [])]
    if source == "crossref":
        data = json.loads(get(f"https://api.crossref.org/works?query={q}&rows={limit}"))
        return [{"title": (i.get("title") or [""])[0], "year": ((i.get("issued") or {}).get("date-parts") or [[None]])[0][0],
                 "url": i.get("URL"), "publisher": i.get("publisher")} for i in data["message"].get("items", [])]
    if source == "wiki":
        data = json.loads(get(f"https://en.wikipedia.org/w/api.php?action=opensearch&search={q}&limit={limit}&format=json"))
        return [{"title": t, "url": u} for t, u in zip(data[1], data[3])]
    raise ValueError(f"不认识的 source：{source}")


def fetch(url: str, find: list[str], max_chars: int) -> dict:
    raw = get(url, timeout=25)
    if raw[:4] == b"%PDF" or url.lower().split("?")[0].endswith(".pdf"):
        from pypdf import PdfReader
        text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages[:40])
    else:
        text = strip_html(raw.decode("utf-8", "replace"))
    paras = [re.sub(r"[ \t\u00a0]+", " ", p).strip() for p in re.split(r"\n\s*\n|\n(?=[A-Z0-9•\-])", text)]
    paras = [p for p in paras if len(p) >= 60]
    if find:
        paras = [p for p in paras if any(w.casefold() in p.casefold() for w in find)]
    out, used = [], 0
    for p in paras:
        if used + len(p) > max_chars:
            break
        out.append(p)
        used += len(p)
    return {"url": url, "paragraphs": out, "shown_chars": used, "total_paragraphs": len(paras)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("preflight")
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--source", choices=["openalex", "crossref", "wiki", "web"], default="web")
    s.add_argument("--limit", type=int, default=8)
    f = sub.add_parser("fetch")
    f.add_argument("url")
    f.add_argument("--find", action="append", default=[], help="只看含这个词的段落；可写多次")
    f.add_argument("--max", type=int, default=6000, help="最多输出多少字符")
    args = parser.parse_args(argv)
    try:
        if args.command == "preflight":
            result = preflight()
        elif args.command == "search":
            result = search(args.query, args.source, args.limit)
        else:
            result = fetch(args.url, args.find, args.max)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)[:400]}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
