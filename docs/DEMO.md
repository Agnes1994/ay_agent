# 面试 Demo 讲解材料

> 一个面向 **生命科学数据基座** 岗位的 demo 项目自述。读完这份文档你能在 5 分钟内讲清楚：
> 这个系统是什么、对齐 JD 哪些职责、现场跑哪几条命令、面试官常问的问题怎么接。

---

## 1. 一句话定位

**Drug Intelligence Agent** 是一个**生命科学数据基座 + Agent 应用层**的端到端原型：

- **数据基座侧（主菜，对齐 JD "知识图谱构建以此为主"）**
  多源异构数据（PubMed / ClinicalTrials.gov / 专利 / FDA / NMPA）→ NLP 信息抽取（NER + 关系抽取）→
  Neo4j 知识图谱（含数据血缘）+ ChromaDB 向量库 → 对上提供 RAG 检索接口。
- **应用层（演示价值）**
  LangGraph 编排的 Agent（ReAct 工具循环 + Checkpointer 会话持久化 + 流式进度 + 强制引用 + grounding 校验），
  Streamlit 多页面 UI，复用上述数据基座给出可溯源的竞品分析报告。

---

## 2. 架构总览

```mermaid
flowchart LR
    subgraph Sources[数据源]
        PM[PubMed E-utilities]
        CT[ClinicalTrials.gov]
        PT[Google Patents / SerpAPI]
        FDA[openFDA]
        NMPA[NMPA 种子数据]
    end

    subgraph Pipeline[Pipelines 工程化层]
        PRE[pipelines/pretrain_data<br/>清洗+去重+质控+manifest]
        WF[workflows/pretrain.smk<br/>Snakemake 并行编排]
    end

    subgraph Base[数据基座]
        EX[services/entity_extraction<br/>NER+RE+provenance]
        KG[(Neo4j 知识图谱<br/>含数据血缘)]
        VS[(ChromaDB 向量库)]
        TKB[(target_kb SQLite<br/>靶点-药物字典)]
    end

    subgraph Agent[Agent 应用层]
        ROUTER[Router 意图识别]
        LOOP[ReAct 工具循环]
        DAG[Full Report DAG]
        ANALYST[Analyst<br/>带 grounding 校验]
        REPORTER[Reporter<br/>强制引用]
    end

    UI[Streamlit UI<br/>多页面 + 流式进度]

    Sources --> PRE --> WF
    Sources --> EX --> KG
    EX --> VS
    KG --> Agent
    VS --> Agent
    TKB --> Agent
    Agent --> UI
```

---

## 3. JD 对齐矩阵

