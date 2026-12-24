"""Merge the priority workbook, the v5 project list and each project's 10_项目基础信息.md into one workbook.

Output: data/项目官网与行业清单.xlsx (sheets: 说明, 行业优先级, 项目清单). The data folder is git-ignored:
it holds client names and sites, and is shared with colleagues privately, never pushed.

    python scripts/build_project_index.py [--priority X.xlsx] [--projects v5.xlsx] [--out data/项目官网与行业清单.xlsx]
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from ikb_common import DEFAULT_PRIORITY_XLSX, DEFAULT_PROJECTS_XLSX, SKILL_DIR, domain_of, now, utf8_stdout

INFO_KEYS = {
    "项目ID": "项目ID", "项目中文名称": "中文名", "项目英文名称": "英文名", "官网": "官网_基础信息",
    "行业": "行业_基础信息", "主要业务与产品": "主要业务与产品", "目标市场与语言": "目标市场与语言", "建立日期": "建库日期",
}
# 前 8 列给人一眼看：哪个组、哪个项目、哪个行业、优先级、官网、做什么。后面是脚本和核对用的。
PROJECT_COLUMNS = [
    "组", "项目名称", "主行业主题", "行业优先级名次", "建设批次", "官网", "主要业务与产品", "项目接入角色",
    "英文名", "项目ID", "目标市场与语言", "行业_基础信息", "候选行业", "行业判定状态", "官网域名", "官网来源",
    "建库情况", "检查评级", "建库日期", "基础信息状态", "基础信息文件", "登记ID", "v5行号", "备注",
]
WIDTHS = {"组": 7, "项目名称": 26, "主行业主题": 22, "行业优先级名次": 8, "建设批次": 14, "官网": 34,
          "主要业务与产品": 60, "项目接入角色": 12, "基础信息文件": 40, "备注": 30}


def rows(ws):
    return [list(r) for r in ws.iter_rows(values_only=True)]


def header_index(table, must: str) -> int:
    for i, row in enumerate(table[:12]):
        if any(str(c or "").strip() == must for c in row):
            return i
    raise SystemExit(f"找不到表头“{must}”")


def cell(row, heads, name):
    i = heads.get(name)
    if i is None or i >= len(row) or row[i] is None:
        return ""
    return str(row[i]).strip()


def read_info(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        m = re.match(r"^\s*-\s*([^：:]+)[：:]\s*(.*)$", line)
        if m and m.group(1).strip() in INFO_KEYS and INFO_KEYS[m.group(1).strip()] not in out:
            value = m.group(2).strip()
            out[INFO_KEYS[m.group(1).strip()]] = "" if value in ("待补充", "待记录") else value[:400]
    return out


def info_path(raw: str) -> Path | None:
    if not raw:
        return None
    p = Path(raw)
    if p.suffix.lower() == ".md":
        return p
    return p / "01_工作台" / "10_项目基础信息.md"


def main() -> None:
    utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("--priority", default=str(DEFAULT_PRIORITY_XLSX))
    ap.add_argument("--projects", default=str(DEFAULT_PROJECTS_XLSX))
    ap.add_argument("--out", default=str(SKILL_DIR / "data" / "项目官网与行业清单.xlsx"))
    args = ap.parse_args()

    import openpyxl
    from openpyxl.styles import Alignment, Font

    pri = openpyxl.load_workbook(args.priority, read_only=True, data_only=True)
    v5 = openpyxl.load_workbook(args.projects, read_only=True, data_only=True)

    # 1) industry priority sheet
    t = rows(pri["00 优先排序"])
    h = header_index(t, "行业知识库主题")
    pri_head = [str(c or "").strip() for c in t[h]]
    pri_rows = [r for r in t[h + 1:] if r and r[2]]
    rank = {str(r[2]).strip(): r[0] for r in pri_rows}

    # 2) priority detail sheets, keyed by (v5 sheet, row)
    detail: dict[tuple[str, int], dict[str, str]] = {}
    for ws in pri.worksheets:
        if not ws.title.endswith("行业明细"):
            continue
        t = rows(ws)
        hi = header_index(t, "登记ID")
        heads = {str(c or "").strip(): i for i, c in enumerate(t[hi])}
        for r in t[hi + 1:]:
            if not r or not cell(r, heads, "登记ID"):
                continue
            pos = cell(r, heads, "清单位置")  # e.g. 1组!D4/K4
            m = re.match(r"^(.+?)!D(\d+)", pos)
            if not m:
                continue
            detail[(m.group(1), int(m.group(2)))] = {
                "登记ID": cell(r, heads, "登记ID"), "主行业主题": cell(r, heads, "主行业主题"),
                "建议建设批次": cell(r, heads, "建议建设批次"), "项目接入角色": cell(r, heads, "项目接入角色"),
                "行业判定状态": cell(r, heads, "行业判定状态"), "候选行业": cell(r, heads, "候选行业（未计数）"),
                "_info": cell(r, heads, "指定基础信息文件路径"),
            }

    # 3) v5 project rows
    projects = []
    for ws in v5.worksheets:
        if not re.fullmatch(r"\d+组", ws.title):
            continue
        t = rows(ws)
        hi = header_index(t, "序号")
        heads = {str(c or "").strip(): i for i, c in enumerate(t[hi])}
        name_col = next((k for k in heads if k.startswith("项目名称")), "项目名称")
        path_col = next((k for k in heads if k.startswith("本次采用知识库路径")), "")
        for n, r in enumerate(t[hi + 1:], start=hi + 2):
            name = cell(r, heads, name_col)
            if not name:
                continue
            d = detail.get((ws.title, n), {})
            ip = info_path(d.get("_info") or cell(r, heads, path_col))
            info = read_info(ip) if ip and ip.exists() else {}
            v5_url = cell(r, heads, "域名 / 网址")
            site = info.get("官网_基础信息") or v5_url
            rec = {
                "登记ID": d.get("登记ID", ""), "组": ws.title, "v5行号": n, "项目名称": name,
                "官网": site, "官网域名": domain_of(site.split()[0] if site else ""),
                "官网来源": "基础信息" if info.get("官网_基础信息") else ("v5表" if v5_url else ""),
                "建库情况": cell(r, heads, "建库情况"), "检查评级": cell(r, heads, "检查评级"),
                "基础信息文件": str(ip) if ip else "",
                "基础信息状态": "有" if info else ("文件不在" if ip else "没登记路径"),
                "备注": cell(r, heads, "备注")[:200],
                **{k: v for k, v in d.items() if not k.startswith("_")}, **info,
            }
            rec["建设批次"] = rec.get("建议建设批次", "")
            rec["行业优先级名次"] = rank.get(rec.get("主行业主题", ""), "")
            projects.append(rec)
    # 按行业优先级排，同一行业放在一起；没归类的放最后
    projects.sort(key=lambda p: (int(p["行业优先级名次"]) if str(p["行业优先级名次"]).isdigit() else 9999,
                                 p.get("主行业主题", ""), p["组"], p["项目名称"]))

    # 4) write
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "说明"
    have_info = sum(1 for p in projects if p["基础信息状态"] == "有")
    have_site = sum(1 for p in projects if p["官网"])
    with_topic = sum(1 for p in projects if p.get("主行业主题"))
    notes = [
        ["项目官网与行业清单"],
        ["生成时间", now()],
        ["行业优先级来源", args.priority],
        ["项目清单来源", args.projects],
        ["项目基础信息", "各项目 01_工作台/10_项目基础信息.md 里的 官网、行业、主要业务与产品 等行"],
        ["项目行数", len(projects)],
        ["有官网", have_site],
        ["读到基础信息", have_info],
        ["有主行业主题", with_topic],
        ["怎么看", "“项目清单”页前 8 列：组、项目、行业、行业优先级名次、建设批次、官网、产品、接入角色。按行业优先级排好，可用筛选按行业或组看。"],
        ["行业优先级", "“行业优先级”页是每个行业主题的名次、批次、项目数和建议先整理的内容。"],
        ["怎么用", "build-industry-knowledge 第 0 步读本表：入口 A 按“主行业主题”取项目；入口 B 读全部项目分组。"],
        ["注意", "官网和产品范围是 2026-10~11 登记的，可能已变化；选中的官网要先跑 site_check.py 复核。"],
        ["保密", "含客户名称和官网，只私下发给同事，不上传 GitHub（data/ 已在 .gitignore 里）。"],
        ["重新生成", "python scripts/build_project_index.py"],
    ]
    for r in notes:
        ws.append(r)
    ws["A1"].font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 110

    ws = wb.create_sheet("行业优先级")
    ws.append(pri_head)
    for r in pri_rows:
        ws.append([("" if c is None else c) for c in r[:len(pri_head)]])

    ws = wb.create_sheet("项目清单")
    ws.append(PROJECT_COLUMNS)
    for p in projects:
        ws.append([p.get(c, "") for c in PROJECT_COLUMNS])
    for sheet in wb.worksheets[1:]:
        for c in sheet[1]:
            c.font = Font(bold=True)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for col in sheet.columns:
            letter = col[0].column_letter
            sheet.column_dimensions[letter].width = WIDTHS.get(str(col[0].value), 14)
        for row in sheet.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(vertical="top", wrap_text=False)
    wb.save(out)
    print(f"写好了：{out}")
    print(f"项目 {len(projects)} 行；有官网 {have_site}；读到基础信息 {have_info}；有主行业主题 {with_topic}；行业主题 {len(pri_rows)} 个")


if __name__ == "__main__":
    main()
