"""预训练数据 Pipeline —— 从 PubMed 抽取 → 清洗 → 去重 → 质控 → JSONL + manifest。

设计目标
---------
1. **可追溯**：每次产出一个 ``_manifest.json``，记录数据规模、去重率、质控通过率、
   生成时间、git commit hash、查询关键词列表，配合 JSONL 一起构成可审计的数据血缘。
2. **可重放**：只依赖项目内现有 ``tools.pubmed``，不引入新的第三方库；任何机器
   上 ``python -m pipelines.pretrain_data.build`` 都能复现同样的处理逻辑。
3. **可扩展**：清洗 / 去重 / 质控分成独立函数，未来要接入 MinHash 近似去重、
   多语种过滤、毒性过滤、PII 脱敏，只需替换对应函数。

用法
-----
::

    python -m pipelines.pretrain_data.build \\
        --query "GLP-1 receptor agonist" \\
        --limit 200 \\
        --output-dir data/pretrain

可用 ``--queries-file queries.txt`` 传入多个查询（每行一个），适合批量构建语料。
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from tools import pubmed

logger = logging.getLogger(__name__)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MULTISPACE_RE = re.compile(r"\s+")
_LETTER_RE = re.compile(r"[A-Za-z]")

MIN_ABSTRACT_LEN = 200       # 字符数下限，过短的摘要质控不通过
MIN_LETTER_RATIO = 0.6       # 拉丁字母占比下限，过滤非英文 / 乱码
DEFAULT_LIMIT = 200


def _clean_text(text: str) -> str:
    """去 HTML 标签、规范化空白、剥离首尾空格。"""
    if not text:
        return ""
    text = _HTML_TAG_RE.sub(" ", text)
    text = _MULTISPACE_RE.sub(" ", text)
    return text.strip()


def _passes_quality(text: str) -> bool:
    """简易质控：长度阈值 + 拉丁字母占比阈值。"""
    if len(text) < MIN_ABSTRACT_LEN:
        return False
    letters = len(_LETTER_RE.findall(text))
    if letters / max(len(text), 1) < MIN_LETTER_RATIO:
        return False
    return True


def _text_hash(text: str) -> str:
    """对规范化后的小写文本取 SHA1，作为近似去重的指纹。

    当前实现只做"规范化后完全相同"的精确去重；如需 fuzzy near-dup，
    可在此替换为 MinHash + LSH（datasketch 或自实现）。
    """
    normalized = _MULTISPACE_RE.sub(" ", text.lower().strip())
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()


def _extract_year(date_str: str) -> str:
    """从 ``"2024-Aug"`` / ``"2024"`` 这类字段里抽出 4 位年份。"""
    if not date_str:
        return ""
    match = re.search(r"\b(19|20)\d{2}\b", date_str)
    return match.group(0) if match else ""


def _git_commit() -> str:
    """读取当前 HEAD 的短 commit hash；若不在 git 仓库中则返回 ``"unknown"``。"""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, check=True, timeout=5,
        )
        return out.stdout.strip() or "unknown"
    except (subprocess.SubprocessError, FileNotFoundError):
        return "unknown"


async def _fetch_for_query(query: str, limit: int) -> list[dict]:
    """对单个 query 跑一次 PubMed search + fetch，失败时返回空列表。"""
    try:
        articles = await pubmed.search_and_fetch(query, max_results=limit)
        logger.info("查询 %r → 拉回 %d 条 PubMed 记录", query, len(articles))
        return articles
    except Exception as exc:
        logger.error("查询 %r 失败：%s", query, exc, exc_info=True)
        return []


def _normalize_article(article: dict, query: str) -> dict | None:
    """把 PubMed 原始记录转成预训练样本结构；abstract 为空时返回 ``None``。"""
    pmid = (article.get("pmid") or "").strip()
    abstract = _clean_text(article.get("abstract") or "")
    if not pmid or not abstract:
        return None
    return {
        "pmid": pmid,
        "title": _clean_text(article.get("title") or ""),
        "abstract": abstract,
        "mesh": list(article.get("mesh_terms") or []),
        "year": _extract_year(article.get("date") or ""),
        "journal": article.get("journal") or "",
        "source": "pubmed",
        "query": query,
        "url": article.get("url") or f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
    }


def _dedup_and_qc(records: Iterable[dict]) -> tuple[list[dict], dict]:
    """精确去重（按 PMID + 文本 SHA1）+ 质控；返回 (通过的记录, 统计字段)。"""
    seen_pmid: set[str] = set()
    seen_hash: set[str] = set()
    kept: list[dict] = []
    n_total = 0
    n_dup_pmid = 0
    n_dup_text = 0
    n_qc_fail = 0

    for rec in records:
        n_total += 1
        if rec["pmid"] in seen_pmid:
            n_dup_pmid += 1
            continue
        h = _text_hash(rec["abstract"])
        if h in seen_hash:
            n_dup_text += 1
            continue
        if not _passes_quality(rec["abstract"]):
            n_qc_fail += 1
            continue
        seen_pmid.add(rec["pmid"])
        seen_hash.add(h)
        kept.append(rec)

    stats = {
        "fetched": n_total,
        "dropped_dup_pmid": n_dup_pmid,
        "dropped_dup_text": n_dup_text,
        "dropped_qc": n_qc_fail,
        "kept": len(kept),
        "dedup_rate": round((n_dup_pmid + n_dup_text) / n_total, 4) if n_total else 0.0,
        "qc_pass_rate": round(len(kept) / n_total, 4) if n_total else 0.0,
    }
    return kept, stats


def _write_outputs(records: list[dict], stats: dict, queries: list[str], output_dir: Path) -> dict:
    """把语料写出 JSONL，附 manifest，并返回 manifest 内容。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = output_dir / "pubmed_corpus.jsonl"
    manifest_path = output_dir / "_manifest.json"

    with jsonl_path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": _git_commit(),
        "queries": queries,
        "stats": stats,
        "schema": {
            "pmid": "PubMed unique identifier",
            "title": "article title",
            "abstract": "cleaned abstract text",
            "mesh": "list of MeSH descriptors (capped at 10)",
            "year": "publication year (4 digits)",
            "journal": "journal name",
            "source": "always 'pubmed' in this pipeline",
            "query": "the PubMed query that first surfaced this record",
            "url": "permalink to PubMed entry",
        },
        "qc": {
            "min_abstract_chars": MIN_ABSTRACT_LEN,
            "min_letter_ratio": MIN_LETTER_RATIO,
            "dedup_strategy": "exact PMID + SHA1(normalized abstract); near-dup hook reserved",
        },
        "outputs": {
            "jsonl": str(jsonl_path.as_posix()),
            "records": len(records),
        },
    }

    with manifest_path.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    return manifest