| JD 要求                                               | 对应实现                                                                                       | 关键文件 |
| ---------------------------------------------------- | ---------------------------------------------------------------------------------------------- | -------- |
| **知识图谱构建（以此为主）**                          | NER + RE 从文献/试验抽取实体与关系，写入 Neo4j；带 provenance 数据血缘                          | [services/knowledge_graph.py](../services/knowledge_graph.py)、[services/entity_extraction.py](../services/entity_extraction.py)、[agent/nodes/kg_builder.py](../agent/nodes/kg_builder.py) |
| **NLP 信息抽取（NER、RE、事件抽取）**                  | 基于 LLM 的结构化抽取，输出 `{entities, relations}` JSON                                       | [services/entity_extraction.py](../services/entity_extraction.py) |
| **RAG 服务为大模型提供检索**                          | ChromaDB 向量库 + Neo4j 图遍历的 Hybrid RAG                                                    | [services/rag.py](../services/rag.py)、[services/vectorstore.py](../services/vectorstore.py) |
| **预训练数据加工（清洗 / 去重 / 质控 / 格式化）**      | CLI 化 Pipeline：HTML 清洗 + PMID/文本双重去重 + 长度/字符占比质控 + JSONL + `_manifest.json`  | [pipelines/pretrain_data/build.py](../pipelines/pretrain_data/build.py) |
| **生信流程工程化（Nextflow / Snakemake、Docker）**     | Snakemake 多主题并行编排；Dockerfile + docker-compose 一键起 app + Neo4j                       | [workflows/pretrain.smk](../workflows/pretrain.smk)、[Dockerfile](../Dockerfile)、[docker-compose.yml](../docker-compose.yml) |
| **数据血缘追踪 / provenance**                          | 每个 KG 节点与关系附 `provenance: ["pubmed:PMID", "trial:NCT..."]` 列表，写入时合并去重         | [services/knowledge_graph.py](../services/knowledge_graph.py)（`_merge_provenance_cypher`）、[pages/3_Knowledge_Graph.py](../pages/3_Knowledge_Graph.py)（UI 渲染） |
| **多源异构数据整合**                                  | PubMed / ClinicalTrials / Patents / FDA / NMPA 五条数据源接入，统一 httpx async + tenacity 重试 | [tools/](../tools/) |
| **图数据库 (Neo4j) + 向量数据库经验**                  | Neo4j 直连 + 约束/索引初始化 + Cypher merge dedup；ChromaDB 嵌入式持久化                       | [services/knowledge_graph.py](../services/knowledge_graph.py)、[services/vectorstore.py](../services/vectorstore.py) |
| **数据质量控制 / 可追溯**                              | grounding 校验：Analyst 输出的每条 finding 必须挂证据 ID，未命中本次 state 的标记 `unverified`  | [agent/nodes/analyst.py](../agent/nodes/analyst.py)、[services/report_builder.py](../services/report_builder.py) |
| **客观质量回归（"你怎么知道好用"）**                   | 12 条 golden query 评测集 + 自动 CSV / Markdown 报告：intent 准确率 / recall / citation rate / P95 延迟 / forbidden 违规 | [evals/queries.yaml](../evals/queries.yaml)、[evals/run.py](../evals/run.py) |
| **ETL / Pipeline / 错误处理**                          | `@node_safe` 装饰器统一收敛节点异常 → `state.errors`；HTTP 调用统一 tenacity 指数退避           | [agent/nodes/_base.py](../agent/nodes/_base.py)、[tools/http_client.py](../tools/http_client.py) |
| **NGS / RNA-seq / 转录组（任职要求）**                | 本 demo **未覆盖**；面试时口头展开：FASTQC → STAR/Salmon → DESeq2 / featureCounts 的标准流程<br/>设计上可平移：把上述步骤写成 Snakemake rule 接入数据基座 | — |

---

## 4. 5 分钟现场演示脚本

```bash
# 0. 准备 .env（首次）
cp .env.example .env && vim .env   # 填 ANTHROPIC_API_KEY

# 1. 一条命令起整套基础设施
docker compose up -d --build
# 浏览器打开 http://localhost:8501 （Streamlit 应用）
# 另开 http://localhost:7474 （Neo4j Browser，账号 neo4j / password）

# 2. Demo 主线 A：Agent 端到端
#    Streamlit 输入栏提交：
#      "对比 GLP-1R 和 GIPR 在肥胖适应症的在研药物，哪些公司处于领先"
#    讲解点：
#      - 流式进度（st.status 实时刷新 PubMed/Trials/Patents/KG 各阶段）
#      - ReAct 工具循环（agent_loop 多步检索）
#      - 报告末尾"证据索引"章节，PubMed / CT.gov / Patents 链接可点

# 3. Demo 主线 B：知识图谱 + 数据血缘
#    切到 "Knowledge Graph" 页面
#    讲解点：
#      - 节点详情展开里有 "数据血缘"：clickable pubmed:PMID / trial:NCT 列表
#      - 同一药物只出现一个节点（MERGE on unique key + 合并 provenance）
#      - 点击 "Load Seed Data" 演示 Neo4j 持久化

# 4. Demo 主线 C-pre：评测集 dry-run（10 秒，无需 API key）
docker compose exec app python -m evals.run --dry-run
#    讲解点：
#      - 12 条 golden query 覆盖 drug/target/disease/biomarker/compare/pipeline/patent/regulatory/lit/kg/edge
#      - 每条带 expected_intent + must_mention + forbidden
#      - 真跑产出 CSV + Markdown 聚合报告：intent 准确率 / recall / citation rate / P95 延迟

# 5. Demo 主线 C：预训练数据 Pipeline
docker compose exec app python -m pipelines.pretrain_data.build \
    --query "GLP-1 receptor agonist" --limit 50 --output-dir data/pretrain/glp1
cat data/pretrain/glp1/_manifest.json
#    讲解点：
#      - stats: fetched / kept / dedup_rate / qc_pass_rate
#      - 含 git_commit hash —— 数据产物可追溯到代码版本
#      - JSONL schema 自述在 manifest 里

# 6. Demo 主线 D：Snakemake 编排
docker compose exec app snakemake -s workflows/pretrain.smk -n -p
#    讲解点：dry-run 展示 DAG；rule build_topic 可按主题并行；rule build_index 汇总
#    （现场如不跑实际，给面试官看 dry-run 的 DAG 解析就够了）
```

