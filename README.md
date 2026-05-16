# Drug Intelligence Agent

AI 驱动的生物医药文献挖掘与竞品分析平台。

> 面试演示请直接看 [docs/DEMO.md](docs/DEMO.md)：含架构图、JD 对齐矩阵、5 分钟演示脚本、面试常见追问预备答案。

## Features

- **文献挖掘**：支持 PubMed 检索，以及基于 RAG 的问答与引用生成
- **竞品管线分析**：接入 ClinicalTrials.gov 数据，支持 query 自动映射到药物/靶点后再检索实时 trial 数据
- **知识图谱**：基于 Neo4j 构建药物、靶点、疾病与公司关系图谱
- **专利分析**：支持专利布局与到期时间线分析
- **监管追踪**：对比 FDA 与 NMPA 批准状态
- **完整报告生成**：一键输出综合竞品情报报告，并支持中文/英文报告视图切换
- **全站双语 UI**：侧边栏可切换中文/English 界面文案，前端切换不额外消耗 LLM token
- **AI 对话**：通过自然语言发起 Agent 分析流程
- **多模型支持**：支持 Anthropic、OpenAI 以及兼容 OpenAI API 的模型服务
- **磁盘缓存**：本地缓存检索结果和 LLM 报告，支持可配置 TTL，降低 API 成本

## Architecture

```text
User Query -> [Router] -> [Data Sources] -> [KG Builder] -> [Analyst] -> [Reporter] -> Report
                              |- PubMed
                              |- ClinicalTrials.gov
                              |- FDA (openFDA)
                              |- NMPA (seed data)
                              `- Patents
```

## Tech Stack

| 组件 | 技术 |
|------|------|
| LLM | Anthropic / OpenAI / OpenAI-compatible |
| Agent Framework | LangGraph (StateGraph) |
| Vector DB | ChromaDB |
| Knowledge Graph | Neo4j |
| Frontend | Streamlit |
| Visualization | Plotly + vis.js |

## Quick Start

```bash
# 1. 创建虚拟环境（推荐 Python 3.12；兼容 3.13；不建议使用 3.14+）
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# Linux / Mac
source .venv/bin/activate

# 2. 安装依赖
pip install -r requirements.txt

# 3. 配置环境变量
# Windows PowerShell
Copy-Item .env.example .env

# Linux / Mac
cp .env.example .env

# 4. 按所选模型供应商填写 .env

# Anthropic
# LLM_PROVIDER=anthropic
# ANTHROPIC_API_KEY=your_key
# CLAUDE_MODEL=claude-sonnet-4-6

# OpenAI
# LLM_PROVIDER=openai
# OPENAI_API_KEY=your_key
# OPENAI_MODEL=gpt-4o-mini

# OpenAI-compatible
# LLM_PROVIDER=openai_compatible
# OPENAI_API_KEY=your_key
# OPENAI_MODEL=your_model_name
# OPENAI_BASE_URL=https://your-endpoint/v1

# 5. （可选）启动 Neo4j
# 下载地址：https://neo4j.com/download/
# 或使用 Docker：
# docker run -p 7687:7687 -e NEO4J_AUTH=neo4j/password neo4j:community

# 6. 运行应用
streamlit run app.py
```

> 说明：当前依赖中的 `langchain-core` 仍会触发 `pydantic.v1` 兼容层。`Python 3.14+` 下会出现兼容性警告，并可能带来运行时风险。建议使用 `Python 3.12`，次选 `3.13`。

## Quick Start with Docker

提供 `Dockerfile` 与 `docker-compose.yml`，可一条命令同时启动 **Streamlit 应用** 与 **Neo4j 图数据库**，向量库 ChromaDB 走嵌入式模式并通过命名卷持久化。

```bash
# 1. 准备环境变量（首次）
cp .env.example .env
# 编辑 .env，填入 ANTHROPIC_API_KEY 或 OPENAI_API_KEY 等

# 2. 构建并启动整套服务
docker compose up -d --build

# 3. 访问
# Streamlit 应用：http://localhost:8501
# Neo4j Browser：http://localhost:7474  (账号 neo4j / 默认密码见 .env)

# 4. 停止
docker compose down            # 保留卷
docker compose down -v         # 同时清空 neo4j-data / app-data
```

容器内 `NEO4J_URI` 通过 compose 自动覆盖为 `bolt://neo4j:7687`；`.env` 中的 `NEO4J_URI` 仅作用于本机非容器运行。`data/` 目录通过 `app-data` 命名卷持久化，缓存、checkpoint、预训练产物均在重启后保留。

## Project Structure

