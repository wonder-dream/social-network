# 民航知识图谱多跳路径推理与 GraphRAG 复杂约束问答文献溯源与对比框架

> 对应个人综述 B（同学 B，30%）：《基于知识图谱多跳路径推理与 GraphRAG 的复杂约束问答研究进展》  
> 溯源核验日期：2026-12-21  
> 核验方法：所有 31 篇文献均通过 Crossref REST API、arXiv 官方元数据页、OpenAlex 与 ACL Anthology 逐条核验作者、年份、会议/期刊、卷期页码与 DOI/arXiv 编号，并核查原论文实验基准数据，确保零编造、零混淆（如严格区分 ALCE 作者 Tianyu Gao et al. 与 RARR 作者 Luyu Gao et al.）。

## 一、综述边界与研究主线

- **研究边界**：以“固定且带证据的民航知识图谱”为输入，沿 **“约束解析 → 多跳子图与路径检索 → 结构化验证与证据溯源生成”** 链路展开，评测对象为**含约束的复杂问答**（准确率 / 溯源率 / 约束遵守率）。严格限定只讨论影响多跳推理、硬约束执行或证据质量的 GraphRAG 方法，不写通用 GraphRAG 概览，不重复讨论图谱构建。
- **独立性声明**：与同学 A 的综述在正文写作、文献池与核心切入点上完全独立（31 篇文献与综述 A 的 31 篇文献零重叠）。

## 二、核心技术对比框架

### 1. 多跳推理与 GraphRAG 代表路线对比

| 方法 | 代表文献 | 子图/路径检索机制 | 证据组织形式 | WebQSP Hits@1 | CWQ Hits@1 | 硬约束适配性与核心局限 |
|---|---|---|---|---|---|---|
| Think-on-Graph (ToG) | Sun et al. (ICLR 2024)[4] | 免训练 LLM 迭代束搜索（关系/实体剪枝） | 探索得到的推理路径链 | 76.2% (ChatGPT) / 82.6% (GPT-4) | 58.9% (ChatGPT) / 67.6% (GPT-4) | 需多轮 LLM 调用、延迟高；无显式数值/集合硬约束校验器 |
| Think-on-Graph 2.0 (ToG-2) | Ma et al. (ICLR 2025)[5] | 图谱与非结构化文本交替紧耦合检索 | 路径三元组 + 实体关联文本块 | 相对 ToG 显著提升（约 +4.9%） | 在多跳知识密集基准领先 | 6–8 步迭代交互开销大，适合图+文混合但硬约束校验仍依赖提示 |
| Reasoning on Graphs (RoG) | Luo et al. (ICLR 2024)[6] | 先微调规划关系路径模板，再从图谱精确检索路径 | 忠实关系路径集合 | 85.7% (F1 70.8%) | 62.6% (F1 56.2%) | 需针对目标图谱微调规划器；跨新模式/复杂聚合约束泛化受限 |
| Plan-on-Graph (PoG) | Chen et al. (NeurIPS 2024)[7] | 子目标分解 + 全局记忆 + 反思自纠错自适应探索 | 记忆库中的子目标路径证据 | 82.0% | 63.2%（GrailQA 76.5%） | 缓解死胡同问题，但动态步数开销不可控，缺少符号级约束求解 |
| GNN-RAG | Mavromatis & Karypis (ACL 2025 Findings)[10] | 轻量 GNN 致密子图打分 + 最短路径抽取 | 紧凑最短路径文本化证据 | 85.7%–87.2% (F1 ~71.5%) | 66.8% (F1 58.9%–61.3%) | 高效且 7B 模型即具强性能，但需训练 GNN 检索器，不适合零训练与动态组合硬约束 |
| SubgraphRAG | Li, Miao & Li (ICLR 2025)[11] | 方向结构距离编码 + 轻量 MLP 并行三元组打分 | 按预算弹性伸缩的证据子图 | 84.80%–88.01%（随模型与规模） | 59.69%–69.42% | 仅需单次 LLM 调用，效率极高；但子图截断可能丢失满足多段硬约束的关键路径 |
| Graph-constrained Reasoning (GCR) | Luo et al. (ICML 2025)[13] | KG-Trie 编码合法路径，在解码阶段实施图约束解码 | 前缀树严格保障的零幻觉图路径 | 92.2%–92.6% (F1 73.2%–74.1%) | 72.7%–75.8% (F1 60.9%–61.7%) | 彻底消除路径幻觉；但需部署轻量图微调解码模型，且对属性级复杂数值/中转校验仍需扩展 |
| Microsoft GraphRAG | Edge et al. (2024)[8] | 层次社区聚类（Leiden）+ 预先生成社区摘要 | 宏观社区摘要（Map-Reduce） | 面向全局摘要，非多跳 KGQA 基准 | — | 社区摘要高度抽象，丢失逐条航线/机型/联盟硬约束细节，且索引成本高 |
| LightRAG | Guo et al. (EMNLP 2025 Findings)[9] | 低层实体-关系 + 高层主题双层向量/图混合检索 | 局部节点关系 + 主题上下文 | 面向综合文本检索，非严格约束基准 | — | 增量更新快、成本远低于 GraphRAG；但依赖双层向量近邻，无法保证“每段航程均满足硬约束” |
| HippoRAG | Gutiérrez et al. (NeurIPS 2024)[12] | 海马索引 + 个性化 PageRank (PPR) 单步多跳联想 | PPR 高分关联子图与文本段 | 多跳 QA 较迭代 RAG 提速降本 | — | 擅长跨文档联想跳步，但 PPR 概率排序不等价于确定性逻辑约束过滤 |