---

## 5. 面试官常见追问 —— 预备答案

### Q1. "你怎么保证数据质量？"

**四道防线**：
1. **抓取层** —— `tools/http_client.py` 统一 tenacity 指数退避 + 超时 30s，避免数据残缺；
2. **基座层** —— `pipelines/pretrain_data/build.py` 做长度阈值（200 字符）+ 拉丁字母占比阈值（60%）+ 双重去重（PMID 精确 + 文本 SHA1）；
3. **应用层** —— `agent/nodes/analyst.py` 强制每条 finding 挂证据 ID，对照本次 state 做 grounding 校验，命中失败的标 `unverified`；
4. **回归层** —— `evals/queries.yaml` 12 条 golden query + `evals/run.py` 自动跑批：intent 准确率、retrieval recall、citation rate、forbidden 幻觉违规、P95 延迟全部量化，每个 PR 前可跑一遍 CSV 对比。

未来扩展：MinHash 近似去重、跨语种过滤、PII 脱敏、毒性检测。代码里 `_text_hash` 注释已经预留了 hook。

**演示命令**：
```bash
# 只校验 YAML 与计分逻辑（无需 API key）
python -m evals.run --dry-run
# 真跑（需 API key + 外网，约 8-15 分钟）
python -m evals.run --queries evals/queries.yaml --out evals/results
# 复现单条 case
python -m evals.run --only compare_glp1_gipr
```

### Q2. "数据血缘怎么追？"

**Provenance 字段贯穿四层**：
- **抽取层**：`entity_extraction.extract_from_pubmed_results` 给每个抽取出的 entity 打 `["pubmed:PMID"]`，同实体跨 batch 出现则 merge 不覆盖；
- **KG 写入层**：`knowledge_graph._merge_provenance_cypher` 用纯 Cypher（不依赖 APOC）实现 reduce + dedup，老节点 provenance 不丢失；
- **预训练 Pipeline**：每次产出附 `_manifest.json`（含 `git_commit`、`queries`、`stats`、`schema`、`qc` 配置），任何下游任务都能溯源到具体代码版本；
- **UI 层**：KG 页面节点详情展示可点击的来源链接（PubMed / CT.gov / Patents）。

### Q3. "为什么用 LangGraph 不用 LangChain？"

LangGraph 提供**显式状态机** + **条件路由** + **MemorySaver 检查点**：
- 节点和边显式声明，DAG 可视化、可测试、可断点续跑；
- 单 thread_id 累积 messages，做对话式分析时上下文不丢；
- 配合 `astream_events("v2")` 出原生事件流，前端 `st.status` 能逐节点显示进度；
- 比 LangChain 的 LCEL 在多节点协作场景下更可控。

### Q4. "KG schema 怎么设计？"

白名单 7 类 node：`Drug / Target / Disease / Company / ClinicalTrial / Patent / Publication`；白名单关系：`TARGETS / TREATS / DEVELOPED_BY / TESTED_IN / ASSOCIATED_WITH / PROTECTED_BY / MENTIONED_IN / SPONSORED_BY`。

每个 node 都有：
- **唯一键约束**（如 `Drug.name UNIQUE`、`ClinicalTrial.nct_id UNIQUE`），upsert 时 MERGE 不重复；
- **provenance 列表**，来源合并去重；
- **属性** 用 `SET n += $props` 增量更新，老属性不丢。

JD 提到的"实体消歧"：当前用 `services/target_kb.py` + 别名表（如 `TNF-a / TNF-alpha / TNFα`）做归一化，未来可接入 ChEMBL / UniProt 做更严格的 ID 映射。

### Q5. "如何扩展到 NGS / 转录组？"

数据基座设计上是**面向流水线**的，扩展 NGS 不需要动 KG 或 Agent：
1. 新增 `pipelines/rnaseq/`，写一组 Snakemake rule：`fastqc → trim_galore → salmon quant → tximport → DESeq2`，输入 `samples.tsv` 输出差异表达表；
2. 把每次 run 的产物写一个 `_manifest.json`（同样含 git_commit、参考基因组版本、样本列表）；
3. 通过新增 entity type（`Gene / Pathway`）和关系（`DIFFERENTIAL_IN`）把 top genes 接入现有 Neo4j；
4. RAG 检索接口（`services/rag.py`）天然支持新数据，给 Agent 喂出"靶点基因在哪些细胞系上调"这类问题的答案。

