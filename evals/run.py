"""评测运行器 —— 批量跑 golden query，输出 CSV + Markdown summary。

指标
----
- ``intent_match``        ：Agent 路由出的 intent 是否等于 ``expected_intent``
- ``recall``              ：``must_mention`` 中有多少 token 在最终 state（含 report_markdown）中被命中
- ``citation_rate``       ：Analyst 输出的 finding 里 grounded（``unverified==False``）占比
- ``forbidden_hits``      ：``forbidden`` 列表里命中的项数（理想为 0）
- ``latency_sec``         ：单条 query 端到端耗时
- ``errors``              ：``state["errors"]`` 中的节点级异常计数
- ``status``              ：``ok`` / ``timeout`` / ``error``

输出
----
- ``<out>/run_<timestamp>.csv``     每条 query 一行
- ``<out>/run_<timestamp>.md``      聚合 summary（适合贴 PR / 面试展示）

典型用法
--------
::

    # 真跑（需 API key 与外网）
    python -m evals.run --queries evals/queries.yaml --out evals/results

    # 只校验 YAML 与计分逻辑，不调 Agent
    python -m evals.run --queries evals/queries.yaml --dry-run

    # 只跑指定 case
    python -m evals.run --queries evals/queries.yaml --only drug_semaglutide,compare_glp1_gipr
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import yaml  # PyYAML 已通过 chromadb 间接安装；显式 import 以便清晰报错
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "缺少 PyYAML：pip install pyyaml（chromadb 通常已经引入了 PyYAML，此分支兜底）"
    ) from exc

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 180  # 单条 query 最长 3 分钟，避免外网卡死拖垮整批


# ---------------------------------------------------------------------------
# YAML 加载与基本校验
# ---------------------------------------------------------------------------

def load_queries(path: Path) -> list[dict[str, Any]]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    items = raw.get("queries") or []
    if not isinstance(items, list) or not items:
        raise ValueError(f"queries YAML 为空或格式错误：{path}")
    seen_ids: set[str] = set()
    cleaned: list[dict[str, Any]] = []
    for i, q in enumerate(items):
        qid = (q.get("id") or f"q_{i:02d}").strip()
        if qid in seen_ids:
            raise ValueError(f"重复的 id：{qid}")
        seen_ids.add(qid)
        cleaned.append({
            "id": qid,
            "query": (q.get("query") or "").strip(),
            "query_type": (q.get("query_type") or "").strip(),
            "expected_intent": (q.get("expected_intent") or "").strip(),
            "must_mention": list(q.get("must_mention") or []),
            "forbidden": list(q.get("forbidden") or []),
            "notes": (q.get("notes") or "").strip(),
        })
    return cleaned


# ---------------------------------------------------------------------------
# 指标计算
# ---------------------------------------------------------------------------

def _state_haystack(state: dict) -> str:
    """把 state 的若干可读字段拼成一个大字符串，用于子串匹配。"""
    parts: list[str] = []
    parts.append(state.get("report_markdown") or "")
    parts.extend(state.get("drug_names") or [])
    parts.extend(state.get("targets") or [])
    for art in state.get("pubmed_results") or []:
        parts.append(art.get("pmid") or "")
        parts.append(art.get("title") or "")
    for tr in state.get("clinical_trials") or []:
        parts.append(tr.get("nct_id") or "")
        parts.append(tr.get("title") or "")
        parts.append(tr.get("sponsor") or "")
    for pat in state.get("patent_results") or []:
        parts.append(pat.get("patent_id") or "")
        parts.append(pat.get("title") or "")
        parts.append(pat.get("assignee") or "")
    for fda in state.get("fda_approvals") or []:
        parts.append(json.dumps(fda, ensure_ascii=False))
    return "\n".join(p for p in parts if p)


def _recall(must_mention: list[str], haystack: str) -> tuple[float, list[str]]:
    if not must_mention:
        return 1.0, []
    hay = haystack.lower()
    missing = [m for m in must_mention if m.lower() not in hay]
    hit = len(must_mention) - len(missing)
    return hit / len(must_mention), missing


def _forbidden_hits(forbidden: list[str], haystack: str) -> list[str]:
    if not forbidden:
        return []
    hay = haystack.lower()
    return [f for f in forbidden if f.lower() in hay]


def _citation_rate(analysis: dict | None) -> tuple[float, int, int]:
    """从 analysis 中数 finding 与 grounded finding 比例。"""
    if not isinstance(analysis, dict):
        return 0.0, 0, 0
    total = 0
    grounded = 0
    for key in ("competitive_landscape", "opportunities", "risks", "key_findings"):
        items = analysis.get(key) or []
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            total += 1
            if not it.get("unverified", True):
                grounded += 1
    if total == 0:
        return 0.0, 0, 0
    return grounded / total, grounded, total


# ---------------------------------------------------------------------------
# 单条 case 执行
# ---------------------------------------------------------------------------

async def _run_one(case: dict, timeout: float) -> dict[str, Any]:
    """跑一条 case，捕获所有异常，永远返回一个完整记录字典。"""
    from agent.graph import run_agent  # 延迟导入：dry-run 无需依赖 LangGraph

    t0 = time.perf_counter()
    status = "ok"
    state: dict = {}
    err_msg = ""
    try:
        state = await asyncio.wait_for(
            run_agent(
                query=case["query"],
                query_type=case["query_type"],
                force_intent=case.get("force_intent", ""),
            ),
            timeout=timeout,
        )
    except asyncio.TimeoutError:
        status = "timeout"
        err_msg = f"timeout after {timeout}s"
    except Exception as exc:  # noqa: BLE001
        status = "error"
        err_msg = f"{type(exc).__name__}: {exc}"
    latency = time.perf_counter() - t0

    haystack = _state_haystack(state)
    recall, missing = _recall(case["must_mention"], haystack)
    forbidden = _forbidden_hits(case["forbidden"], haystack)
    cite_rate, grounded, total = _citation_rate(state.get("analysis"))

    return {
        "id": case["id"],
        "query": case["query"],
        "expected_intent": case["expected_intent"],
        "actual_intent": state.get("intent") or "",
        "intent_match": int(bool(case["expected_intent"]) and state.get("intent") == case["expected_intent"]),
        "recall": round(recall, 4),
        "missing": ";".join(missing),
        "citation_rate": round(cite_rate, 4),
        "grounded_findings": grounded,
        "total_findings": total,
        "forbidden_hits": ";".join(forbidden),
        "errors": len(state.get("errors") or []),
        "latency_sec": round(latency, 2),
        "status": status,
        "error_msg": err_msg,
    }


# ---------------------------------------------------------------------------
# 报告输出
# ---------------------------------------------------------------------------

CSV_FIELDS = [
    "id", "query", "expected_intent", "actual_intent", "intent_match",
    "recall", "missing", "citation_rate", "grounded_findings", "total_findings",
    "forbidden_hits", "errors", "latency_sec", "status", "error_msg",
]


def _write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in CSV_FIELDS})


def _aggregate(rows: list[dict]) -> dict:
    n = len(rows)
    if not n:
        return {}
    oks = [r for r in rows if r["status"] == "ok"]
    return {
        "total": n,
        "ok": len(oks),
        "timeout": sum(1 for r in rows if r["status"] == "timeout"),
        "error": sum(1 for r in rows if r["status"] == "error"),
        "intent_accuracy": round(sum(r["intent_match"] for r in rows) / n, 4),
        "avg_recall": round(sum(r["recall"] for r in rows) / n, 4),
        "avg_citation_rate": round(sum(r["citation_rate"] for r in rows) / n, 4),
        "forbidden_violations": sum(1 for r in rows if r["forbidden_hits"]),
        "avg_latency_sec": round(sum(r["latency_sec"] for r in rows) / n, 2),
        "p95_latency_sec": round(sorted(r["latency_sec"] for r in rows)[max(0, int(0.95 * n) - 1)], 2),
    }


def _write_markdown(rows: list[dict], agg: dict, path: Path, queries_path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [
        f"# Agent 评测报告",
        "",
        f"- 评测集：`{queries_path.as_posix()}`",
        f"- 生成时间：{datetime.now(timezone.utc).isoformat()}",
        f"- case 数：**{agg.get('total', 0)}**（ok={agg.get('ok', 0)} / timeout={agg.get('timeout', 0)} / error={agg.get('error', 0)}）",
        "",
        "## 聚合指标",
        "",
        f"| 指标 | 值 |",
        f"| --- | --- |",
        f"| Intent 准确率 | {agg.get('intent_accuracy', 0) * 100:.1f}% |",
        f"| 平均 Recall（must_mention 命中率） | {agg.get('avg_recall', 0) * 100:.1f}% |",
        f"| 平均 Citation Rate（grounded finding 占比） | {agg.get('avg_citation_rate', 0) * 100:.1f}% |",
        f"| Forbidden 违规 case 数 | {agg.get('forbidden_violations', 0)} |",
        f"| 平均延迟 | {agg.get('avg_latency_sec', 0):.2f} s |",
        f"| P95 延迟 | {agg.get('p95_latency_sec', 0):.2f} s |",
        "",
        "## 单条结果",
        "",
        "| id | intent | recall | citation | forbidden | latency | status |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        intent_cell = (
            f"{r['actual_intent']} ✓" if r["intent_match"]
            else f"{r['actual_intent']} ✗ (want {r['expected_intent']})"
        )
        forbidden_cell = r["forbidden_hits"] or "—"
        lines.append(
            f"| `{r['id']}` | {intent_cell} | {r['recall'] * 100:.0f}% | "
            f"{r['citation_rate'] * 100:.0f}% | {forbidden_cell} | "
            f"{r['latency_sec']:.1f}s | {r['status']} |"
        )

    # 失败明细
    bad = [r for r in rows if r["status"] != "ok" or r["forbidden_hits"] or r["recall"] < 0.6]
    if bad:
        lines += ["", "## 需要关注的 case", ""]
        for r in bad:
            lines += [
                f"### `{r['id']}` — {r['query']}",
                f"- status: **{r['status']}** {('— ' + r['error_msg']) if r['error_msg'] else ''}",
                f"- recall: {r['recall'] * 100:.0f}% （missing：{r['missing'] or '—'}）",
                f"- forbidden_hits: {r['forbidden_hits'] or '—'}",
                "",
            ]

    path.write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="跑 golden query 评测，输出 CSV + Markdown summary。")
    parser.add_argument("--queries", default="evals/queries.yaml", help="YAML 评测集路径")
    parser.add_argument("--out", default="evals/results", help="输出目录")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="单条 case 超时秒数")
    parser.add_argument(
        "--only", default="",
        help="只跑指定 id（逗号分隔），便于复现单条问题",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="只校验 YAML 与计分函数，不调用 Agent",
    )
    parser.add_argument(
        "--log-level", default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    return parser


async def _main_async(args: argparse.Namespace) -> int:
    queries_path = Path(args.queries)
    cases = load_queries(queries_path)
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        cases = [c for c in cases if c["id"] in wanted]
        if not cases:
            logger.error("--only 未匹配任何 case：%s", wanted)
            return 2

    if args.dry_run:
        logger.info("dry-run：加载 %d 条 case 校验通过；未调用 Agent。", len(cases))
        for c in cases:
            logger.info("  - %-22s intent=%-13s recall_keys=%d forbidden=%d",
                        c["id"], c["expected_intent"], len(c["must_mention"]), len(c["forbidden"]))
        return 0

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(args.out)
    csv_path = out_dir / f"run_{timestamp}.csv"
    md_path = out_dir / f"run_{timestamp}.md"

    rows: list[dict] = []
    for i, case in enumerate(cases, 1):
        logger.info("[%d/%d] %s — %s", i, len(cases), case["id"], case["query"][:60])
        row = await _run_one(case, timeout=args.timeout)
        rows.append(row)
        logger.info(
            "  → intent=%s match=%s recall=%.0f%% cite=%.0f%% lat=%.1fs status=%s",
            row["actual_intent"], bool(row["intent_match"]),
            row["recall"] * 100, row["citation_rate"] * 100,
            row["latency_sec"], row["status"],
        )

    agg = _aggregate(rows)
    _write_csv(rows, csv_path)
    _write_markdown(rows, agg, md_path, queries_path)
    logger.info("CSV → %s", csv_path)
    logger.info("Markdown → %s", md_path)
    logger.info(
        "聚合：intent=%.1f%% recall=%.1f%% cite=%.1f%% forbidden=%d p95=%.1fs",
        agg["intent_accuracy"] * 100, agg["avg_recall"] * 100,
        agg["avg_citation_rate"] * 100, agg["forbidden_violations"],
        agg["p95_latency_sec"],
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    sys.exit(main())
