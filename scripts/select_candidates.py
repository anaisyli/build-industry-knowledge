"""Step 0: pick candidate projects and sites from data/项目官网与行业清单.xlsx.

    python scripts/select_candidates.py topics                         # 列出行业主题和优先级
    python scripts/select_candidates.py priority --kb I-001 --topic "门窗门系统与建筑五金"   # 入口 A
    python scripts/select_candidates.py projects [--out <dir>]         # 入口 B：全部项目画像，交 AI 分组

Writes 01_范围与大纲/候选项目.json and 候选项目.md. Set "selected": true on the 5–8 sites to research.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from ikb_common import DEFAULT_REGISTRY, DEFAULT_ROOT, SKILL_DIR, now, resolve_kb, utf8_stdout, write_json

DATA = SKILL_DIR / "data" / "项目官网与行业清单.xlsx"


def resolve_data(raw: str | None) -> Path:
    path = Path(raw) if raw else (Path(os.environ["IKB_PROJECTS_DATA"]) if os.environ.get("IKB_PROJECTS_DATA") else DATA)
    if path.is_dir():
        path = path / "项目官网与行业清单.xlsx"
    return path


def load(path: Path, sheet: str) -> list[dict]:
    path = resolve_data(str(path))
    if not path.exists():
        raise SystemExit(
            f"找不到本机清单：{path}。请先问用户《项目官网与行业清单.xlsx》放在哪里，"
            "拿到路径后传给 `--data \"<路径>\"`（或把文件放进本机 data/ 目录，也可运行 scripts/build_project_index.py 生成）。"
        )
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True)[sheet]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c or "") for c in rows[0]]
    return [{h: ("" if v is None else v) for h, v in zip(head, r)} for r in rows[1:] if any(r)]


def short(text, n=80) -> str:
    text = str(text or "").replace("\n", " ").replace("|", "/")
    return text if len(text) <= n else text[:n] + "…"


def cmd_topics(args) -> None:
    for r in load(Path(args.data), "行业优先级"):
        print(f"{r.get('建议名次')}\t{r.get('建设批次')}\t{r.get('行业知识库主题')}\t项目 {r.get('去重项目数')}\t组 {r.get('涉及组数')}")


def candidate(p: dict) -> dict:
    return {
        "project": p["项目名称"], "project_id": p.get("项目ID", ""), "group": p["组"], "en_name": p.get("英文名", ""),
        "site": p.get("官网", ""), "domain": p.get("官网域名", ""), "products": p.get("主要业务与产品", ""),
        "industry": p.get("行业_基础信息", ""), "markets": p.get("目标市场与语言", ""), "role": p.get("项目接入角色", ""),
        "info_status": p.get("基础信息状态", ""), "selected": False,
    }


def write_candidates(kb: Path, topic: str, items: list[dict], pri: dict | None) -> None:
    out = kb / "01_范围与大纲"
    write_json(out / "候选项目.json", {"schema": "ikb-candidates.v1", "topic": topic, "generated_at": now(),
                                     "priority": pri or {}, "items": items})
    lines = [f"# 候选项目：{topic}", "", f"> 生成于 {now()}。官网和产品是 2026-10~11 登记的，选中后先跑 `site_check.py` 复核。", ""]
    if pri:
        lines += [f"- 优先级：第 {pri.get('建议名次')} 名，{pri.get('建设批次')}；去重项目 {pri.get('去重项目数')}，涉及 {pri.get('涉及组数')} 个组",
                  f"- 建议先整理：{short(pri.get('先整理哪些内容'), 200)}", f"- 排序依据与边界：{short(pri.get('排序依据与边界'), 200)}", ""]
    lines += ["| # | 组 | 项目 | 官网 | 登记的产品 | 角色 | 基础信息 |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for i, c in enumerate(items, 1):
        lines.append(f"| {i} | {c['group']} | {c['project']} | {c['domain']} | {short(c['products'])} | {c['role']} | {c['info_status']} |")
    lines += ["", "下一步：在 `候选项目.json` 里把要调研的 5–8 家设成 `\"selected\": true`，再跑 `site_check.py`。"]
    (out / "候选项目.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"候选 {len(items)} 个：{out / '候选项目.md'}")


def cmd_priority(args) -> None:
    kb = resolve_kb(args.kb, Path(args.registry))
    projects = [p for p in load(Path(args.data), "项目清单") if p.get("主行业主题") == args.topic]
    if not projects:
        raise SystemExit(f"没有主行业主题是“{args.topic}”的项目。用 `topics` 看可选的主题名。")
    pri = next((r for r in load(Path(args.data), "行业优先级") if r.get("行业知识库主题") == args.topic), None)
    seen, items = set(), []
    for p in projects:  # 同一官网只留一条
        key = p.get("官网域名") or p["项目名称"]
        if key in seen:
            continue
        seen.add(key)
        items.append(candidate(p))
    write_candidates(kb, args.topic, items, pri)


def cmd_projects(args) -> None:
    out = Path(args.out) if args.out else Path(args.root) / "_选题"
    out.mkdir(parents=True, exist_ok=True)
    projects = load(Path(args.data), "项目清单")
    jl = out / "全部项目画像.jsonl"
    with jl.open("w", encoding="utf-8") as fh:
        for p in projects:
            fh.write(json.dumps({**candidate(p), "topic": p.get("主行业主题", ""), "candidate_topics": p.get("候选行业", "")},
                                ensure_ascii=False) + "\n")
    topics: dict[str, int] = {}
    for p in projects:
        topics[p.get("主行业主题") or "（未归类）"] = topics.get(p.get("主行业主题") or "（未归类）", 0) + 1
    lines = ["# 全部项目画像（入口 B）", "", f"> 生成于 {now()}，共 {len(projects)} 行。逐条明细在 `全部项目画像.jsonl`。", "",
             "| 现有主行业主题 | 项目数 |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k, v in sorted(topics.items(), key=lambda kv: -kv[1])]
    lines += ["", "下一步：AI 按 references/scope-and-outline.md 第二节，把主题相近、产品重叠的合成上层行业库，写 `分组建议.md` 给人看。"]
    (out / "全部项目画像.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"写好了：{out / '全部项目画像.md'}")


def main() -> None:
    utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(resolve_data(None)))
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("topics")
    p = sub.add_parser("priority")
    p.add_argument("--kb", required=True)
    p.add_argument("--topic", required=True)
    b = sub.add_parser("projects")
    b.add_argument("--out")
    args = ap.parse_args()
    {"topics": cmd_topics, "priority": cmd_priority, "projects": cmd_projects}[args.cmd](args)


if __name__ == "__main__":
    main()
