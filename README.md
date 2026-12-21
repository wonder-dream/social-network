# 基于知识图谱与大模型增强的全球民航机型、航司联盟与枢纽航线智能问答系统

本项目用 OpenFlights 的 **2014-06 历史航线快照** 和中文维基百科公开资料回答民航知识问题。例如：“只坐某联盟航司的宽体机，最多中转一次，有哪些路径？”系统先从 Neo4j 查找路径，再逐段核验条件，最后让大模型引用证据作答。缺失证据不算满足条件，历史航线不代表当前可订行程。项目无需训练模型。

## 六个实践模块与实测结果

| 模块 | 实现与结果 |
|---|---|
| 本体建模 | Pydantic v2 校验 8 类实体和 9 类有向关系，从同一本体导出 Mermaid 图与 8 项 `id` 唯一约束。 |
| 采集与抽取 | OpenFlights 筛选 53 个枢纽、30 家航司，得到 12,462 条三元组；中文维基百科采集 42 篇，重定向后为 40 个独立页面，抽取并核验 443 条三元组，隔离 24 项。 |
| 知识融合 | 按 IATA/ICAO、双语别名和 RapidFuzz ≥85 筛选候选，检查代码与型号冲突。50 对分层人工抽检：精确率 86.36%、召回率 63.33%、F1 73.08%。 |
| 图存储 | 融合前 3,913 条实体提及、12,905 条关系；融合后 3,355 个实体、12,755 条三元组。Neo4j 5.26.35 社区版重复导入计数不变。 |
| 大模型增强 | 约束感知 GraphRAG 逐段验证路径并复核引用。40 题中答对 36 题，纯大模型答对 19 题。 |
| 智能应用 | Streamlit 提供 PyVis 交互子图、多约束航线与中转规划、可追溯问答及基线对比。三个选项卡均通过 AppTest，首页与健康检查均返回 HTTP 200。 |

### 同一组 40 题的对照结果

两组均使用 Qwen4-Max、`temperature=0.0`。溯源率只统计需证据题，约束遵守率只统计有约束的题。

| 方法 | 准确率 | 溯源率 | 约束遵守率 |
|---|---:|---:|---:|
| 约束感知 GraphRAG | 90.0%（36/40） | 84.8%（28/33） | 90.0%（27/30） |
| 纯大模型 | 47.5%（19/40） | 0.0%（0/33） | 43.3%（13/30） |

GraphRAG 在组合约束题中答对 8/8，无解题中答对 6/6，未虚构航班。中转题答对 5/8，另有 2 次空响应和 1 次严格引用校验失败。逐题记录见 `data/eval/qa_benchmark_results.csv`。

## 架构与目录

```text
OpenFlights 规则清洗 ─┐
                      ├→ 本体校验 → 实体对齐、关系去重与证据保留 → Neo4j
中文维基百科证据抽取 ─┘                                            ↓
用户提问 → 约束解析与实体归一 → 参数化 Cypher 检索 → 逐段校验 → 编号证据
                                                                 ↓
Streamlit 展示子图、路径、排除原因和回答 ← 引用复核与航旅声明 ← 有据生成
```

```text
src/aviation_kg/
├── schema/       本体契约与图示导出
├── pipeline/     双源采集、抽取、融合与导出
├── graph/        Neo4j 导入与幂等校验
├── rag/          约束解析、图检索和问答
└── eval/         问答对照评测
app/              Streamlit 入口
data/processed/   融合图、节点和关系 CSV、隔离记录
data/eval/        人工标注、统计、题集与逐题评分
tests/            核心逻辑和融合测试
docs/overview/    本体图、数据管线、图存储及问答技术说明
```

## 快速启动

在项目根目录使用 PowerShell。准备 Python 3.12 或更高版本、uv 和带 Compose 的 Docker。

### 1. 安装并配置

```powershell
uv sync
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

仅在本地 `.env` 填写 `NEO4J_URI`、`NEO4J_USER`、`NEO4J_PASSWORD` 及兼容 OpenAI 协议的 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`。模板默认模型不是本次评测模型；复测时选用服务商提供的 Qwen4-Max 对应接口与模型标识。为 `WIKIPEDIA_USER_AGENT` 填写真实项目联系方式。不要提交或打包 `.env`。

```powershell
docker compose up -d
docker compose ps
```

等待 Neo4j 健康检查通过。Compose 使用 `neo4j:5-community`，本次实测版本为 5.26.35。

### 2. 构建图谱

已有 `data/processed/fused_graph.json` 可直接进入下一步。否则依次执行以下命令。OpenFlights 不调用模型；百科抽取和问答评测会调用外部模型，可能产生费用。重新采集的页面及模型输出可能与本次快照不同。

```powershell
uv run python -m aviation_kg.pipeline.openflights
uv run python -m aviation_kg.pipeline.wiki_collect
uv run python -m aviation_kg.pipeline.wiki_extract
uv run python -m aviation_kg.pipeline.fusion
```

### 3. 导入并启动应用

使用项目专用空库，导入并复核第二次导入前后的计数。**不要在有其他数据的库中使用 `--clear`，该选项会删除全部节点与关系。**

```powershell
uv run python -m aviation_kg.graph.neo4j_store --verify-idempotence
uv run streamlit run app/streamlit_app.py
```

打开终端显示的本地地址。可先检索 `PEK` 查看子图，再用规划器查看路径和排除原因，最后在问答页核对 `[Ek]` 引用与纯大模型回答。

### 4. 测试与复评

```powershell
uv run pytest -q
uv run python -m aviation_kg.pipeline.fusion --evaluate data/eval/fusion_50pairs_labeled.csv --report data/eval/fusion_eval_report.json
uv run python -m aviation_kg.eval.benchmark
```

`tests/test_core.py` 和 `tests/test_fusion.py` 实测共 79 项通过。后两条命令分别需要人工标注文件和已导入的图谱、可用的模型接口。复评会写入 `data/eval/`，如需保留原结果请先备份。

## 两人分工与 30% 个人综述

- **同学 A（模块 1–4）**：《交通与航空领域多源知识图谱自动构建与跨代码实体融合研究综述》。聚焦领域本体、抽取、实体对齐与融合评测。
- **同学 B（模块 5–6）**：《基于知识图谱多跳路径推理与 GraphRAG 的复杂约束问答研究进展》。聚焦路径检索、硬约束校验、证据溯源与问答评测。

## 来源、许可与使用边界

- [OpenFlights 数据快照](https://github.com/jpatokal/openflights/tree/2e38b7b630b1ad1341e36357ede6eb8b8247d544/data)：按[上游数据说明](https://openflights.org/data.php)区分 ODbL 与公有领域数据，分发时保留来源并遵守相应许可。`routes.dat` 为 2014-06 历史快照。
- [中文维基百科](https://zh.wikipedia.org/)：通过 MediaWiki API 限速采集。文本按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.zh-hans) 使用，保留条目来源和修订信息，转载或改编时遵守署名和相同方式共享要求。
- `POWERED_BY` 表示机型兼容的发动机，不是航司实际装机记录。中转路径只验证网络连通与题设条件，不判断实时转机可行性。

本回答基于 OpenFlights 开源航线快照与中文维基百科公开资料，仅供民航知识科普与航线网络分析参考，实际航班时刻、执飞机型与票务请以航空公司官网实时查询为准。
