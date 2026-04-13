# Interview Prep Session — GLP-1 Agent Demo

Source: `interview_prep_session.jsonl`  
Turns: 21

---

### **You**  <sub>2026-04-07</sub>

我想用这个demo面试药企ai 应用工程师岗位，jd为＜ AI应用工程师
G
1. 构建与维护 AI驱动的生物医学知识系统
•构建整合文献、专利、化学与生物数据库的生物医学
知识图谱
•应用 OCR、AI大模型，自动提取、结构化并总结药物研发相关数据
• 设计和开发基于检索增强生成的智能问答与搜索系统，支持内部知识获取和决策
2. 开发支持药物发现与竞品分析的智能 Al Agent
• 开发用于文献挖掘、竞品情报分析、靶点与疾病关联分析、实验设计优化的 Al Agent
• 搭建智能化的化合物与生物实验数据管理平台，支持药物化学与药理学团队高效协作
• 构建具备推理能力的 AI系统，辅助科研人员进行假设生成与验证
3. 推动 AI 与药物研发流程的深度融合
•与生物学、化学、临床等研发团队密切合作，识别关键应用场景并落地 AI 解决方案
•快速交付 AI 原型与工具，提升研发效率、降低成本并增强创新能力

---

### **Claude**  <sub>2026-04-07</sub>

一句话给你。

---

### **You**  <sub>2026-04-07</sub>

给我啥

---

### **Claude**  <sub>2026-04-07</sub>

对着 JD 把你这个 demo 讲清楚的思路。要我现在就拆吗？

---

### **You**  <sub>2026-04-07</sub>

好的

---

### **Claude**  <sub>2026-04-07</sub>

很好，我把你这个 demo 和 JD 一一对上，给你一套可直接用的讲法。

## 一、一句话项目定位（开场白）
> "我做了一个面向 GLP-1 赛道的药物情报 Agent —— 它把 PubMed、ClinicalTrials.gov、FDA、NMPA、专利五个异构数据源，通过 LangGraph 编排的多步 Agent + RAG + 知识图谱整合起来，帮研发和 BD 团队一键完成文献挖掘、管线对比、监管状态追踪和竞品报告生成。"

这一句就踩中 JD 三大块的核心词：**生物医学知识系统 / 竞品 Agent / 加速研发流程**。

## 二、按 JD 三条职责逐条对齐

### 职责 1：构建生物医学知识系统 → 你的亮点
| JD 关键词 | 你 demo 里的对应物 | 讲法 |
|---|---|---|
| 整合文献/专利/化学/生物数据库 | [tools/](tools/)：pubmed、patents、clinicaltrials、fda、nmpa | "五个异构源统一成标准化 schema，中美双监管覆盖是差异点" |
| 知识图谱 | [services/knowledge_graph.py](services/knowledge_graph.py) + Neo4j | "药物-靶点-适应症-公司四类实体，支持跨源关联" |
| OCR/大模型结构化 | [services/entity_extraction.py](services/entity_extraction.py) | "用 Claude 从非结构文献里抽 drug/target/phase/endpoint" |
| RAG 问答 | [services/rag.py](services/rag.py) + [services/vectorstore.py](services/vectorstore.py) + ChromaDB | "向量检索 + Claude 生成，引用可溯源" |

### 职责 2：药物发现与竞品分析 Agent → 你的亮点
- [agent/graph.py](agent/graph.py)：**LangGraph 多节点编排**（这是面试官最想听的词，一定要说"状态机 / 节点 / 条件分支 / 人类在环"）
- 五个页面 = 五个落地场景：
  - [pages/1_Literature_Search.py](pages/1_Literature_Search.py) → 文献挖掘
  - [pages/2_Pipeline_Analysis.py](pages/2_Pipeline_Analysis.py) → 竞品管线对比
  - [pages/3_Knowledge_Graph.py](pages/3_Knowledge_Graph.py) → 靶点-疾病关联
  - [pages/4_Regulatory_Status.py](pages/4_Regulatory_Status.py) → FDA/NMPA 双监管追踪（**差异化卖点**）
  - [pages/5_Full_Report.py](pages/5_Full_Report.py) → 一键生成竞品报告
- 讲"推理能力"时强调：Agent 会先规划（plan）→ 调工具 → 交叉验证 → 引用汇总，不是单轮 LLM。

### 职责 3：AI 与研发流程融合 → 讲你的"工程味"
这条最考察的是**你不是只会调 API**。把这些亮点抛出来：
- **异步/并发**：[tools/async_helper.py](tools/async_helper.py) + [tools/http_client.py](tools/http_client.py) —— 五个数据源并行拉取，报告生成从分钟级压到秒级
- **原型速度**：Streamlit 多页应用，研发同事打开浏览器就能用，符合"快速交付 AI 原型"
- **可扩展**：tools 是插件式的，新增一个数据源只要加一个文件
- **产品思维**：你选 GLP-1 是因为它是当下最热的赛道（司美格鲁肽、替尔泊肽），展示你懂业务不是闭门造车