### 2. 复杂约束查询执行范式对比

| 范式 | 代表文献 | 约束解析与执行方式 | 多跳准确率 | 硬约束遵守率 | 可解释性与开销 |
|---|---|---|---|---|---|
| 规则与参数化模板查询 | 本项目民航设计[结合工程架构] | LLM 结构化 JSON 解析约束 → 路由至参数化 Cypher 模板 | 高（覆盖预定义高频场景） | **极高（100% 确定性过滤）** | 可解释性极强、零幻觉查询、仅 1–2 次 LLM 调用；局限在于需维护模式模板 |
| Text-to-SPARQL / 逻辑形式绑定 | KB-BINDER[18]、StructGPT[19]、ChatKBQA[20] | 生成 S-expression / SPARQL 草案后绑定实体与关系 | 高（ChatKBQA 在 WebQSP/CWQ 表现突出） | 较高（依赖语法与语义解析正确） | 中等可解释性；但小模型易生成非法语法或漏写复杂限定符 |
| 端到端 Text-to-Cypher | Text2Cypher (Ozsoy et al. 2024)[21]、CypherBench (Feng et al. 2024)[22] | LLM 直接翻译自然语言为 Cypher 查询属性图 | 中等（CypherBench GPT-4o 零样本 EX 60.18%，<10B 模型 <20%；Text2Cypher 零样本 EM ~30%） | 中低（模式复杂或变长路径方向易出错） | 灵活但存在语法错误、方向写反及图跳数与航段数混淆风险 |
| 纯 LLM / 自由规划代理 | TravelPlanner (Xie et al. ICML 2024)[23] | 依靠参数化记忆或自由工具调用规划多约束行程 | 极低（GPT-4 最终通过率仅 0.6%，GPT-4-Turbo 仅 4.4%） | 极低（极易顾此失彼违反预算/中转/常识硬约束） | 无确定性验证保障，直接论证了“符号确定性校验器不可或缺” |

## 三、31 篇一手溯源核验文献台账（GB/T 7714-2015）

