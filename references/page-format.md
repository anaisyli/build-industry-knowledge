# 正式知识页怎么写（第 4 步，AI）

## 一、放哪

| 文件夹 | 放什么 |
| --- | --- |
| `03_正式知识/00_行业概况/` | 行业概况、客户类型、市场区域（`page_type: overview`） |
| `03_正式知识/10_通用/` | 选型、结构、材料、性能、制造、安装维护等跨专题内容 |
| `03_正式知识/20_专题-<名称>/` | 一个专题一个文件夹 |
| `03_正式知识/80_标准与市场/<市场>.md` | 一个市场一页（`page_type: standard`） |
| `03_正式知识/90_术语表.md` | 中英术语对照（`page_type: glossary`） |

文件名：`<中文名>.md`。一个主题一页。

## 二、页头

```yaml
---
title: 铝包木门窗 / Aluminum-clad Wood Windows
aliases: [铝包木窗, 铝木复合门窗, aluminum clad wood window, alu-clad timber window]
industry_kb: I-001
topic: 20_专题-建筑外窗与外门
page_type: core          # core / brief / overview / standard / glossary
markets: [global]        # global / EU / North America / Australia …
status: 待抽检
sources:
  - url: https://www.example-association.org/...
    publisher: <发布方>
    type: association     # standard / association / government / academic / media / reference
    excerpt: 02_调研底稿/来源摘录/S001.md
linked_projects: [P-xxx]
updated: 2026-12-24
---
```

- `title` 加 `aliases` 必须中英都有。写作时按标题和别名选页，搜索时标题和别名命中的分数比正文高。
- `sources` 只能是**事实来源**。`competitor-exclusions.json` 里的域名（同行官网），以及 `manufacturer / brand / distributor / marketplace / forum / ai` 这几类来源，都不能用。

## 三、正文

- **语言**：搜到什么语言就原文保留，不翻译。
- **`##` 小节标题中英双语**，例：`## 结构与组成 / Structure`。写作时 AI 只看得到小节名，看不到正文。
- **开头一句话**：说明这是什么、用在哪。
- **只写中立知识**：不写哪家公司的能力、型号、价格、案例；不写"我们 / our factory / MOQ / contact us"。
- **数字**：参数、等级、寿命这类数字至少要有 2 个来源，并在 `80_标准与市场` 里写明是哪个市场、哪个标准、哪一版。
- **出处**：要点后标〔n〕，对应 `sources` 的顺序；原文摘录放 `02_调研底稿/来源摘录/`，一段完整的话，至少 80 字。

## 四、篇幅（T 型第一版）

| page_type | 篇幅 | 要有 |
| --- | --- | --- |
| `core` | 2–4 KB（中文约 700–1,300 字） | 对比表、选型边界（什么情况用 / 不用）、常见问题或失效原因 |
| `brief` | 300–500 字 | 一句话说明、主要类型或用途、出处 |
| `overview` / `standard` / `glossary` | 按需 | |

## 五、写完跑门禁

```
python scripts/gate_check.py --kb I-xxx [--path 03_正式知识/20_专题-…]
```

- ❌ 硬错误必须改：来源是同行官网、来源类型不允许、缺字段、标题和别名不是双语。
- ⚠ 告警看一眼再定：正文出现同行名称、疑似型号、和官网调研底稿连续重合、营销话术、小节标题不是双语、数字来源不够、篇幅不对。
- 写"竞争情况"时提到头部品牌是正常的，告警可以留着；但不要照抄官网句子。
