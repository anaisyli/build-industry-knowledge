"""Register an industry knowledge base (I-xxx), create its skeleton, and render _索引.md.

    python scripts/init_kb.py new --name "门窗与门系统" --entry A [--topic "门窗门系统与建筑五金"]
    python scripts/init_kb.py update --kb I-001 [--status building] [--version v1] [--topics a,b] [--projects P-001,P-002]
    python scripts/init_kb.py index
"""
from __future__ import annotations

import argparse
from pathlib import Path

from ikb_common import (
    DEFAULT_REGISTRY, DEFAULT_ROOT, KB_DIRS, append_registry, file_lock, next_id, now, registry_records,
    safe_name, today, utf8_stdout, write_json,
)

STATUSES = ["scoping", "outline", "building", "v1", "maintaining", "archived"]


def split(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").replace("，", ",").split(",") if v.strip()]


def render_index(root: Path, registry: Path) -> Path:
    recs = sorted(registry_records(registry).values(), key=lambda r: r["industry_id"])
    lines = [
        "# 行业知识库索引", "",
        f"> 由 `build-industry-knowledge/scripts/init_kb.py index` 从 `{registry}` 自动生成，不要手改。更新于 {now()}。", "",
        "| 编号 | 名称 | 状态 | 版本 | 专题 | 挂接项目 | 更新 |", "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in recs:
        lines.append(
            f"| {r['industry_id']} | [[{Path(r['path']).name}/00_说明\\|{r.get('name', '')}]] | {r.get('status', '')} | "
            f"{r.get('version', '')} | {len(r.get('topics') or [])} | {len(r.get('linked_projects') or [])} | {r.get('updated_at', '')[:10]} |"
        )
    path = root / "_索引.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def readme(kb_id: str, name: str, entry: str, source_topic: str) -> str:
    return f"""---
industry_kb: {kb_id}
title: {name}行业知识库
status: scoping
created: {today()}
---

# {kb_id} {name}行业知识库

| 项 | 内容 |
| --- | --- |
| 编号 | {kb_id} |
| 入口 | {entry}（A 优先级表 / B 全部项目 / C 只给行业名） |
| 来源行业主题 | {source_topic or '—'} |
| 状态 | scoping（定范围中） |
| 版本 | — |

## 范围
（第 1 步确认后填：核心产品、专题、对应项目。）

## 明确不收
（第 1 步确认后填。）

## 专题
（第 3 步大纲确认后填。）

## 使用说明
- 行业库只放中立的技术和选型知识。客户自己的能力、型号、报价、认证、产能、质保、案例留在各自项目库。
- `02_调研底稿` 是定范围用的同行官网材料，不能当正式知识的来源。
- 正式知识页的状态默认“待抽检”。
"""


def cmd_new(args) -> None:
    root, registry = Path(args.root), Path(args.registry)
    with file_lock(registry):
        recs = registry_records(registry)
        for r in recs.values():
            if r.get("name") == args.name and r.get("status") != "archived":
                raise SystemExit(f"已有同名行业库：{r['industry_id']} {r['path']}")
        kb_id = next_id(recs)
        kb = root / f"{kb_id}_{safe_name(args.name)}行业知识库"
        for d in KB_DIRS:
            (kb / d).mkdir(parents=True, exist_ok=True)
        (kb / "00_说明.md").write_text(readme(kb_id, args.name, args.entry, args.topic or ""), encoding="utf-8")
        (kb / "04_待补清单.md").write_text(
            "# 待补清单\n\n写文章或月度体检发现的公共缺口记在这里，下一轮补。\n\n"
            "| 日期 | 缺什么 | 哪个专题 | 谁发现（项目 / 文章） | 状态 |\n| --- | --- | --- | --- | --- |\n",
            encoding="utf-8",
        )
        write_json(kb / "01_范围与大纲" / "competitor-exclusions.json",
                   {"note": "同行官网只用来定范围，这里的域名和名称不能当正式知识的来源。site_check.py 自动写入。", "domains": [], "names": []})
        if args.entry == "C":
            write_json(kb / "01_范围与大纲" / "立项卡.json", {
                "industry": args.name, "core_products": [], "exclude": [], "markets": [],
                "note": "入口 C 必填 core_products（1–3 类核心产品）和 markets（目标市场）；exclude 写明确不收的周边。",
            })
        rec = {"industry_id": kb_id, "name": args.name, "path": str(kb), "entry": args.entry,
               "source_topic": args.topic or "", "topics": [], "linked_projects": [], "version": "",
               "status": "scoping", "created_at": now(), "updated_at": now()}
        append_registry(registry, rec)
    idx = render_index(root, registry)
    print(f"已登记 {kb_id}：{kb}\n索引：{idx}")


def cmd_update(args) -> None:
    root, registry = Path(args.root), Path(args.registry)
    with file_lock(registry):
        recs = registry_records(registry)
        if args.kb not in recs:
            raise SystemExit(f"注册表里没有 {args.kb}")
        change: dict = {"industry_id": args.kb, "updated_at": now()}
        if args.status:
            change["status"] = args.status
        if args.version:
            change["version"] = args.version
        if args.topics is not None:
            change["topics"] = split(args.topics)
        if args.projects is not None:
            change["linked_projects"] = split(args.projects)
        append_registry(registry, change)
    render_index(root, registry)
    print(f"已更新 {args.kb}：{ {k: v for k, v in change.items() if k != 'industry_id'} }")


def main() -> None:
    utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("--name", required=True, help="行业库短名，例如 门窗与门系统")
    n.add_argument("--entry", choices=["A", "B", "C"], required=True)
    n.add_argument("--topic", help="入口 A/B：优先级表里的行业主题")
    u = sub.add_parser("update")
    u.add_argument("--kb", required=True)
    u.add_argument("--status", choices=STATUSES)
    u.add_argument("--version")
    u.add_argument("--topics")
    u.add_argument("--projects")
    sub.add_parser("index")
    args = ap.parse_args()
    if args.cmd == "new":
        cmd_new(args)
    elif args.cmd == "update":
        cmd_update(args)
    else:
        print(render_index(Path(args.root), Path(args.registry)))


if __name__ == "__main__":
    main()