```text
app.py                  # Streamlit 入口
pages/                  # Streamlit 多页面应用
  1_Literature_Search.py
  2_Pipeline_Analysis.py
  3_Knowledge_Graph.py
  4_Regulatory_Status.py
  5_Full_Report.py
agent/                  # LangGraph Agent 核心
  state.py              # AgentState 定义
  graph.py              # StateGraph 构建
  nodes/                # 处理节点
  prompts/              # 系统提示词
tools/                  # 数据源集成
  pubmed.py
  clinicaltrials.py
  fda.py
  nmpa.py
  patents.py
services/               # 业务逻辑
  rag.py                # Hybrid RAG
  cache.py              # 带 TTL 的磁盘缓存
  knowledge_graph.py    # Neo4j 操作
  entity_extraction.py
  query_mapper.py       # query 到药物/靶点/搜索词的统一映射
  report_builder.py     # 双语报告 payload 与 Markdown 渲染
  target_kb.py          # 靶点知识库
  vectorstore.py        # ChromaDB 封装
  llm.py                # 多模型统一接入层
  i18n.py               # 前端双语 UI 文案字典
data/
  seed/                 # 预置种子数据
  cache/                # 自动生成的缓存目录
```

## Cache

检索结果和生成报告会缓存在 `data/cache/` 目录下，默认 TTL 为 7 天。在 Full Report 页面中可以：

- 选择缓存有效期（1 / 3 / 7 / 30 天）
- 勾选强制刷新，跳过缓存并重新抓取所有数据

Agent 流程中的节点结果也会自动缓存。

## Pipeline Query Mapping

`Pipeline Analysis` 页面默认优先展示实时的 `ClinicalTrials.gov` 查询结果，而不是一打开就显示种子数据。用户输入的 query 会先经过统一映射层，再决定实际检索使用的药物、靶点和搜索词。

- 支持 drug / target / disease / 一般自然语言 query 的统一映射
- 结合 `target_kb`、LLM 路由结果和别名归一化做补全
- 常见别名如 `TNF-a`、`TNF-alpha`、`TNFα`、`PD1`、`PDL1`、`GLP1` 会自动归一化
- 对常见 disease query，会补出代表性药物作为 trial 检索入口
- 种子数据仍然保留，但收纳在页面中的 `Show seed demo reference` 折叠区里

这样可以避免页面一打开就被 GLP-1 demo 数据覆盖，同时让 `TNF-a`、`EGFR`、`NSCLC`、`rheumatoid arthritis` 这类查询也能得到更合理的 pipeline 结果。

## LLM Configuration

项目通过 `.env` 中的以下字段切换模型供应商：

- `LLM_PROVIDER`：可选 `anthropic`、`openai`、`openai_compatible`
- `LLM_MODEL`：统一模型覆盖项；留空时会回退到供应商默认字段
- `CLAUDE_MODEL`：Anthropic 使用的模型名
- `OPENAI_MODEL`：OpenAI 或兼容 OpenAI API 服务使用的模型名
- `OPENAI_BASE_URL`：兼容 OpenAI API 服务的自定义接口地址；直连 OpenAI 官方时可留空

常见示例：

```env
# Anthropic
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=your_key
CLAUDE_MODEL=claude-sonnet-4-6
```

```env
# OpenAI
LLM_PROVIDER=openai
OPENAI_API_KEY=your_key
OPENAI_MODEL=gpt-4o-mini
```

```env
# OpenAI-compatible
LLM_PROVIDER=openai_compatible
OPENAI_API_KEY=your_key
OPENAI_MODEL=your_model_name
OPENAI_BASE_URL=https://your-endpoint/v1
```

## Report Language Toggle

`Full Report` 页面采用“单次生成双语结构化内容，再按视图切换渲染”的方式输出报告：

- 点击页面顶部的 `中文报告` / `English Report` 可切换报告显示语言
- 中英文来自同一份 `report_payload`，不是分别调用两次模型生成
- 因此两种语言的章节结构和事实依据保持一致
- 下载 Markdown 时，会按当前选中的语言导出对应版本

## UI Language Switch

全站页面支持前端双语 UI 切换：

- 侧边栏顶部可切换 `界面语言 / UI Language`
- 该切换会影响标题、按钮、提示语、表格列名、主要图表标题等前端文案
- 该切换不重新请求模型，因此不会额外消耗 token
- 报告正文语言切换与 UI 语言切换分开控制，便于独立查看中文或英文报告

## Key Design Decisions

1. **Hybrid RAG**：结合 ChromaDB 向量检索与 Neo4j 图遍历，提供更丰富的上下文召回
2. **Seed Data Strategy**：通过预置种子数据保证在缺少 API Key 时仍可稳定演示
3. **Query Mapping Layer**：通过统一映射层把 query 规范化为药物、靶点和搜索词，提高 pipeline / report 检索命中率
4. **LangGraph StateGraph**：采用显式状态管理、条件路由和并行节点执行
5. **Entity Extraction**：使用可切换的大模型接口，从文献和试验数据中抽取实体并写入知识图谱
6. **Disk Cache**：基于 TTL 的 JSON 缓存减少重复 API 调用和 LLM token 消耗

## License

MIT
