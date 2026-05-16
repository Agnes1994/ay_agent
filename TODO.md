# Drug Intelligence Agent — 升级路线 TODO

> 目标：把当前"固定 DAG 数据流水线 + Streamlit 多页面"改造成一个真正可用的 agent（自主工具调用、可追溯、可评测、可运维）。
> 每个任务尽量自包含，按顺序交付，每完成一项请：① 跑通 `streamlit run app.py` 冒烟一次；② 提一个 conventional commit。
> 优先级：P0 = 决定能不能用；P1 = 决定好不好用；P2 = 决定能不能长期维护。

## 进度概览

- [x] **P0-1** MemorySaver + thread_id + messages 累积 — `7c2b140`
- [x] **P0-2** `@node_safe` + tenacity 重试 + errors reducer + 错误 banner — `88daf85`
- [x] **P0-3** 强制 evidence + `generate_json` + grounding 校验 + 证据索引 — `37c07e3`
- [x] **P0-4** `run_agent_stream` + `iter_async` + Streamlit `st.status` — `cc5a1f9`
- [x] **P0-5** `tools_spec.py` + `agent_loop.py` ReAct 循环 + `deep_research` intent — `e1ddd99`
- [x] **P1-1** 评测集（demo 冲刺提前，12 条 golden query + CSV/MD 报告） — `evals/queries.yaml`、`evals/run.py`
- [ ] P1-2 检索质量（保留，未做）
- [ ] P1-3 速率限制（保留，未做）
- [ ] P1-4 可观测性（保留，未做）
- [x] **P1-5** KG schema 白名单 + provenance 数据血缘（demo 冲刺提前） — see `services/knowledge_graph.py`
- [ ] P2-1 测试基础设施（保留）
- [x] **P2-2** Docker + docker-compose（demo 冲刺提前） — `Dockerfile`、`docker-compose.yml`
- [ ] P2-3 产品层（保留）

### Demo 冲刺新增（面向 JD：生命科学数据基座工程师）

- [x] **D-0** Golden Query 评测集 + 自动报告 — `evals/queries.yaml`、`evals/run.py`
  - 12 条覆盖 drug/target/disease/biomarker/compare/pipeline/patent/regulatory/lit/kg/edge
  - 指标：intent 准确率 / recall / citation rate / P95 延迟 / forbidden 违规
- [x] **D-1** 预训练数据 mini Pipeline — `pipelines/pretrain_data/build.py`
  - 清洗 + PMID/文本双重去重 + 长度/字符占比质控 + JSONL + `_manifest.json`（含 git_commit）
- [x] **D-2** Snakemake 编排 — `workflows/pretrain.smk`
  - 多主题（GLP-1 / EGFR / PD-1）并行 + 顶层 `_index.json` 汇总血缘
- [x] **D-3** KG provenance UI — `pages/3_Knowledge_Graph.py`
  - 节点详情展示可点击的来源链接（PubMed / CT.gov / Patents）
- [x] **D-4** 面试讲解材料 — `docs/DEMO.md`
  - 架构图 + JD 对齐矩阵 + 5 分钟演示脚本 + 7 个常见追问预备答案

> P0 + Demo 冲刺已全部交付。建议用 `docker compose up -d --build` 实跑一次端到端，重点验证：
> 1. 全量搜索的 `st.status` 阶段事件可见；
> 2. 报告末尾出现"证据索引" section，PubMed / CT.gov / Patents 链接可点；
> 3. KG 页面节点详情展示 provenance 可点击来源；
> 4. `python -m pipelines.pretrain_data.build --limit 50` 产出 JSONL + manifest；
> 5. 输入开放对比类 query（如"对比 GLP-1R 和 GIPR 在肥胖适应症的在研药物"）走到 `deep_research` → `agent_loop`。

---

## P0-1 引入 LangGraph Checkpointer（会话持久化）

**Why**：当前 `run_agent` 每次从空 state 起步，`messages` 字段无人维护，无法"接着上次再问"。

