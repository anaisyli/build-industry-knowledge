"""Compare this skill's copy of the research quality rules with compile's master copy.

    python scripts/check_rules.py

Looks for compile at $COMPILE_ENTERPRISE_KNOWLEDGE_DIR or next to this skill. Not installed: says so and exits 0.
Exit 1 when a common key differs; compile wins, so update assets/research-quality-rules.json.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from ikb_common import SKILL_DIR, load_rules, read_json, utf8_stdout

KEYS = {"source_types": "source_types", "number_sources": "number_sources", "sources_per_page": "sources_per_page",
        "excluded_publishers": "excluded_publishers"}


def compile_dir() -> Path | None:
    env = os.environ.get("COMPILE_ENTERPRISE_KNOWLEDGE_DIR")
    for p in ([Path(env)] if env else []) + [SKILL_DIR.parent / "compile-enterprise-knowledge"]:
        if (p / "assets").is_dir():
            return p
    return None


def main() -> None:
    utf8_stdout()
    mine = load_rules()["common"]
    cdir = compile_dir()
    if not cdir:
        print("没装 compile，用本 Skill 自带的规则副本。")
        return
    master = read_json(cdir / "assets" / "research-quality-rules.json")
    if master:
        master = master.get("common", master)
    else:
        raw = read_json(cdir / "assets" / "research-rules.json", {})
        master = {k: raw.get(v) for k, v in KEYS.items()}
        master["excerpt"] = {"min_chars": (raw.get("excerpt") or {}).get("min_chars")}
        master["review_days"] = (raw.get("budget") or {}).get("review_days")
    diffs = []
    for k in list(KEYS) + ["review_days"]:
        if json.dumps(mine.get(k), sort_keys=True, ensure_ascii=False) != json.dumps(master.get(k), sort_keys=True, ensure_ascii=False):
            diffs.append(k)
    if (mine.get("excerpt") or {}).get("min_chars") != (master.get("excerpt") or {}).get("min_chars"):
        diffs.append("excerpt.min_chars")
    if diffs:
        print(f"和 compile（{cdir}）不一致：{', '.join(diffs)}。以 compile 为准，改 assets/research-quality-rules.json。")
        raise SystemExit(1)
    print(f"和 compile 一致（{cdir}）。")


if __name__ == "__main__":
    main()
