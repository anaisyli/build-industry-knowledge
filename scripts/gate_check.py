"""Step 4 gate: check formal pages before they count as written.

    python scripts/gate_check.py --kb I-001 [--path 03_正式知识/20_专题-建筑外窗与外门]

Hard errors (exit 1): source domain in competitor-exclusions.json, excluded publisher type, missing required
fields, title + aliases not bilingual, bad page_type, no sources.
Warnings: competitor brand or company names in the body, likely private model codes, overlap with the site
research notes, marketing wording, ## headings not bilingual, numbers with one source, size off for page_type.
Writes 门禁报告.md in the knowledge base root.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from ikb_common import (
    CJK, DEFAULT_REGISTRY, domain_of, is_bilingual, kb_id, load_rules, now, parse_frontmatter, read_json, resolve_kb,
    utf8_stdout,
)

MODEL_RE = re.compile(r"(?<![A-Za-z0-9])(?=[A-Za-z0-9\-_/.]*[A-Za-z])(?=[A-Za-z0-9\-_/.]*\d)[A-Za-z0-9][A-Za-z0-9\-_/.]{1,28}(?<![._/\-])(?![A-Za-z0-9])")
MODEL_STOP = {"B2B", "B2C", "3D", "2D", "4K", "2K", "8K", "5G", "4G", "3G", "MP4", "MP3", "UTF8", "UTF-8", "CO2", "H2O", "PM2.5"}
NON_MODEL = re.compile(
    r"^(?:(?:ISO|IEC|ASTM|ASME|ANSI|API|DIN|EN|JIS|GB|GB/T|JG|JGJ|HG|JB|UL|CSA|NFPA|AAMA|NFRC|WDMA|AS|NZS|BS|SAE|CE|ROHS|REACH|FDA|NSF)[-/.]?\d[\w.-]*"
    r"|(?:DN|PN|IP|IK|SCH|CL|CLASS|EI|RC|PSI)\d+[A-Z]?|(?:SUS|SS|AISI)\d{3}[A-Z]?|Q(?:235|345|355)[A-Z]?|UL94(?:V[0-2]|HB)?"
    r"|\d+(?:\.\d+)?(?:mm|cm|m|km|kg|g|ml|l|hz|v|kv|a|w|kw|bar|mpa|kpa|pa|psi|rpm|h|s|min|pcs|c|f|k|db|nm|um)"
    r"|\d{4}[-/.]\d{1,2}(?:[-/.]\d{1,2})?|[A-Z]\d|\d+[xX]\d+(?:[xX]\d+)?|P-\d{3}|I-\d{3}|S\d{3,})$", re.I)
NUM_UNIT = re.compile(r"\d+(?:\.\d+)?\s*(?:mm|cm|m²|m2|kg|kN|N|Pa|kPa|MPa|W/|°C|℃|%|dB|年|小时|次|cycles?)", re.I)
WORD = re.compile(r"[A-Za-z][A-Za-z'\-]+")


def shingles_words(text: str, n: int) -> set[str]:
    w = [x.casefold() for x in WORD.findall(text)]
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def shingles_cjk(text: str, n: int) -> set[str]:
    out = set()
    for run in re.findall(r"[\u4e00-\u9fff]{%d,}" % n, text):
        out.update(run[i:i + n] for i in range(len(run) - n + 1))
    return out


def sources_of(meta: dict) -> list[dict]:
    out = []
    for s in meta.get("sources") or []:
        out.append(s if isinstance(s, dict) else {"url": str(s)})
    return out


def check_page(path: Path, rel: str, meta: dict, body: str, ctx: dict) -> tuple[list[str], list[str]]:
    gate, common = ctx["rules"]["gate"], ctx["rules"]["common"]
    errors, warns = [], []
    for f in gate["required_fields"]:
        if meta.get(f) in (None, "", []):
            errors.append(f"缺字段 `{f}`")
    names = " ".join([str(meta.get("title", ""))] + [str(a) for a in (meta.get("aliases") or [])])
    if meta.get("title") and not is_bilingual(names):
        errors.append("标题和别名要中英都有")
    ptype = str(meta.get("page_type", ""))
    if ptype and ptype not in gate["page_types"]:
        errors.append(f"page_type `{ptype}` 不在 {gate['page_types']}")
    if ctx["kb_id"] and meta.get("industry_kb") and str(meta["industry_kb"]) != ctx["kb_id"]:
        errors.append(f"industry_kb 写的是 {meta['industry_kb']}，本库是 {ctx['kb_id']}")
    srcs = sources_of(meta)
    blocked = set(ctx["exclusions"].get("domains") or [])
    for s in srcs:
        d = domain_of(str(s.get("url", "")))
        if d and any(d == b or d.endswith("." + b) for b in blocked):
            errors.append(f"来源 {d} 是定范围用的同行官网，不能当事实来源")
        t = str(s.get("type", "")).strip()
        if t in common["excluded_publishers"]:
            errors.append(f"来源类型 `{t}` 不能用（{s.get('url', '')}）")
        elif t and t not in common["source_types"]:
            warns.append(f"来源类型 `{t}` 不在 source_types 里")
        if not s.get("excerpt"):
            warns.append(f"来源没写摘录位置：{s.get('url', '')}")
    if ptype not in ("glossary", "overview") and 0 < len(srcs) < common["sources_per_page"]:
        warns.append(f"只有 {len(srcs)} 个来源，建议至少 {common['sources_per_page']} 个")
    if NUM_UNIT.search(body) and len(srcs) < common["number_sources"]:
        warns.append(f"正文有数字，但来源少于 {common['number_sources']} 个")

    low = body.casefold()
    hits = [n for n in ctx["exclusions"].get("names") or [] if n and len(n) >= 2 and n.casefold() in low]
    if hits:
        warns.append(f"正文出现同行名称：{', '.join(hits[:6])}")
    models = []
    for m in MODEL_RE.finditer(body):
        raw = m.group(0).strip(".-_/")
        if len(raw) >= 3 and raw.upper() not in MODEL_STOP and not NON_MODEL.fullmatch(raw) and raw not in models:
            models.append(raw)
    if models:
        warns.append(f"疑似厂家型号：{', '.join(models[:8])}")
    terms = [t for t in gate["marketing_terms"] if t.casefold() in low]
    if terms:
        warns.append(f"营销话术：{', '.join(terms[:6])}")
    over_w = shingles_words(body, gate["overlap_words"]) & ctx["notes_words"]
    over_c = shingles_cjk(body, gate["overlap_cjk"]) & ctx["notes_cjk"]
    if over_w or over_c:
        sample = next(iter(over_w or over_c))
        warns.append(f"和官网调研底稿有 {len(over_w) + len(over_c)} 处连续重合，例如“{sample[:40]}”")
    for h in re.findall(r"^##\s+(.+)$", body, re.M):
        if not is_bilingual(h):
            warns.append(f"小节标题不是中英双语：{h[:40]}")
    size = len(body.encode("utf-8"))
    if ptype == "core" and not gate["core_min_bytes"] <= size <= gate["core_max_bytes"] * 1.5:
        warns.append(f"核心条目 {size} B，目标 {gate['core_min_bytes']}–{gate['core_max_bytes']} B")
    if ptype == "brief" and len(re.sub(r"\s", "", body)) < gate["brief_min_chars"]:
        warns.append(f"简介不到 {gate['brief_min_chars']} 字")
    return errors, warns


def main() -> None:
    utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", required=True)
    ap.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    ap.add_argument("--path", help="只查这个子目录（相对行业库）")
    args = ap.parse_args()
    kb = resolve_kb(args.kb, Path(args.registry))
    rules = load_rules()
    notes_text = "\n".join(p.read_text(encoding="utf-8", errors="replace")
                           for p in (kb / "02_调研底稿" / "官网调研").glob("*.md"))
    ctx = {"rules": rules, "kb_id": kb_id(kb),
           "exclusions": read_json(kb / "01_范围与大纲" / "competitor-exclusions.json", {"domains": [], "names": []}),
           "notes_words": shingles_words(notes_text, rules["gate"]["overlap_words"]),
           "notes_cjk": shingles_cjk(notes_text, rules["gate"]["overlap_cjk"])}
    base = kb / (args.path or "03_正式知识")
    pages = sorted(base.rglob("*.md"))
    report, n_err, n_warn = [], 0, 0
    for p in pages:
        rel = p.relative_to(kb).as_posix()
        meta, body = parse_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
        errors, warns = check_page(p, rel, meta, body, ctx)
        n_err += bool(errors)
        n_warn += bool(warns)
        if errors or warns:
            report.append((rel, errors, warns))
    lines = ["# 门禁报告", "", f"> {now()}。查了 {len(pages)} 页：{n_err} 页有硬错误（必须改），{n_warn} 页有告警（看一眼）。", ""]
    for rel, errors, warns in report:
        lines.append(f"## {rel}")
        lines += [f"- ❌ {e}" for e in errors] + [f"- ⚠ {w}" for w in warns] + [""]
    if not report:
        lines.append("全部通过。")
    out = kb / "门禁报告.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(pages)} 页；硬错误 {n_err} 页；告警 {n_warn} 页。报告：{out}")
    raise SystemExit(1 if n_err else 0)


if __name__ == "__main__":
    main()