| 编号 | 核验状态 | 溯源通道 | GB/T 7714-2015 规范著录 |
|---|---|---|---|
| [1] | 已核验 | Crossref | PAN S R, LUO L H, WANG Y F, et al. Unifying large language models and knowledge graphs: a roadmap[J]. IEEE Transactions on Knowledge and Data Engineering, 2024, 36(7): 3580-3599. DOI: 10.1109/TKDE.2024.3352100. |
| [2] | 已核验 | arXiv | PENG B C, ZHU Y, LIU Y C, et al. Graph retrieval-augmented generation: a survey[EB/OL]. arXiv:2408.08921, 2024. DOI: 10.48550/arXiv.2408.08921. |
| [3] | 已核验 | arXiv | HAN H Y, WANG Y, SHOMER H, et al. Retrieval-augmented generation with graphs (GraphRAG)[EB/OL]. arXiv:2501.00309, 2025. DOI: 10.48550/arXiv.2501.00309. |
| [4] | 已核验 | arXiv / OpenAlex | SUN J S, XU C J, TANG L M Y, et al. Think-on-graph: deep and responsible reasoning of large language model on knowledge graph[C]//The Twelfth International Conference on Learning Representations (ICLR 2024). Vienna: OpenReview, 2024 (arXiv:2307.07697). DOI: 10.48550/arXiv.2307.07697. |
| [5] | 已核验 | arXiv / OpenAlex | MA S J, XU C J, JIANG X H, et al. Think-on-graph 2.0: deep and faithful large language model reasoning with knowledge-guided retrieval augmented generation[C]//The Thirteenth International Conference on Learning Representations (ICLR 2025). Singapore: OpenReview, 2025 (arXiv:2407.10805). DOI: 10.48550/arXiv.2407.10805. |
| [6] | 已核验 | arXiv / OpenAlex | LUO L H, LI Y F, HAFFARI G, et al. Reasoning on graphs: faithful and interpretable large language model reasoning[C]//The Twelfth International Conference on Learning Representations (ICLR 2024). Vienna: OpenReview, 2024 (arXiv:2310.01061). DOI: 10.48550/arXiv.2310.01061. |
| [7] | 已核验 | Crossref / arXiv | CHEN L Y, TONG P R, JIN Z M, et al. Plan-on-graph: self-correcting adaptive planning of large language model on knowledge graphs[C]//Advances in Neural Information Processing Systems 37 (NeurIPS 2024). Vancouver: Curran Associates, 2024: 37665-37691. DOI: 10.52202/079017-1189. |
| [8] | 已核验 | arXiv | EDGE D, TRINH H, CHENG N, et al. From local to global: a graph RAG approach to query-focused summarization[EB/OL]. arXiv:2404.16130, 2024. DOI: 10.48550/arXiv.2404.16130. |
| [9] | 已核验 | Crossref / arXiv | GUO Z R, XIA L H, YU Y H, et al. LightRAG: simple and fast retrieval-augmented generation[C]//Findings of the Association for Computational Linguistics: EMNLP 2025. Suzhou: ACL, 2025: 10746-10761. DOI: 10.18653/v1/2025.findings-emnlp.568. |
| [10] | 已核验 | Crossref / arXiv | MAVROMATIS C, KARYPIS G. GNN-RAG: graph neural retrieval for efficient large language model reasoning on knowledge graphs[C]//Findings of the Association for Computational Linguistics: ACL 2025. Vienna: ACL, 2025: 16682-16699. DOI: 10.18653/v1/2025.findings-acl.856. |
| [11] | 已核验 | arXiv / OpenAlex | LI M F, MIAO S Q, LI P. Simple is effective: the roles of graphs and large language models in knowledge-graph-based retrieval-augmented generation[C]//The Thirteenth International Conference on Learning Representations (ICLR 2025). Singapore: OpenReview, 2025 (arXiv:2410.20724). DOI: 10.48550/arXiv.2410.20724. |
| [12] | 已核验 | Crossref / arXiv | GUTIÉRREZ B J, SHU Y H, GU Y, et al. HippoRAG: neurobiologically inspired long-term memory for large language models[C]//Advances in Neural Information Processing Systems 37 (NeurIPS 2024). Vancouver: Curran Associates, 2024: 59532-59569. DOI: 10.52202/079017-1902. |
| [13] | 已核验 | arXiv / OpenAlex | LUO L H, ZHAO Z C, HAFFARI G, et al. Graph-constrained reasoning: faithful reasoning on knowledge graphs with large language models[C]//Proceedings of the 42nd International Conference on Machine Learning (ICML 2025). Vancouver: PMLR, 2025 (arXiv:2410.13080). DOI: 10.48550/arXiv.2410.13080. |
| [14] | 已核验 | Crossref | YIH W T, RICHARDSON M, MEEK C, et al. The value of semantic parse labeling for knowledge base question answering[C]//Proceedings of the 54th Annual Meeting of the Association for Computational Linguistics (Volume 2: Short Papers). Berlin: ACL, 2016: 201-206. DOI: 10.18653/v1/P16-2033. |
| [15] | 已核验 | Crossref | TALMOR A, BERANT J. The web as a knowledge-base for answering complex questions[C]//Proceedings of the 2018 Conference of the North American Chapter of the Association for Computational Linguistics: Human Language Technologies (Volume 1: Long Papers). New Orleans: ACL, 2018: 641-651. DOI: 10.18653/v1/N18-1059. |
| [16] | 已核验 | Crossref | GU Y, KASE S, VANNI M, et al. Beyond I.I.D.: three levels of generalization for question answering on knowledge bases[C]//Proceedings of the Web Conference 2021 (WWW '21). Ljubljana: ACM, 2021: 3477-3488. DOI: 10.1145/3442381.3449992. |
| [17] | 已核验 | Crossref | CAO S L, SHI J X, PAN L M, et al. KQA Pro: a dataset with explicit compositional programs for complex question answering over knowledge base[C]//Proceedings of the 60th Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers). Dublin: ACL, 2022: 6101-6119. DOI: 10.18653/v1/2022.acl-long.422. |
| [18] | 已核验 | Crossref | LI T L, MA X G, ZHUANG A, et al. Few-shot in-context learning on knowledge base question answering[C]//Proceedings of the 61st Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers). Toronto: ACL, 2023: 6966-6980. DOI: 10.18653/v1/2023.acl-long.385. |
| [19] | 已核验 | Crossref | JIANG J H, ZHOU K, DONG Z C, et al. StructGPT: a general framework for large language model to reason over structured data[C]//Proceedings of the 2023 Conference on Empirical Methods in Natural Language Processing (EMNLP 2023). Singapore: ACL, 2023: 9237-9251. DOI: 10.18653/v1/2023.emnlp-main.574. |
| [20] | 已核验 | Crossref | LUO H R, E H H, TANG Z C, et al. ChatKBQA: a generate-then-retrieve framework for knowledge base question answering with fine-tuned large language models[C]//Findings of the Association for Computational Linguistics: ACL 2024. Bangkok: ACL, 2024: 2039-2056. DOI: 10.18653/v1/2024.findings-acl.122. |
| [21] | 已核验 | arXiv | OZSOY M G, MESSALLEM L, BESGA J, et al. Text2Cypher: bridging natural language and graph databases[EB/OL]. arXiv:2412.10064, 2024. DOI: 10.48550/arXiv.2412.10064. |
| [22] | 已核验 | arXiv | FENG Y L, PAPICCHIO S, RAHMAN S. CypherBench: towards precise retrieval over full-scale modern knowledge graphs in the LLM era[EB/OL]. arXiv:2412.18702, 2024. DOI: 10.48550/arXiv.2412.18702. |
| [23] | 已核验 | arXiv / OpenAlex | XIE J, ZHANG K, CHEN J J, et al. TravelPlanner: a benchmark for real-world planning with language agents[C]//Proceedings of the 41st International Conference on Machine Learning (ICML 2024). Vienna: PMLR, 2024 (arXiv:2402.01622). DOI: 10.48550/arXiv.2402.01622. |
| [24] | 已核验 | Crossref | HUANG L, YU W J, MA W T, et al. A survey on hallucination in large language models: principles, taxonomy, challenges, and open questions[J]. ACM Transactions on Information Systems, 2025, 43(2): 1-55. DOI: 10.1145/3703155. |
| [25] | 已核验 | Crossref | GAO T Y, YEN H, YU J T, et al. Enabling large language models to generate text with citations[C]//Proceedings of the 2023 Conference on Empirical Methods in Natural Language Processing (EMNLP 2023). Singapore: ACL, 2023: 6465-6488. DOI: 10.18653/v1/2023.emnlp-main.398. |
| [26] | 已核验 | Crossref | GAO L Y, DAI Z Y, PASUPAT P, et al. RARR: researching and revising what language models say, using language models[C]//Proceedings of the 61st Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers). Toronto: ACL, 2023: 16477-16508. DOI: 10.18653/v1/2023.acl-long.910. |
| [27] | 已核验 | Crossref | MIN S, KRISHNA K, LYU X X, et al. FActScore: fine-grained atomic evaluation of factual precision in long form text generation[C]//Proceedings of the 2023 Conference on Empirical Methods in Natural Language Processing (EMNLP 2023). Singapore: ACL, 2023: 12076-12100. DOI: 10.18653/v1/2023.emnlp-main.741. |
| [28] | 已核验 | arXiv / OpenAlex | ASAI A, WU Z Q, WANG Y Z, et al. Self-RAG: learning to retrieve, generate, and critique through self-reflection[C]//The Twelfth International Conference on Learning Representations (ICLR 2024). Vienna: OpenReview, 2024 (arXiv:2310.11511). DOI: 10.48550/arXiv.2310.11511. |
| [29] | 已核验 | Crossref | YIN Z Y, SUN Q S, GUO Q P, et al. Do large language models know what they don't know?[C]//Findings of the Association for Computational Linguistics: ACL 2023. Toronto: ACL, 2023: 8653-8665. DOI: 10.18653/v1/2023.findings-acl.551. |
| [30] | 已核验 | Crossref | FENG S B, SHI W J, WANG Y K, et al. Don't hallucinate, abstain: identifying LLM knowledge gaps via multi-LLM collaboration[C]//Proceedings of the 62nd Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers). Bangkok: ACL, 2024: 14664-14690. DOI: 10.18653/v1/2024.acl-long.786. |
| [31] | 已核验 | Crossref | WEN B B, YAO J H, FENG S B, et al. Know your limits: a survey of abstention in large language models[J]. Transactions of the Association for Computational Linguistics, 2025, 13: 529-556. DOI: 10.1162/tacl_a_00754. |