**改动范围**：
- [ ] `agent/graph.py`：`build_graph()` 改为接受可选 `checkpointer`，默认用 `langgraph.checkpoint.sqlite.SqliteSaver`，存到 `data/checkpoints.sqlite`。
- [ ] `run_agent(query, thread_id: str | None = None, ...)`：新增 `thread_id` 参数；`graph.ainvoke` 时传 `config={"configurable": {"thread_id": thread_id}}`。
- [ ] `app.py`：在 `st.session_state` 里生成并保存 `thread_id`（uuid4），传给 `run_agent`。
- [ ] `agent/nodes/router.py`：把用户 query 作为 HumanMessage append 到 `messages`；`reporter.py` 把最终回复 append 到 `messages`。

**验收**：同一 session 内连续两次提问，第二次的 `state["messages"]` 包含第一次的对话。

---

## P0-2 节点错误统一收敛 + 重试

**Why**：`AgentState.errors` 字段存在但没人读；外部 API 偶发失败会让整条 graph 跑出空报告。

**改动范围**：
- [ ] 新建 `agent/nodes/_base.py`：提供 `node_safe(name)` 装饰器，捕获异常 → 写入 `state["errors"]`（格式 `{"node": name, "error": str, "ts": ...}`）→ 返回最小可用 dict（空列表）让 graph 继续。
- [ ] `tools/http_client.py`：所有外部 HTTP 调用统一走 `tenacity` 指数退避（max 3 次，初始 1s），超时 30s。
- [ ] `agent/nodes/{literature,clinical_trials,patent,regulatory,kg_builder}.py`：套用 `@node_safe`。
- [ ] `agent/nodes/reporter.py`：在报告头部渲染 `state["errors"]` 摘要（"以下数据源本次失败：..."），不要静默吞掉。

**验收**：把 PubMed base url 改成不可达地址，graph 仍能跑完，报告里明确写出"PubMed 检索失败"。

---

## P0-3 强制引用与 grounding 校验

**Why**：现在 analyst 输出的 `competitive_landscape / opportunities / risks` 没有强制挂证据，容易幻觉。

**改动范围**：
- [ ] `agent/prompts/analyst.py`：要求每条 finding 必须带 `evidence: [{"source": "pubmed|trial|patent|fda|nmpa", "id": "PMID/NCT/..."}]`；JSON schema 写进 prompt。
- [ ] `services/llm.py`：新增 `generate_json(schema, ...)`，优先用 provider 的 structured output / tool-use 强约束（Anthropic tool_use、OpenAI response_format=json_schema）；失败重试 1 次再降级到 regex 解析。
- [ ] `agent/nodes/analyst.py`：改用 `generate_json`；解析后做 grounding 校验——遍历 `evidence[].id`，若不在本次 state 的 `pubmed_results / clinical_trials / patent_results / fda_approvals / nmpa_approvals` 里出现，标记为 `unverified`，并在报告里加角标。
- [ ] `services/report_builder.py`：渲染 finding 时把 `evidence` 渲染成可点击链接（PubMed、ClinicalTrials.gov、Google Patents、openFDA）。

**验收**：报告中每条 finding 后面都有可点的来源链接；故意往 prompt 里塞个不存在的 PMID，校验后该条被标记 `unverified`。

---

## P0-4 流式进度事件 → Streamlit

**Why**：现在用户点"生成报告"后要干等 30s+，没有任何反馈。

**改动范围**：
- [ ] `agent/graph.py`：新增 `run_agent_stream(query, ...)` 异步生成器，用 `graph.astream_events(..., version="v2")` 把 `on_chain_start / on_chain_end / on_tool_start / on_tool_end` 转成简化事件（`{"node": "...", "status": "running|done|error", "msg": "..."}`）。
- [ ] `app.py` 与 `pages/5_Full_Report.py`：用 `st.status` + `asyncio.run` 消费事件流，实时显示"正在查 PubMed (12 篇) → 正在抽取实体 → 正在生成报告"。
- [ ] 节点内部在开始/结束打 `logger.info`，事件流统一从这些日志取 message。

**验收**：跑一次完整报告，UI 能看到至少 6 条阶段性进度，最终态显示"完成 / 部分失败"。

---

## P0-5 ReAct 工具循环节点（核心改造）

**Why**：当前 router 决定 intent 后就是固定 DAG，LLM 没有"再查一次/换关键词"的能力，这是离"真 agent"最远的一步。