async def build(queries: list[str], limit: int, output_dir: Path) -> dict:
    """主流程：抓取 → 规范化 → 去重 + 质控 → 写出 → 返回 manifest。"""
    raw_records: list[dict] = []
    for query in queries:
        articles = await _fetch_for_query(query, limit=limit)
        for art in articles:
            rec = _normalize_article(art, query=query)
            if rec is not None:
                raw_records.append(rec)

    kept, stats = _dedup_and_qc(raw_records)
    manifest = _write_outputs(kept, stats, queries, output_dir)
    return manifest


def _load_queries(args: argparse.Namespace) -> list[str]:
    queries: list[str] = []
    if args.queries_file:
        path = Path(args.queries_file)
        if not path.exists():
            raise FileNotFoundError(f"queries file not found: {path}")
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                queries.append(line)
    if args.query:
        queries.extend(args.query)
    if not queries:
        # 默认演示查询：覆盖 GLP-1 与 EGFR 两个常见靶点
        queries = ["GLP-1 receptor agonist", "EGFR inhibitor non-small cell lung cancer"]
    return queries


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="构建用于生物大模型预训练 / RAG 的 PubMed 语料 JSONL（含 manifest）。",
    )
    parser.add_argument(
        "--query", action="append", default=None,
        help="PubMed 查询词，可重复传入多次；与 --queries-file 可叠加。",
    )
    parser.add_argument(
        "--queries-file", default=None,
        help="逐行存放查询词的文本文件路径。",
    )
    parser.add_argument(
        "--limit", type=int, default=DEFAULT_LIMIT,
        help=f"每个 query 拉取的最大记录数，默认 {DEFAULT_LIMIT}。",
    )
    parser.add_argument(
        "--output-dir", default="data/pretrain",
        help="输出目录，默认 data/pretrain。",
    )
    parser.add_argument(
        "--log-level", default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="日志级别，默认 INFO。",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    queries = _load_queries(args)
    output_dir = Path(args.output_dir)

    logger.info("开始构建预训练语料：queries=%s, limit=%d, output=%s", queries, args.limit, output_dir)
    manifest = asyncio.run(build(queries=queries, limit=args.limit, output_dir=output_dir))
    logger.info(
        "完成：fetched=%d kept=%d dedup_rate=%.2f%% qc_pass_rate=%.2f%%",
        manifest["stats"]["fetched"],
        manifest["stats"]["kept"],
        manifest["stats"]["dedup_rate"] * 100,
        manifest["stats"]["qc_pass_rate"] * 100,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