## 三、面试官一定会追问的 3 个问题，提前准备好

1. **"为什么用 LangGraph 不用普通 function calling？"**
   → 答：多步任务需要可控的状态流转、失败重试、人类在环节点，LangGraph 的 state + 条件边比纯 ReAct 更可调试、更可观测。

2. **"知识图谱和向量库怎么配合？"**
   → 答：KG 做结构化关系查询（"哪些公司在做 GLP-1/GIP 双靶点"），向量库做语义召回（"找 MASH 适应症相关文献"），Agent 根据问题类型路由，必要时两者结果融合再交给 Claude 总结。

3. **"幻觉怎么控制？数据怎么保证权威？"**
   → 答：① 所有回答强制带引用（PMID / NCT / FDA label 链接）；② 只从白名单数据源检索；③ 抽取出的实体会回写 KG 做一致性校验；④ 关键数值（临床终点、获批日期）走结构化字段不走 LLM 自由生成。

## 四、一个"加分小故事"模板
> "比如一个典型场景：BD 同事问'2025 年之后 GLP-1 在中国的竞争格局'。Agent 会自动：拆问题 → 并发查 NMPA + ClinicalTrials + 专利 → 用 KG 定位相关公司和靶点 → RAG 补充文献观点 → Claude 生成结构化简报并附引用。原来人工要一天的事情现在 30 秒。"

---

要不要我接下来帮你做这几件事里的任何一件？

1. **跑一遍 demo 自查**，看看有没有报错或空页面（面试现场翻车很致命）
2. 针对 [pages/5_Full_Report.py](pages/5_Full_Report.py) 润色一下输出样式，让截图更好看
3. 写一份**英文版 README**，面试前发给 HR 当作品集链接
4. 给 [agent/graph.py](agent/graph.py) 加一段注释/可视化，方便你现场白板讲解

你想先搞哪个？

---

### **You**  <sub>2026-04-07</sub>

1

---

### **Claude**  <sub>2026-04-07</sub>

venv 是空的，得先装依赖。Python 3.14 比较新，有些包（sentence-transformers、chromadb）可能编译失败，我分批装，失败的再降级处理。

---

### **Claude**  <sub>2026-04-07</sub>

依赖装好了。现在做静态 import 检查 + 跑 LangGraph 构建看会不会出错。

---

### **Claude**  <sub>2026-04-07</sub>

所有模块 import 都通过了。现在把 Streamlit 启起来看运行期报错。

---

### **Claude**  <sub>2026-04-07</sub>

HTTP 200 只能证明 Streamlit server 活着，不能证明页面脚本没抛异常。用 `streamlit.testing.v1.AppTest` 真正跑一遍每个页面。

---

### **Claude**  <sub>2026-04-07</sub>

## 自查结果

### 能跑
- 依赖装完，全部 23 个模块 import **全绿** ([agent/](agent/) / [services/](services/) / [tools/](tools/))
- LangGraph 编译通过
- 6 个 Streamlit 页面用 `AppTest` 真实渲染一遍，**0 异常**（包括主页、Literature、Pipeline、KG、Regulatory、Full Report）

### 面试前必须修的 3 个硬问题

**1. [.env](.env) 里是占位 key**
```
ANTHROPIC_API_KEY=sk-ant-xxxxx
```
现场点"提问"就会 401。演示前换成你的真 key，或者把它加到面试当天的临时环境变量里。