**改动范围**：
- [ ] 新建 `agent/tools_spec.py`：把以下能力包成 LLM tool schema：`search_pubmed`、`search_clinical_trials`、`search_patents`、`get_fda_approvals`、`get_nmpa_approvals`、`query_kg`、`lookup_target_kb`。每个 tool 描述写清楚输入参数和返回字段示例。
- [ ] 新建 `agent/nodes/agent_loop.py`：实现 tool-calling 循环——
  - 系统提示：你是生物医药竞品分析 agent，必要时调用 tool 收集信息，最多 8 步，所有结论必须有证据。
  - 每步：LLM 输出 tool_calls → 执行（并发） → 把结果作为 tool result 喂回 → 直到 LLM 输出 final answer 或达到 max_steps。
  - 熔断：同一 tool + 同一参数 hash 出现第 2 次 → 拒绝执行；总 token 超 50k → 强制收尾。
- [ ] `agent/graph.py`：新增一条路径——当 `intent == "chat"` 或新 intent `"deep_research"` 时走 `agent_loop` 而不是固定 DAG；旧的 `full_report` DAG 保留。
- [ ] `agent/nodes/router.py`：把"对话型/探索型"query 路由到 `agent_loop`，"明确要完整报告"路由到固定 DAG。

**验收**：问"对比 GLP-1R 和 GIPR 在肥胖适应症的在研药物，哪些公司处于领先"，agent 应至少调用 2 次 search_clinical_trials（不同关键词）+ 1 次 query_kg，最终给出带引用的回答。

---

## P1-1 评测集与回归脚本

**Why**：没有客观指标就没法判断改动是变好还是变差。

**改动范围**：
- [ ] 新建 `evals/queries.yaml`：30 条 golden query，覆盖 drug/target/disease/biomarker/对比/管线扫描；每条标注 `expected_intent`、`must_mention`（关键 NCT/PMID/药名列表）、`forbidden`（不应出现的幻觉）。
- [ ] 新建 `evals/run.py`：批量跑 `run_agent`，输出 CSV 报告——retrieval recall（must_mention 命中率）、citation rate（带引用 finding 占比）、平均延迟、token 成本、错误率。
- [ ] 新建 `tests/`：pytest 单元测试覆盖 `services/query_mapper.py`、`services/cache.py`、`services/entity_extraction.py`、各 tool 的 parser。
- [ ] `pyproject.toml`（如无则新建）：配置 ruff + pytest；CI 暂不做。

**验收**：`python -m evals.run` 跑完输出报告；`pytest` 全绿。

---

## P1-2 检索质量提升

**改动范围**：
- [ ] `tools/pubmed.py`：支持 MeSH term 扩展（query 里如果是已知 disease/drug，自动加 `[MeSH Terms]`）；新增 `min_year` 参数，默认近 10 年；结果去重（按 PMID）。
- [ ] `services/query_mapper.py`：扩充别名表（disease 同义词、MoA 同义词），把现有写死的 `TNF-a/PD1/...` 别名抽到 `data/seed/aliases.yaml`。
- [ ] `services/rag.py`：在向量召回后接一个 reranker 步骤（先用规则：标题命中关键词加权 + 期刊白名单加权 + 年份新鲜度加权；后续可换 cross-encoder）。
- [ ] `tools/clinicaltrials.py`：参数化 `phase / status / country` 过滤，避免拉回 500 条早期 trial 淹没结论。

**验收**：在 evals 上 retrieval recall 提升 ≥ 10 个百分点。

---

## P1-3 速率限制与并发控制

**Why**：当前 4 个数据节点 `add_edge` 并行触发，PubMed/openFDA 容易 429。

**改动范围**：
- [ ] `tools/http_client.py`：引入 per-host 全局信号量（PubMed 3 并发、openFDA 5、CT.gov 5、Patents 2），用 `asyncio.Semaphore` 单例。
- [ ] 所有 tool 的 `httpx` 调用经 `http_client.get/post`，统一带 UA、超时、重试。
- [ ] `services/cache.py`：按数据源差异化默认 TTL——trials 1 天、pubmed 7 天、fda/nmpa 30 天、patents 30 天；当前固定 7 天调整为可配置。