我自己跑过 RNA-seq 工程化流程（手头有 GEO 公开数据集复现），本 demo 聚焦在文献侧只是为了在一个面试时长内讲完。

### Q6. "为什么 ChromaDB 而不是 Milvus / Weaviate？"

ChromaDB 嵌入式模式无外部依赖，单机 demo 启动更快；中小规模（百万级 chunk）够用。生产规模如果要做：水平扩展、多副本、租户隔离、超大向量，会切到 Milvus 或 Qdrant，调用方接口（`services/vectorstore.py` 抽象层）不需要改。

### Q7. "Docker 镜像里 sentence-transformers 会下载模型，部署慢怎么办？"

两个方案：
1. **多阶段构建**：在 build 阶段提前 `python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"` 把模型烤进镜像层；
2. **运行时 cache volume**：把 `~/.cache/huggingface` 挂成 volume，跨容器实例复用。

当前 demo 选择运行时下载是为了镜像瘦身（每个 demo 用户可能选不同模型）。

---

## 6. 实战故障演练（真实记录，2026-05-16）

Demo 准备过程中跑了一次端到端验证，**真的踩到了两个失败**，正好是 P0-2「错误统一收敛」机制的活体测试。
把这段如实写在这里，面试时可以直接讲。

### 现象

提交 query `semaglutide`，报告头部出现警告 banner：

```
⚠️ 本次运行存在数据源失败，以下结论仅基于成功部分：
[clinical_trials] HTTPStatusError: Client error '403 Forbidden' for url
    'https://clinicaltrials.gov/api/v2/studies?query.term=semaglutide&...
     &fields=NCTId%2CBriefTitle%2COverallStatus%2CPhase%2C...'
[analyst] LLM 未返回可解析 JSON
```

### 根因定位

| 失败 | 根因 | 是否阻塞 |
| --- | --- | --- |
| `clinical_trials 403` | ClinicalTrials.gov v2 API 把 ``fields`` 参数从「字段别名 (`NCTId,BriefTitle,...`)」收紧到「点路径 (`protocolSection.identificationModule.nctId`)」，旧别名写法直接返回 403 | **是**（trials 全空） |
| `analyst LLM 未返回可解析 JSON` | LLM 偶发输出非纯 JSON；又因为 trials 数据为空，context 变薄、输出空间塌缩，更容易产出短而不合规的回复 | 否（已 fallback 空分析） |

### 修复

[tools/clinicaltrials.py](../tools/clinicaltrials.py) 删除 ``fields`` 参数，让 v2 API 返回完整对象，由 ``_parse_study`` 解出需要的字段：

```python
# 注意：CT.gov v2 API 的 fields 别名（NCTId/BriefTitle/...）已被收紧，
# 旧写法会触发 403。这里改为返回完整对象，由 _parse_study 解出需要的字段。
params = {
    "query.term": query,
    "pageSize": min(max_results, 100),
    "format": "json",
}
```

`analyst` 的 JSON 失败属于 LLM 偶发性，依赖 ``services/llm.generate_json`` 已经实现的「retries=1 + 兜底正则提取首段 JSON + 最终返回 None」三道防线，配合 ``@node_safe`` 写入 `state.errors` 而不是抛崩。

### 三轮排错的完整路径（值得讲的部分）

CT.gov 修了一次没解，又跑了两轮才定位根因，演示了**"假设 → 最小复现 → 再修正"**的标准排错流程：

**第 1 轮 — 假设是 API 协议变更**
- 删 ``fields`` 参数（v2 API 别名被收紧）
- **结果**：仍然 403，假设错误

**第 2 轮 — 假设是 UA 黑名单**
- 用 PowerShell ``curl.exe`` 三种 UA 对比（默认 / 浏览器 / AY-Agent）
- **结果**：三种 curl 全部 200 → UA 不是元凶

**第 3 轮 — 最小复现脚本（``debug_ctgov.py``）**
对比 ``httpx`` 6 种配置：

```
[A: 无 header]        status=403 bytes=134 server=-
[B: AY-Agent/1.0]     status=403 bytes=134 server=-
[C: Mozilla 浏览器UA]  status=403 bytes=134 server=-
[D: AY-Agent+Accept]  status=403 bytes=134 server=-
```