**2. [config/settings.py:7](config/settings.py#L7) 模型太老**
```python
claude_model: str = "claude-sonnet-4-20250514"
```
今天是 2026-04-07，现在最新是 **Claude Sonnet 4.6 (`claude-sonnet-4-6`)** 或 **Opus 4.6 (`claude-opus-4-6`)**。面试官一眼就会看出你用的是一年前的模型，显得"AI 应用工程师"没跟进。建议改成 `claude-sonnet-4-6`（便宜快，足够演示）或 `claude-opus-4-6`（贵但答得漂亮）。[.env](.env) 里的 `CLAUDE_MODEL` 也要同步改。

**3. Neo4j 默认连 localhost:7687**
[config/settings.py:23](config/settings.py#L23) 假设本机有 Neo4j 实例。你现场 demo 机上要么启一个 Docker Neo4j，要么给 [services/knowledge_graph.py](services/knowledge_graph.py) 加一个 "no-neo4j 降级模式"，不然点知识图谱页面就爆。

### 小毛刺（不影响演示，但可以顺手清）
- 大量 `use_container_width=True` 已经 deprecated，Streamlit 2025-12-31 后移除。改成 `width='stretch'` 就行，用 Edit 批量替换 5 分钟搞定。
- [pages/3_Knowledge_Graph.py](pages/3_Knowledge_Graph.py) 用的 `st.components.v1.html` 也被 deprecated，建议换 `st.iframe`（影响很小，可不改）。
- Python 3.14 + 老版 pydantic v1 有兼容警告，不影响运行，但面试机最好用 3.12 更稳。

---

## 建议的"演示前 10 分钟 checklist"

1. 改 [config/settings.py](config/settings.py) 和 [.env](.env) 里的模型为 `claude-sonnet-4-6`
2. [.env](.env) 填真 `ANTHROPIC_API_KEY`
3. 起 Neo4j：`docker run -p 7687:7687 -p 7474:7474 -e NEO4J_AUTH=neo4j/password neo4j:5`
4. `streamlit run app.py`
5. 预跑一次"司美格鲁肽 MASH 最新临床进展"的 query，把结果**截图存好**作为离线 Plan B —— 万一现场网络抽风，你还有东西可讲

要我现在帮你做哪一项？我建议先做 **1+2**（改模型 + 改 key 占位），再顺手把 `use_container_width` 批量替换掉。你点个头我就动手。

---

### **Claude**  <sub>2026-04-07</sub>

收到 —— 那是我之前手动 `taskkill` 杀掉的那个后台 Streamlit 进程，它现在才上报"失败"退出码，和你无关，可以忽略。

继续等你指示：要我改模型 + key 占位 + 批量替换 `use_container_width` 吗？

---

### **You**  <sub>2026-04-07</sub>

开干

---

### **Claude**  <sub>2026-04-07</sub>

验证一遍改完还能跑。

---

### **Claude**  <sub>2026-04-07</sub>

全绿，deprecation 警告也清干净了。

## 改了啥
- [config/settings.py:7](config/settings.py#L7)：`claude-sonnet-4-20250514` → `claude-sonnet-4-6`
- [.env:19](.env#L19)：`CLAUDE_MODEL` 同步更新
- [pages/2_Pipeline_Analysis.py](pages/2_Pipeline_Analysis.py) / [pages/4_Regulatory_Status.py](pages/4_Regulatory_Status.py) / [pages/5_Full_Report.py](pages/5_Full_Report.py)：13 处 `use_container_width=True` → `width='stretch'`

## 你还得自己做的 1 件事
[.env:2](.env#L2) 里的 `ANTHROPIC_API_KEY=sk-ant-xxxxx` 得换成你自己的真 key —— 这个我没法代劳。打开 [.env](.env) 贴进去就行。

要不要接着搞 Neo4j 的"无数据库降级模式"？这样就算面试机没 Docker 也能把知识图谱页撑起来。

---

### **You**  <sub>2026-04-07</sub>

怎么把对话保存下来

---

### **Claude**  <sub>2026-04-07</sub>

你说的"对话"是指哪一个？有两种可能，操作完全不同：

**1. 你和我（Claude Code）现在这段对话**
Claude Code 自己会把每段会话存成 JSONL 日志，路径：
`C:\Users\Administrator\.claude\projects\c--Project-ay-agent\`
里面每个 `.jsonl` 文件就是一次会话记录，可以直接备份或用文本编辑器打开。想导出干净的 Markdown 的话，可以用 `/export` 斜杠命令（如果你的 Claude Code 版本支持）。

**2. 你 demo 里用户和 GLP-1 Agent 的聊天记录**
目前 [app.py:67-68](app.py#L67-L68) 只把消息存在 `st.session_state.messages`，刷新页面就没了。要持久化，最简单加两个按钮：导出 JSON / Markdown 下载。要我给 [app.py](app.py) 加上"💾 导出对话"按钮吗？面试现场还能顺手展示"我考虑了可追溯性"这个点。

你要的是哪个？

---

### **You**  <sub>2026-04-07</sub>

1

---

### **Claude**  <sub>2026-04-07</sub>

找到了 —— 当前这段会话就是这个文件：

**`C:\Users\Administrator\.claude\projects\c--Project-ay-agent\5da90cf3-4902-4e69-9a50-53b3cfffd8cd.jsonl`**

每一行是一条 JSON 消息（用户提问、我的回复、工具调用、工具结果都有）。

## 三种保存方式

**① 直接备份原始 JSONL（最省事、信息最全）**
```bash
cp "C:/Users/Administrator/.claude/projects/c--Project-ay-agent/5da90cf3-4902-4e69-9a50-53b3cfffd8cd.jsonl" ./interview_prep_session.jsonl
```
要我帮你拷到 [c:/Project/ay_agent/](c:/Project/ay_agent/) 下吗？

**② 导出成干净的 Markdown（面试复习用）**
我可以写个小脚本把 JSONL 转成可读的 `.md`，只保留 user/assistant 正文，过滤掉工具调用噪音。面试前翻一翻就是现成的小抄。

**③ 用斜杠命令**
在输入框直接打 `/export`（如果你的 Claude Code 版本带这个命令），会弹出导出选项。不确定你这版有没有，可以试一下。

你想要哪种？我建议 **①+②** 组合 —— 原始文件存一份保底，再生成一份 Markdown 方便人看。点头我就动手。

---

### **You**  <sub>2026-04-07</sub>

好像没有exhort，做1和2

---
