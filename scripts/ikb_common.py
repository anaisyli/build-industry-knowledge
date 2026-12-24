"""Shared helpers for build-industry-knowledge: paths, registry with lock, frontmatter, small IO."""
from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Iterator

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_ROOT = Path(os.environ.get("IKB_ROOT", r"K:\知识库\_行业库"))
DEFAULT_REGISTRY = Path(os.environ.get("IKB_REGISTRY", r"K:\知识库\_hub\registry\industry-kbs.jsonl"))
DEFAULT_PRIORITY_XLSX = Path(os.environ.get("IKB_PRIORITY_XLSX", r"D:\测试反馈\测试反馈\项目行业分组明细与行业知识库优先级_20261104.xlsx"))
DEFAULT_PROJECTS_XLSX = Path(os.environ.get("IKB_PROJECTS_XLSX", r"D:\测试反馈\测试反馈\1029 知识库_分组项目清单 v5.xlsx"))

KB_DIRS = [
    "01_范围与大纲",
    "02_调研底稿/官网调研",
    "02_调研底稿/官网导航",
    "02_调研底稿/来源摘录",
    "03_正式知识/00_行业概况",
    "03_正式知识/10_通用",
    "03_正式知识/80_标准与市场",
]
ID_RE = re.compile(r"^I-(\d{3,4})$")
CJK = re.compile(r"[\u4e00-\u9fff]")
LATIN = re.compile(r"[A-Za-z]{2,}")


def utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8")


def today() -> str:
    return dt.date.today().isoformat()


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def load_rules() -> dict[str, Any]:
    return read_json(SKILL_DIR / "assets" / "research-quality-rules.json", {})


def is_bilingual(text: str) -> bool:
    return bool(CJK.search(text)) and bool(LATIN.search(text))


def safe_name(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|\r\n]+', "_", text).strip(" ._") or "未命名"


def domain_of(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    if "://" not in url:
        url = "http://" + url
    host = re.sub(r"^[a-z]+://", "", url, flags=re.I).split("/")[0].split(":")[0].lower()
    return host[4:] if host.startswith("www.") else host


# ---------------------------------------------------------------- registry

@contextlib.contextmanager
def file_lock(target: Path, timeout: float = 15.0) -> Iterator[None]:
    lock = target.with_suffix(target.suffix + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + timeout
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()} {now()}".encode())
            os.close(fd)
            break
        except FileExistsError:
            if time.time() > deadline:
                raise SystemExit(f"注册表被占用：{lock}。确认没有别人在用后，删除这个 .lock 文件再试。")
            time.sleep(0.3)
    try:
        yield
    finally:
        with contextlib.suppress(FileNotFoundError):
            lock.unlink()


def registry_records(registry: Path) -> dict[str, dict[str, Any]]:
    """Append-only jsonl; the last line for an id wins."""
    latest: dict[str, dict[str, Any]] = {}
    if registry.exists():
        for line in registry.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if ID_RE.match(str(rec.get("industry_id", ""))):
                latest[rec["industry_id"]] = {**latest.get(rec["industry_id"], {}), **rec}
    return latest


def append_registry(registry: Path, record: dict[str, Any]) -> None:
    registry.parent.mkdir(parents=True, exist_ok=True)
    with registry.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def next_id(records: dict[str, dict[str, Any]]) -> str:
    nums = [int(ID_RE.match(k).group(1)) for k in records]
    return f"I-{(max(nums) + 1 if nums else 1):03d}"


def resolve_kb(kb: str, registry: Path = DEFAULT_REGISTRY) -> Path:
    """Accept a folder path or an I-xxx id."""
    if ID_RE.match(kb):
        rec = registry_records(registry).get(kb)
        if not rec:
            raise SystemExit(f"注册表里没有 {kb}：{registry}")
        return Path(rec["path"])
    path = Path(kb)
    if not path.is_dir():
        raise SystemExit(f"找不到行业库文件夹：{kb}")
    return path


def kb_id(kb_dir: Path) -> str:
    match = re.match(r"^(I-\d{3,4})", kb_dir.name)
    return match.group(1) if match else ""


# ---------------------------------------------------------------- frontmatter

def _scalar(value: str) -> Any:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        return [_scalar(v) for v in re.split(r",\s*", inner)] if inner else []
    return value


def _mini_yaml(text: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    key = None
    current: dict[str, Any] | None = None
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        line = raw.strip()
        if indent == 0 and ":" in line:
            key, _, value = line.partition(":")
            key = key.strip()
            data[key] = _scalar(value) if value.strip() else []
            current = None
        elif line.startswith("- ") and key is not None:
            item = line[2:].strip()
            if not isinstance(data[key], list):
                data[key] = []
            if re.match(r"^[\w\-]+:\s", item + " ") and not item.startswith("http"):
                k, _, v = item.partition(":")
                current = {k.strip(): _scalar(v)}
                data[key].append(current)
            else:
                current = None
                data[key].append(_scalar(item))
        elif current is not None and ":" in line:
            k, _, v = line.partition(":")
            current[k.strip()] = _scalar(v)
    return data


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    head, body = text[3:end], text[end + 4:].lstrip("\r\n")
    try:
        import yaml  # type: ignore
        data = yaml.safe_load(head) or {}
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = _mini_yaml(head)
    return data, body
