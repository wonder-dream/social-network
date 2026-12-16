# 料理 KG 数据与 FoodKG 论文调研

## ① 威胁

- **数据规模与授权。** HowToCook 中并非所有 Markdown 都是中华料理菜谱；目录页、重复版本和非菜谱内容会抬高数量。固定提交版本，按有效菜谱计数；保存仓库许可、维基页面修订号和署名信息，分发时遵守各自许可。
- **融合误差。** 菜系文章中的概括不能直接分配给所有菜品，同名菜也可能有不同配方。保留原料原名及逐条来源，人工检查近似名称与冲突配方。
- **约束遗漏。** “未发现含花生标签”不能证明安全。复合调料、配方差异和交叉接触均可能带来风险；先查完整配料再截断证据，信息不足时明确说明。
- **评测偏差。** 营养推理、个性化推荐与中文菜谱问答的任务和数据不同，不能直接横比论文分数。区分答案事实正确、可追溯和满足忌口三个维度。

## ② 工具箱

### 开放中文数据与实现工具

| 资源 | 用法 |
|---|---|
| `https://github.com/Anduin2017/HowToCook` | 从 300+ 份规范 Markdown 菜谱起步，按章节解析原料、调料、做法与分类，目标 300~500+ 份有效菜谱。 |
| `https://zh.wikipedia.org/w/api.php` | 使用 MediaWiki Action API，设置合规 `User-Agent`、缓存与退避，采集 30~50 篇中华经典名菜及八大菜系文章。 |
| `openai`、`pydantic` | DeepSeek/Qwen 兼容接口，JSON 对象模式、零温度抽取，校验实体、关系及证据。 |
| `rapidfuzz`、`neo4j` | 同类型实体对齐，官方驱动幂等导入；目标约 2,000~4,000 个实体、8,000~15,000 条三元组。 |
| `streamlit`、`pyvis` | 展示子图、冰箱食材反查、忌口筛选与可展开的问答证据。 |

### FoodKG 与 GraphRAG 文献线索

近年检索窗口为 2024~2026 年，另保留基础工作。下表为题名检索线索及精读问题，尚未在线核验书目信息；正式引用前需核对原文、作者、年份、版本与 DOI。

| 题名与检索入口 | 精读问题 |
|---|---|
| *NGQA: A Nutritional Graph Question Answering Benchmark for Personalized Health-aware Nutritional Reasoning*（ACL，2025 年 7 月；ACL Anthology） | 如何组织个性化条件、图推理题和标准答案？ |
| *Introducing the Swiss Food Knowledge Graph (SwissFKG): AI for Context-Aware Nutrition Recommendation*（arXiv，2025 年 7 月） | 食物实体如何连接不同来源与推荐场景？ |
| *An explainable graph retrieval augmented generation framework for personalized nutrition recommendation*（Frontiers，2025/2026，出版年待核） | 推荐理由能否逐项回溯到检索证据？ |
| *A Constraint-Aware Knowledge Graph RAG Framework for Personalized Food Recommendation*（2026，出版信息待核） | 约束在哪个阶段执行？如何处理无符合项和缺失信息？ |
| *FoodKG: A Semantics-Driven Knowledge Graph for Food Recommendation*（ISWC 2019） | 菜谱、食材与营养知识如何连接，哪些关系适合精简本体？ |
| *FoodAtlas*（按项目名与 `food knowledge graph` 联合检索） | 如何从文本提取食物相关关系并保留证据来源？ |

### 两份独立的 30% 个人综述

- **同学 A：美食与垂直领域知识图谱自动构建及多源实体融合。** 中文关键词：菜谱本体、食材规范化、三元组抽取、多源实体对齐。英文检索式：`("food knowledge graph" OR "recipe ontology") AND ("information extraction" OR "entity resolution" OR "knowledge fusion")`。对比数据源、抽取方法、融合规则与 Precision / Recall / F1。
- **同学 B：知识图谱增强大模型 GraphRAG 在饮食推荐与约束问答中的研究进展。** 中文关键词：图检索增强生成、饮食推荐、约束问答、过敏原过滤、证据溯源。英文检索式：`(GraphRAG OR "graph retrieval augmented generation" OR "knowledge graph QA") AND ("food recommendation" OR "nutritional reasoning") AND (constraints OR personalization OR explainability)`。对比检索跳数、约束执行位置、证据引用与拒答策略。