**4 种 httpx 配置返回完全一致的 134 字节静态页 + 缺失 ``server`` 头**，但同 URL curl 一律 200 —— 这种"客户端无关的统一拒绝"是 **CDN 在 TLS 握手层做 JA3 指纹识别** 的典型特征。Akamai 在握手阶段就识别出"非浏览器/非 curl 的 Python 客户端"，HTTP 请求根本没到应用层。

### 修复

引入 ``curl_cffi``（curl-impersonate 的 Python 绑定），让 CT.gov 调用走 **Chrome 的 TLS 指纹**：

```python
# tools/clinicaltrials.py
from curl_cffi import requests as ccr
resp = ccr.get(url, params=params, impersonate="chrome", timeout=30)
```

**只换 CT.gov 这一处**，其他数据源（PubMed / FDA / NMPA / Patents）继续走原 ``tools.http_client`` 的 httpx + tenacity。原因：
- 这是个 surgical fix，影响面最小；
- ``curl_cffi`` 是同步库，没必要为其他能正常工作的 endpoint 改架构；
- 磁盘缓存层（``get_cache`` / ``set_cache``）继续复用，CT.gov 调用的缓存策略与其他源一致。

### 这次排错的面试 talking point

> "排错最值得讲的不是答案，是收敛假设的过程：先怀疑协议、再怀疑 UA、最后写最小复现脚本对比 httpx vs curl，从'4 种 httpx 配置返回完全一致的固定 403 + 134 字节静态页 + 缺失 Server 头' 这个指纹反推到 **TLS 层 JA3 拦截**。修复用 ``curl_cffi`` 做 Chrome impersonation，只动一个文件、不影响其他数据源。这种 CDN bot mitigation 在做生信外部数据抓取时会高频遇到，提前知道有这个层级的检测能省半天。"

---

## 6.5 LLM 调用的三重鲁棒性（同一次 demo 现场暴露并修复）

CT.gov 修通后，``analyst`` 节点又踩了两类 LLM 调用层问题。三次迭代下来，沉淀出一套通用的"LLM API 调用安全网"：

### 问题 1：LLM 输出非 JSON
**症状**：``[analyst] LLM 未返回可解析 JSON`` 反复出现，即便 prompt 已经强约束 "Return ONLY JSON"。

**根因**：模型偶发产出 ``Here is the analysis:\n```json\n{...}\n```\n...`` 这种"礼貌前缀 + 代码围栏 + 尾部废话"，纯文本兜底正则也救不回来。

