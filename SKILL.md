---
name: build-industry-knowledge
description: 建独立的行业知识库（Obsidian）：从项目清单或行业名出发，选几家同行官网，复核、调研，定范围和专题，出大纲，再用中立来源写正式知识页并跑门禁。行业库给写文章的项目和 AI 建站养站共用。触发：建行业知识库、做行业库、按官网调研行业、行业库选题、补行业库、行业库门禁。只给单个客户库补外部知识不走本 Skill，走 enrich-external-knowledge。
---

# 建行业知识库

不依赖 compile 也能运行。需要 Python 3.10+ 和 `openpyxl`。

## 位置和边界

- 行业库：`K:\知识库\_行业库\I-xxx_<名称>行业知识库\`。注册表：`K:\知识库\_hub\registry\industry-kbs.jsonl`。`_索引.md` 由脚本生成。可用环境变量 `IKB_ROOT`、`IKB_REGISTRY` 改位置。
- 不写 `releases.jsonl`，不用发号机，不改任何客户库。
- `data/项目官网与行业清单.xlsx` 含客户名和官网，只私下分发，不上传。脚本优先读本机 `data/项目官网与行业清单.xlsx`；找不到时**先问用户这份表放在哪**，拿到路径后传给 `select_candidates.py --data "<路径>"`（也可让用户放进 `data/`，或跑 `scripts/build_project_index.py` 生成）。
- **两种来源分开：** 同行官网只用来定范围和大纲，只进 `02_调研底稿`；正式知识用中立来源。
- 行业库只放中立的技术和选型知识。客户自己的能力、型号、报价、认证、产能、质保、案例留在项目库。

## 第 0 步：选题，登记

先看是哪种入口：

| 入口 | 用户给了什么 | 做法 |
| --- | --- | --- |
| A | 一个行业主题，或说"按优先级做下一个" | `select_candidates.py topics` 看主题名 |
| B | 没给主题，要从全部项目里分 | `select_candidates.py projects`，按 [references/scope-and-outline.md](references/scope-and-outline.md) 第二节写 `_选题/分组建议.md`，给人看后再按 A 做 |
| C | 只给行业名 | 登记后填 `立项卡.json`；`core_products` 和 `markets` 没有就问人 |

```
python scripts/init_kb.py new --name "<短名>" --entry A --topic "<主行业主题>"
python scripts/select_candidates.py priority --kb I-xxx --topic "<主行业主题>"
```

## 第 1 步：定范围（AI 写，人确认一次）

在 `候选项目.json` 里把要调研的 5–8 家设成 `"selected": true`，先复核官网：

```
python scripts/site_check.py --kb I-xxx
```

按 [references/scope-and-outline.md](references/scope-and-outline.md) 第一节写 `01_范围与大纲/范围建议.md`，必须有"明确不收"。交人确认。

## 第 2 步：官网调研（AI）

按 [references/site-research.md](references/site-research.md)，以 `02_调研底稿/官网导航/` 为入口，逐家写 `02_调研底稿/官网调研/<公司>.md`，最后写 `_汇总.md`。

## 第 3 步：出大纲（AI 写，人确认一次）

按 [references/scope-and-outline.md](references/scope-and-outline.md) 第三节写 `01_范围与大纲/大纲.md`，标出 `core` 和 `brief`。确认后：

```
python scripts/init_kb.py update --kb I-xxx --status building --topics "<专题文件夹,…>" --projects "<P-xxx,…>"
```

## 第 4 步：填内容（AI）

大纲确认后直接写，不再逐个专题找人确认。开始前跑一次：

```
python scripts/web_research.py preflight
```

- 有自己的联网搜索工具就用它。没有就用 `web_research.py search "<英文关键词>" --source crossref|openalex|wiki|web`；`web` 时好时坏，搜不到就换学术来源。终端也连不上任何入口时，停下告诉用户，不要反复找工具。
- 读原文用 `web_research.py fetch <网址> --find <关键词>`，引用和数字从输出里照抄，不凭记忆写。
- **写完一页马上存**，不要攒到最后。上下文被压缩后不重读本说明和 references，看 `大纲.md`、已写的页和 `04_待补清单.md`，从没写的接着做。

按 [references/page-format.md](references/page-format.md) 写，一个专题一个专题来，先做优先级高的。每写完一个专题：

```
python scripts/gate_check.py --kb I-xxx --path "03_正式知识/<专题文件夹>"
```

硬错误必须改完。告警逐条看：要改的改，留着的在报告里说明理由。第一版全部写完后，运行 `init_kb.py update --status v1 --version v1`。

## 第 5 步：后补

`04_待补清单.md` 里有内容时，按清单补。写法同第 4 步。补完把那一行的状态改成"已补"。

## 开始前

```
python scripts/check_rules.py
```

和 compile 的调研规则不一致就告诉用户。规则以 compile 为准，不要自己改阈值。

## 不要做

- 不把同行官网写进正式页的 `sources`。
- 不整段照抄官网句子，不把某家的卖点和数字当行业事实。
- 大纲确认后不改目录结构，只加条目。
- 不翻译正文，但标题、别名和 `##` 小节标题都要中英双语。
