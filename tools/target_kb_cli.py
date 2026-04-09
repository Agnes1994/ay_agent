"""CLI for initializing and maintaining the local Target KB (SQLite).

Usage examples:
  python -m tools.target_kb_cli init --seed data/seed/glp1_targets.json
  python -m tools.target_kb_cli stats
  python -m tools.target_kb_cli search GPR43
  python -m tools.target_kb_cli add-target --name GPR43 --gene-symbol FFAR2 --full-name "Free fatty acid receptor 2"
  python -m tools.target_kb_cli add-alias --alias FFAR2 --target GPR43
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from config.settings import settings
from services import target_kb


def _cmd_init(args: argparse.Namespace) -> int:
    target_kb.ensure_initialized(seed_path=args.seed)
    print(f"OK: initialized target KB at {settings.target_kb_path}")
    return 0


def _cmd_stats(args: argparse.Namespace) -> int:
    target_kb.ensure_initialized(seed_path=args.seed)

    # Use direct sqlite read to avoid adding more APIs; keep it simple.
    import sqlite3

    conn = sqlite3.connect(settings.target_kb_path)
    try:
        t_cnt = conn.execute("SELECT COUNT(1) FROM targets").fetchone()[0]
        a_cnt = conn.execute("SELECT COUNT(1) FROM aliases").fetchone()[0]
    finally:
        conn.close()

    print(json.dumps({"db": settings.target_kb_path, "targets": t_cnt, "aliases": a_cnt}, ensure_ascii=False))
    return 0


def _cmd_search(args: argparse.Namespace) -> int:
    target_kb.ensure_initialized(seed_path=args.seed)
    results = target_kb.search_targets(args.query, limit=args.limit)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


def _cmd_add_target(args: argparse.Namespace) -> int:
    target_kb.ensure_initialized(seed_path=args.seed)
    extra = None
    if args.extra_json:
        extra = json.loads(args.extra_json)
    elif args.extra_file:
        extra = json.loads(Path(args.extra_file).read_text(encoding="utf-8"))

    target_kb.upsert_target(
        {
            "name": args.name,
            "full_name": args.full_name or "",
            "gene_symbol": args.gene_symbol or "",
            "uniprot_id": args.uniprot_id or "",
            "target_type": args.target_type or "",
            "description": args.description or "",
            "extra": extra,
        }
    )
    print(f"OK: upserted target {args.name}")
    return 0


def _cmd_add_alias(args: argparse.Namespace) -> int:
    target_kb.ensure_initialized(seed_path=args.seed)
    target_kb.upsert_alias(args.alias, args.target)
    print(f"OK: alias {args.alias} -> {args.target}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="target-kb", description="Local Target KB (SQLite) maintenance CLI")
    p.add_argument(
        "--seed",
        default="data/seed/glp1_targets.json",
        help="Seed JSON to import when DB is empty (default: data/seed/glp1_targets.json)",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("init", help="Create DB schema and import seed if DB is empty")
    sp.set_defaults(func=_cmd_init)

    sp = sub.add_parser("stats", help="Print DB counts (targets, aliases)")
    sp.set_defaults(func=_cmd_stats)

    sp = sub.add_parser("search", help="Search targets by keyword")
    sp.add_argument("query", help="Search term (name/full_name/gene_symbol)")
    sp.add_argument("--limit", type=int, default=10)
    sp.set_defaults(func=_cmd_search)

    sp = sub.add_parser("add-target", help="Upsert a target into the KB")
    sp.add_argument("--name", required=True)
    sp.add_argument("--full-name", default="")
    sp.add_argument("--gene-symbol", default="")
    sp.add_argument("--uniprot-id", default="")
    sp.add_argument("--target-type", default="")
    sp.add_argument("--description", default="")
    sp.add_argument("--extra-json", default="", help="Raw JSON string for extra fields")
    sp.add_argument("--extra-file", default="", help="Path to JSON file for extra fields")
    sp.set_defaults(func=_cmd_add_target)

    sp = sub.add_parser("add-alias", help="Add/replace an alias mapping")
    sp.add_argument("--alias", required=True, help="Alias text (e.g. FFAR2)")
    sp.add_argument("--target", required=True, help="Canonical target name (e.g. GPR43)")
    sp.set_defaults(func=_cmd_add_alias)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())

