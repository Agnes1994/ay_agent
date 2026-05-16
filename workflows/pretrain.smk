# Snakemake workflow：批量构建多主题 PubMed 预训练语料并合并 manifest
#
# 设计理念
# --------
# 单次 ``python -m pipelines.pretrain_data.build`` 已经能跑出一个主题的语料；
# 在真实数据基座建设里我们要的是 **并行 + 可重入 + 可观察** 的批处理。把每个主题
# 当成一条独立的 rule，Snakemake 会自动按 DAG 调度，失败可断点续跑，配合
# ``--cores N`` 即可在单机或 K8s 上扩缩容；切到 Nextflow 时也是同样的 rule 思路。
#
# 用法
# -----
# 1. 全量构建（默认 3 个主题）：
#       snakemake -s workflows/pretrain.smk --cores 3
#
# 2. 只构建单个主题：
#       snakemake -s workflows/pretrain.smk --cores 1 \
#           data/pretrain/glp1/_manifest.json
#
# 3. dry-run 查看 DAG：
#       snakemake -s workflows/pretrain.smk -n -p
#
# 输出结构
# ---------
# data/pretrain/
#   ├── glp1/          {pubmed_corpus.jsonl, _manifest.json}
#   ├── egfr/          {pubmed_corpus.jsonl, _manifest.json}
#   ├── pd1/           {pubmed_corpus.jsonl, _manifest.json}
#   └── _index.json    （所有主题 manifest 的合并索引，含数据血缘）

from pathlib import Path

# ---------- 配置区：主题名 -> PubMed 查询 ----------
TOPICS = {
    "glp1": "GLP-1 receptor agonist",
    "egfr": "EGFR inhibitor non-small cell lung cancer",
    "pd1":  "PD-1 checkpoint inhibitor immunotherapy",
}

PRETRAIN_LIMIT = config.get("limit", 200)
OUTPUT_ROOT = Path(config.get("output_root", "data/pretrain"))


# ---------- 默认目标：合并索引 + 所有主题语料 ----------
rule all:
    input:
        OUTPUT_ROOT / "_index.json",


# ---------- 每个主题独立 rule：抓取 + 清洗 + 去重 + 质控 ----------
rule build_topic:
    output:
        manifest = OUTPUT_ROOT / "{topic}" / "_manifest.json",
        jsonl    = OUTPUT_ROOT / "{topic}" / "pubmed_corpus.jsonl",
    params:
        query = lambda wc: TOPICS[wc.topic],
        limit = PRETRAIN_LIMIT,
        outdir = lambda wc: str((OUTPUT_ROOT / wc.topic).as_posix()),
    log:
        OUTPUT_ROOT / "{topic}" / "build.log",
    shell:
        r"""
        python -m pipelines.pretrain_data.build \
            --query "{params.query}" \
            --limit {params.limit} \
            --output-dir "{params.outdir}" \
            --log-level INFO 2>&1 | tee "{log}"
        """


# ---------- 汇总索引：合并所有主题 manifest 形成顶层血缘文件 ----------
rule build_index:
    input:
        manifests = expand(str(OUTPUT_ROOT / "{topic}" / "_manifest.json"), topic=list(TOPICS.keys())),
    output:
        index = OUTPUT_ROOT / "_index.json",
    run:
        import json
        from datetime import datetime, timezone

        topics_info = []
        total_kept = 0
        total_fetched = 0
        for topic, manifest_path in zip(TOPICS.keys(), input.manifests):
            with open(manifest_path, "r", encoding="utf-8") as f:
                m = json.load(f)
            stats = m.get("stats", {})
            total_kept += stats.get("kept", 0)
            total_fetched += stats.get("fetched", 0)
            topics_info.append({
                "topic": topic,
                "query": TOPICS[topic],
                "manifest": manifest_path,
                "stats": stats,
                "generated_at": m.get("generated_at"),
                "git_commit": m.get("git_commit"),
            })

        index = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "topics": topics_info,
            "totals": {
                "topics": len(TOPICS),
                "fetched": total_fetched,
                "kept": total_kept,
            },
        }
        with open(output.index, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=2)
