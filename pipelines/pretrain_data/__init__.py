"""预训练数据 Pipeline：从 PubMed 抽取 → 清洗 → 去重 → 质控 → JSONL + manifest。

入口：``python -m pipelines.pretrain_data.build --query "..." --limit 200``
"""