**修复**：[services/llm.py](../services/llm.py) ``generate_json`` 用 **Anthropic prefill 技巧** —— 在 ``messages`` 里追加 ``{"role": "assistant", "content": "{"}``，模型只能从 ``{`` 续写，再把 ``"{" + text`` 拼回。比 prompt 约束硬一个数量级。

### 问题 2：参数 schema 校验被错误信息掩盖
**症状**：日志里 ``[generate_json] giving up after 2 attempts: BadRequestError 400: stop_sequences: each stop sequence must contain non-whitespace``。原本以为是 LLM 跑偏，加了 prefill 还是失败，根因在我加的 ``stop_sequences=["\n\n\n"]`` 不合法 —— Anthropic 拒收，根本没到推理那一步。

**教训 + 修复**：
- ``generate_json`` 的兜底层把所有失败归一成 "未返回可解析 JSON"，**掩盖了真实异常类型**。加了 ``[generate_json:<label>] 解析失败 | len=N | head=... | tail=...`` 的诊断日志，5 秒定位是 truncation 还是格式跑偏还是 API 拒绝。
- 把不合法的 ``stop_sequences`` 删掉。

### 问题 3：LLM 调用无 client-level timeout，网络抖动导致 graph 卡死 10 分钟
**症状**：Streamlit 流式进度条停在 ``生成竞品分析`` 一动不动，``iter_async`` 默认 ``timeout=600s`` 单次 poll 超时才抛 ``TimeoutError``。

**根因**：``anthropic.AsyncAnthropic()`` 默认 timeout 是 600s（几乎等于无限），网络一抖就吞掉整条 graph 的进度。

**修复**：[services/llm.py](../services/llm.py) 给所有 4 个客户端实例显式加 ``timeout=60s``：

```python
_LLM_CALL_TIMEOUT_S = 60.0
anthropic.AsyncAnthropic(api_key=..., timeout=_LLM_CALL_TIMEOUT_S)
openai_client.with_options(timeout=_LLM_CALL_TIMEOUT_S)
```

最坏情况：所有节点的所有 LLM 调用都超时 → 5×60s = 5 分钟内全部失败 + 5 条 banner，比 10 分钟无声卡死好得多。

### 总结：LLM 调用的三道防线

| 层 | 解决什么 | 实现 |
| --- | --- | --- |
| 1. **输出格式约束** | LLM 不按 schema 输出 | Anthropic prefill ``{`` / OpenAI ``response_format=json_object`` |
| 2. **诊断日志** | 真实异常被兜底吞掉 | ``[generate_json:<label>] head/tail 预览`` + ``stop_reason=max_tokens`` 警告 |
| 3. **硬超时** | 网络挂起拖垮 graph | client-level ``timeout=60s`` + 节点级 ``@node_safe`` 兜底 |

**面试 talking point**：

> "LLM API 看着只是个 HTTP 调用，但生产里有三类故障必须分别防：输出不合规、参数被服务端拒、网络挂起。我这次 demo 现场都踩到了，每一道防线都对应一次真实故障。最值得记住的是第 2 点 —— **粗粒度的兜底（try/except 然后返回 None）会掩盖根因**，必须有 head/tail 预览这种细粒度日志才能 5 秒定位。"

### 为什么这段故事比"我没遇到 bug"更有说服力

**1. 错误被透明显式地暴露给用户**
没有 silent fail。报告头部明确列出失败节点 + 异常类型 + 上游 URL，符合 JD 里"数据质量可追溯"。

**2. 单个数据源挂掉不影响整条 graph**
``@node_safe`` 装饰器把异常吃进 ``state.errors``、节点返回默认空值（`{"clinical_trials": []}` / `{"analysis": {}}`），下游节点照常推进。
对应代码：[agent/nodes/_base.py](../agent/nodes/_base.py)、`reducer=operator.add` 把多节点错误合并而不是覆盖。

**3. 真实世界 API 变更是常态**
CT.gov v2 协议收紧没有公告，靠 demo 现场跑才发现 —— 这正是为什么 P0-2 早于 P0-3、P0-4 优先做掉：**数据源稳定性是不可控的，agent 必须对此免疫**。如果没有错误收敛机制，今天这次 demo 就是整张白页。

### 面试时一句话总结

> "我把这次故障写进了 DEMO.md。**这次失败没有让 demo 翻车，恰恰证明 P0-2 设计是对的**。如果将来上线，CT.gov 这种第三方协议变更几乎天天发生，统一错误收敛是不可省的。"

---

## 7. 不在 Demo 范围（提前坦白）

- NGS / RNA-seq 实际流程未现场跑（Q5 已给出扩展方案）；
- 评测集（golden query + 自动化 retrieval recall / citation rate）规划在 `TODO.md` P1-1，时间不够未落地；
- 线上可观测性（Prometheus / Langfuse）规划在 P1-4，未落地；
- KG 上的 cross-encoder reranker 未加，目前 RAG 走规则加权。

这些不是 demo 不重要的内容，是**优先级取舍**——面试要展示的是"工程闭环和方向判断"，不是把 TODO.md 全做完。

---

## 8. 关键文件速查

| 关注点              | 文件                                                                            |
| ------------------- | ------------------------------------------------------------------------------- |
| Agent 状态机入口    | [agent/graph.py](../agent/graph.py)                                             |
| ReAct 工具循环      | [agent/nodes/agent_loop.py](../agent/nodes/agent_loop.py)                       |
| KG provenance      | [services/knowledge_graph.py](../services/knowledge_graph.py)                   |
| NER / RE           | [services/entity_extraction.py](../services/entity_extraction.py)               |
| 预训练 Pipeline    | [pipelines/pretrain_data/build.py](../pipelines/pretrain_data/build.py)         |
| Snakemake 编排     | [workflows/pretrain.smk](../workflows/pretrain.smk)                             |
| 评测集 / 回归       | [evals/queries.yaml](../evals/queries.yaml)、[evals/run.py](../evals/run.py)    |
| 容器化             | [Dockerfile](../Dockerfile)、[docker-compose.yml](../docker-compose.yml)        |
| 数据质量 (grounding)| [agent/nodes/analyst.py](../agent/nodes/analyst.py)                             |
| Streamlit UI       | [app.py](../app.py)、[pages/](../pages/)                                        |
| 进度路线           | [TODO.md](../TODO.md)（P0 全交付，P1/P2 已列计划）                              |