**验收**：连续跑 5 次 full_report 同一 query，无 429；第二次起 95% 命中缓存。

---

## P1-4 可观测性

**改动范围**：
- [ ] `services/telemetry.py`（新建）：包一层轻量 trace——每个节点 enter/exit 记录耗时、输入大小、输出大小、token 用量（从 LLM client 取）。
- [ ] `services/llm.py`：每次调用累计 `prompt_tokens / completion_tokens / cost_usd`，写入 thread-local，节点结束时上报 telemetry。
- [ ] `app.py` 侧边栏增加"本次会话用量"小面板：调用次数、token、估算成本。
- [ ] 可选：支持 `LANGFUSE_*` env 时自动接 Langfuse；不配置就只本地落 jsonl。

**验收**：跑一次 full_report 后，侧边栏显示 token 与成本；`data/traces/*.jsonl` 有完整事件。

---

## P1-5 KG schema 固化与 provenance

**改动范围**：
- [ ] `services/knowledge_graph.py`：定义白名单 node label `{Drug, Target, Disease, Trial, Company, Patent, Approval}` 和 relation `{TARGETS, TREATS, DEVELOPED_BY, TESTED_IN, APPROVED_BY, COVERS}`，非白名单全部丢弃。
- [ ] 每条边/节点附 `provenance: [{"source":"pubmed", "id":"PMID..."}]`，写入时合并不覆盖。
- [ ] `services/entity_extraction.py`：实体消歧——同药物的品牌名/通用名/代号合并到同一节点（用 `services/target_kb.py` + 别名表）。
- [ ] 新增 `pages/3_Knowledge_Graph.py` 上的"按来源筛选"控件，展示 provenance。

**验收**：同一药物在 KG 中只出现一个节点；点击节点能看到所有支撑它的 PMID/NCT 列表。

---

## P2-1 测试基础设施

- [ ] `tests/` 目录建好，至少覆盖：`query_mapper`、`cache`（含过期）、`http_client`（mock httpx）、`entity_extraction`（mock LLM）、`graph`（端到端跑一遍 mock 数据）。
- [ ] `pyproject.toml` 配置 ruff、mypy（先非 strict）；`make lint`、`make test`、`make eval` 三个快捷命令。

## P2-2 部署

- [ ] `Dockerfile`：python:3.12-slim，装依赖、暴露 8501。
- [ ] `docker-compose.yml`：app + neo4j + （可选 chroma 持久化卷）。
- [ ] `.env.example` 同步补齐新增变量。
- [ ] README "Quick Start" 增加 docker 一键起的章节。

## P2-3 产品层

- [ ] `app.py` 改造：左侧聊天（流式），右侧"工件区" tabs（Trials 表 / KG 子图 / 专利时间线 / 报告），由 agent 根据本轮内容决定哪个 tab 高亮。
- [ ] 历史 run 列表（基于 checkpointer 的 thread_id）。
- [ ] 报告导出 PDF（用 `weasyprint` 或 `markdown-pdf`）。
- [ ] 用户上传自有 CSV / PDF → 进 RAG/KG 做"我们 vs 竞品"分析。

---

## 交付节奏建议

- **第 1 批（P0-1 ~ P0-4）**：让现有流水线变得"靠谱、可看、可信"，不动核心架构。预计 4 个 PR。
- **第 2 批（P0-5）**：核心架构升级，单独一个大 PR，做完后 evals 必须不退化。
- **第 3 批（P1-*）**：质量与运维，按子任务各 1 PR。
- **第 4 批（P2-*）**：长期维护与产品打磨。

## 通用约束（交给 Codex 时务必遵守）

- 中文注释、中文 commit message、Conventional Commits（feat / fix / refactor / chore）。
- 不要硬编码密钥与绝对路径；新增配置进 `config/settings.py` + `.env.example`。
- 不要 `import *`；不要裸 `except`；用 `logging` 而非 `print`。
- 修改前先简述思路，确认后再动；每个 P0/P1 任务一个独立 PR/commit。
- 不要自行升级依赖大版本；如必须，单独说明。
- 改动尽量小而 focused；不顺手做无关重构。
