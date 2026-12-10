# 26-12-10 医疗 GraphRAG 参考文献与对比框架

## ① 威胁

1. **概念窄化风险**：GraphRAG 在学术界至少有三层含义——微软 Edge 等的“社区摘要式全局 GraphRAG”、以子图/路径检索为核心的 KG-RAG、以及把图结构用于索引的轻量图增强 RAG。报告若只写“子图检索”，会被认为遗漏主流分支；若把三者混为一谈，又会失去技术辨析度。
2. **医疗场景迁移风险**：Edge、LightRAG、HippoRAG、G-Retriever 等均为通用方法，未针对医疗实体链接、知识更新、禁忌/剂量安全约束做验证；直接把这些论文的结论外推到中文常见病科普，证据不足。
3. **证据强度风险**：部分方法论文的摘要只给“优于 SOTA”的定性结论，具体提升幅度、数据集、基线设置需回到正文核实；报告中的数字必须来自论文正文/表格，不能凭摘要或二手解读。
4. **评测失真风险**：BLEU/ROUGE 与医学事实正确性弱相关；医疗问答更应关注事实一致性、关键禁忌遗漏、证据可追溯性与幻觉率。MedHallu 等基准说明“看起来像正确答案”的幻觉很难被通用指标发现。
5. **时效与版本风险**：CuraView（2026）等新论文可能仍是 arXiv 预印本；引用时需标注版本与获取日期，正式发表信息未确认前不要写成“某会议论文”。

## ② 工具箱

### 1. 文献库总览（22 篇 PDF，核心引用 15 篇）

#### 1.1 核心引用（15 篇，报告正文使用）

| 编号 | 文献 | 发表/版本 | 类型 | 主题 | 本地 PDF |
|---|---|---|---|---|---|
| 01 | Agrawal et al. — Can Knowledge Graphs Reduce Hallucinations in LLMs? A Survey | NAACL 2024 | 综述 | KG 抑制幻觉的三阶段框架 | `ref-agrawal2024-can-kgs-reduce-hallucinations.pdf` |
| 02 | Peng et al. — Graph Retrieval-Augmented Generation: A Survey | arXiv 2024 | 综述 | GraphRAG 工作流与分类 | `ref-peng2024-graphrag-survey.pdf` |
| 03 | Ma et al. — Large Language Models Meet Knowledge Graphs for Question Answering | EMNLP 2025 | 综述 | LLM+KG 问答分类与评测 | `ref-ma2025-llm-kg4qa-survey.pdf` |
| 04 | Wu et al. — Medical Graph RAG: Towards Safe Medical LLM via Graph RAG | ACL 2025 | 方法 | 医疗证据型 GraphRAG | `ref-wu2024-medgraphrag.pdf` |
| 05 | Jiang et al. — HyKGE: Hypothesis Knowledge Graph Enhanced Medical RAG | ACL 2025 | 方法 | 假设 KG 增强医疗 RAG | `ref-jiang2024-hykge.pdf` |
| 06 | Su et al. — KGARevion: An AI Agent for Knowledge-Intensive Biomedical QA | ICLR 2025 | 方法 | 三元组生成 + KG 验证 | `ref-su2025-kgarevion.pdf` |
| 07 | Rezaei et al. — Agentic Medical Knowledge Graphs Enhance Medical QA | arXiv 2025 | 方法 | 自动更新医学 KG + 外部证据 | `ref-rezaei2025-amg-rag.pdf` |
| 08 | Zhao et al. — MedRAG: KG-Elicited Reasoning for Healthcare Copilot | WWW 2025 | 方法 | 四层诊断 KG + EHR 推理 | `ref-zhao2025-medrag.pdf` |
| 09 | Yang et al. — KG-Rank: Enhancing LLMs for Medical QA with KGs and Ranking | BioNLP 2024 | 方法 | KG 三元组排序/重排 | `ref-yang2024-kgrank.pdf` |
| 10 | Edge et al. — From Local to Global: A Graph RAG Approach to QFS | arXiv 2024 | 方法 | 社区摘要式全局 GraphRAG | `ref-edge2024-graphrag-local-to-global.pdf` |
| 11 | Guo et al. — LightRAG: Simple and Fast Retrieval-Augmented Generation | arXiv 2024 | 方法 | 双层图检索 + 增量更新 | `ref-guo2024-lightrag.pdf` |
| 12 | Gutiérrez et al. — HippoRAG: Neurobiologically Inspired Long-Term Memory | NeurIPS 2024 | 方法 | KG + Personalized PageRank 多跳检索 | `ref-gutierrez2024-hipporag.pdf` |
| 13 | Pandit et al. — MedHallu: Benchmark for Detecting Medical Hallucinations | EMNLP 2025 | 基准 | 医学幻觉检测基准 | `ref-pandit2025-medhallu.pdf` |
| 14 | Xiong et al. — Benchmarking Retrieval-Augmented Generation for Medicine | Findings of ACL 2024 | 基准 | 医学 RAG 系统评测（MIRAGE） | `ref-xiong2024-benchmarking-rag-medicine.pdf` |
| 15 | Ye et al. — CuraView: Multi-Agent Medical Hallucination Detection with GraphRAG | arXiv 2026 | 方法 | 多智能体 + 证据分级核验 | `ref-ye2026-curaview.pdf` |

#### 1.2 备选/扩展阅读（7 篇，本地已下载，暂不进入正文核心表）

| 编号 | 文献 | 发表/版本 | 类型 | 主题 | 本地 PDF |
|---|---|---|---|---|---|
| 16 | He et al. — G-Retriever: RAG for Textual Graph Understanding and QA | NeurIPS 2024 | 方法 | 文本图 RAG + GraphQA | `ref-he2024-gretriever.pdf` |
| 17 | Lavrinovics et al. — Knowledge Graphs, LLMs, and Hallucinations: An NLP Perspective | Journal of Web Semantics 2025 | 综述 | 开放挑战与评测 | `ref-lavrinovics2025-kgs-llms-hallucinations.pdf` |
| 18 | Li et al. — DALK: Dynamic Co-Augmentation of LLMs and KG | Findings of EMNLP 2024 | 方法 | LLM+KG 动态协同（AD） | `ref-li2024-dalk-alzheimers.pdf` |
| 19 | Soman et al. — Biomedical KG-Optimized Prompt Generation for LLMs | Bioinformatics 2024 | 方法 | SPOKE KG + 提示优化 | `ref-soman2024-biomedical-kgrag.pdf` |
| 20 | Sun et al. — Think-on-Graph: Deep and Responsible Reasoning of LLM on KG | ICLR 2024 | 方法 | LLM⊗KG 深度推理 | `ref-sun2024-think-on-graph.pdf` |
| 21 | Wen et al. — MindMap: KG Prompting Sparks Graph of Thoughts | ACL 2024 | 方法 | KG prompting + graph of thoughts | `ref-wen2024-mindmap.pdf` |
| 22 | Shi et al. — MKRAG: Medical Knowledge Retrieval Augmented Generation | AMIA 2024 | 方法 | 医学知识检索增强基线 | `ref-shi2024-mkrag.pdf` |

### 2. 阅读卡片

#### 2.1 综述与总体框架

**01 Agrawal 2024（NAACL）**
- 问题：LLM 的知识缺口导致幻觉，KG 能否系统性缓解？
- 方法：把 KG 增强分为预训练阶段注入、推理阶段增强、生成后核验三大类，比较方法学与性能。
- 证据：综述性总结，覆盖三类方法的代表工作与趋势。
- 启示：报告的总分类骨架；我们的“子图检索 + 证据约束”属于推理阶段增强，免责声明/兜底属于生成后治理。

**02 Peng 2024（GraphRAG Survey）**
- 问题：GraphRAG 缺少统一的形式化与分类。
- 方法：把工作流拆成 Graph-Based Indexing、Graph-Guided Retrieval、Graph-Enhanced Generation，并梳理训练方法、下游任务、评测与工业案例。
- 证据：作者自述为首个系统性 GraphRAG 综述。
- 启示：2.1 节的分类依据；也提醒我们“图索引”与“图检索”是两件事，我们的 Neo4j 子图查询属于后者。

**03 Ma 2025（EMNLP）**
- 问题：LLM+KG 问答方法分散，缺少按 QA 类型与 KG 角色组织的统一视角。
- 方法：按问答类型和 KG 在集成中的角色建立分类，比较优势、局限与 KG 需求，并对齐评测指标/基准。
- 证据：EMNLP 2025 主会综述。
- 启示：避免把“GraphRAG”当成唯一答案；报告应先说明任务类型（单跳属性、症状反查、多条件），再讨论方法。

#### 2.2 医疗 GraphRAG / KG 增强方法

**04 MedGraphRAG（ACL 2025）**
- 问题：通用 GraphRAG 对医疗场景过于复杂，且缺少证据型回答。
- 方法：Triple Graph Construction 把用户文档、可信医学来源与受控词表连成三元图；U-Retrieval 结合自顶向下精确检索与自底向上回答精炼。
- 证据：9 个医疗 QA 基准、2 个健康事实核查基准、1 个长文生成数据集，全面优于 SOTA，并在回答中附可信来源与定义。
- 启示：与本项目“三元组证据 + 来源可追溯”最接近；但其图构建与检索比我们重，我们只取“证据注入 + 来源展示”的思想。

**05 HyKGE（ACL 2025）**
- 问题：医疗 KG-RAG 存在检索不足/重复、查询解析繁琐、知识利用方式单一的问题。
- 方法：利用 LLM 推理能力先生成假设性回答/文档，用其定位并剪枝 KG 检索方向；再优化 LLM 交互过程，提供多样化检索知识。
- 证据：在多个医学 QA 数据集上提升准确率与可靠性（具体数字写正文前回读表格）。
- 启示：用户问题往往口语化、信息不全，假设驱动检索可弥补查询不完整；与我们的“问题实体抽取 + 模糊匹配”是同一问题的不同解法。

**06 KGARevion（ICLR 2025）**
- 问题：医疗问答需要可靠的知识密集型推理，单纯检索增强缺少验证。
- 方法：先让 LLM 生成候选三元组，再对照 grounded biomedical KG 验证、过滤错误，保留准确且相关的信息后作答。
- 证据：4 个医疗 QA 基准上比 15 个模型提升 5.2%+；在 3 个自建语义复杂度数据集上提升 10.4%；AfriMed-QA 零样本泛化。
- 启示：“先生成再核验”可以借鉴为回答后的证据检查；我们的轻量版至少应展示“回答依据了哪些三元组”，避免无依据生成。

**07 AMG-RAG（2025）**
- 问题：医学知识快速更新，静态图谱与人工维护成本高。
- 方法：自动构建并持续更新医学 KG，动态链接新发现与复杂概念，同时检索 PubMed/WikiSearch 等最新外部证据，迭代生成回答。
- 证据：MedQA F1 74.1%，MedMCQA 准确率 66.34%，优于更大模型且不增加计算开销。
- 启示：说明“知识更新”是医疗 GraphRAG 的核心挑战；但 agentic 管线偏重，我们的课程项目用“固定 50 病图谱 + 显式兜底”控制复杂度。

**08 MedRAG（WWW 2025）**
- 问题：相似表现的疾病容易误诊，启发式 RAG 的诊断准确率与特异性不足。
- 方法：构建四层分级诊断 KG，动态整合相似 EHR，LLM 推理并主动追问；面向诊断与治疗推荐。
- 证据：DDXPlus + 新加坡 Tan Tock Seng 医院 CPDD 私有数据集，降低误诊率，优于现有 RAG。
- 启示：分层 KG 设计可参考；但它是临床诊断定位，我们的项目必须明确“健康科普、不替代诊断”的边界。

**09 KG-Rank（BioNLP 2024）**
- 问题：医疗长回答 QA 的事实一致性不足，检索到的三元组顺序影响生成。
- 方法：识别问题中的医学实体 → 从医学 KG 检索相关三元组 → 多种 ranking/re-ranking 技术优化三元组顺序 → 注入 LLM。
- 证据：4 个医疗 QA 数据集 ROUGE-L 提升 18%+；扩展到法律/商业/音乐/历史等开放域提升 14%。
- 启示：直接支撑“子图检索后要做相关性排序/截断”，而不是把邻居全塞进 prompt。

**22 MKRAG（AMIA 2024，备选基线）**
- 问题：LLM 在医学 QA 上表现不足且黑箱。
- 方法：透明的医学知识检索增强，把外部医学事实注入 prompt；系统比较不同检索模型与事实数量对性能的影响。
- 证据：MedQA-SMILE 上 Vicuna-7B 准确率 44.46% → 48.54%。
- 启示：医学 RAG 的早期代表性基线；说明“检索到的事实数量”不是越多越好，为我们的 `LIMIT 30` 提供旁证。

#### 2.3 通用 GraphRAG 方法（可迁移）

**10 Edge GraphRAG（2024）**
- 问题：向量 RAG 无法回答针对整个语料的全局性问题。
- 方法：LLM 从源文档抽取实体图，预生成社区摘要；提问时对各社区摘要生成部分回答，再汇总。
- 证据：100 万 token 级语料上，comprehensiveness 与 diversity 优于向量 RAG 基线。
- 启示：GraphRAG 的主流定义之一其实是“全局摘要”，与我们的“局部子图检索”不同；报告要明确区分，避免被问“为什么不用社区摘要”。

**11 LightRAG（2024）**
- 问题：现有 RAG 依赖扁平表示、上下文感知不足，答案碎片化。
- 方法：把图结构引入文本索引与检索，双层检索（低层实体、高层主题），图+向量结合，支持增量更新。
- 证据：检索准确率与效率优于现有方法（摘要未给具体数字，写报告前需查正文表格）。
- 启示：“轻量图增强”的理念与我们的课程路线一致；但非医疗专用，不能直接引用其医疗效果。

**12 HippoRAG（NeurIPS 2024）**
- 问题：LLM 难以高效整合大量新经验，多跳检索成本高。
- 方法：LLM + KG + Personalized PageRank，模拟海马索引理论，实现单步多跳检索。
- 证据：多跳 QA 最高提升 20%；单步检索与 IRCoT 相当或更好，成本低 10~30 倍、快 6~13 倍。
- 启示：多跳图检索是进阶方向；我们的 1~2 跳 + `LIMIT 30` 是低成本折中，可在“局限与展望”里提。

#### 2.4 幻觉评测与生成后核验

**13 MedHallu（EMNLP 2025）**
- 问题：医疗幻觉检测缺少专用基准，通用指标难以发现“看似正确”的错误。
- 方法：从 PubMedQA 构建 10,000 条 QA 对，用受控管线生成幻觉答案；评测多种 SOTA LLM 的二分类检测能力。
- 证据：GPT-4o、Llama-3.1、UltraMedical 等表现不佳，hard 类最佳 F1 仅 0.625；加入领域知识与“not sure”类别可相对提升最多 38%。
- 启示：报告第 3 节评测批判的核心证据；我们的对比实验应记录“事实错误/关键禁忌遗漏”，不能只写“回答更流畅”。

**14 Benchmarking RAG for Medicine（Findings of ACL 2024）**
- 问题：RAG 组件灵活，医学场景缺少最佳实践与系统评测。
- 方法：提出 MIRAGE 基准，覆盖 5 个医学 QA 数据集、7,663 道题；比较零样本、多选、检索增强、仅问题检索等设置。
- 证据：系统比较不同检索器与 LLM 组合，给出医学 RAG 的实践建议（具体结论写正文前回读）。
- 启示：我们的 15~20 题对比实验是其“极小规模版”；可借用其“检索器/生成器/评测设置”三维框架来设计对比表。

**15 CuraView（2026）**
- 问题：出院小结生成中的 faithfulness 幻觉直接威胁患者安全。
- 方法：基于患者级 EHR 构建 GraphRAG 知识图，多智能体闭环“生成-检测”，句子级证据检索与 E1~E4 四档证据分级。
- 证据：Discharge-Me 子集 250 例（50 例测试）；微调 Qwen3-14B 在安全关键的 E4 上 F1 0.831（召回 90.9%、精确率 76.5%），E3+E4 F1 0.823，相对基线提升 50%。
- 启示：证据分级与可解释链是前沿方向；我们的 Streamlit 证据展开可以视为其极简版。注意这是 2026 预印本，引用时标注版本。

### 3. 核心方法横向对比表（初稿）

#### 表 1 · 方法论文（10 篇）

| 文献 | 场景 | 知识源/图结构 | 检索与融合 | 幻觉抑制/约束 | 评测与结果 | 局限/启示 |
|---|---|---|---|---|---|---|
| MedGraphRAG 2025 | 医疗 QA、事实核查、长文生成 | 用户文档 + 可信医学来源 + 受控词表的三元图 | Triple Graph Construction + U-Retrieval（自顶向下精确检索 + 自底向上回答精炼） | 证据来源文档与定义 | 9 医疗 QA + 2 事实核查 + 1 长文生成，全面优于 SOTA | 与本项目最接近；取其证据链思想，不取其重管线 |
| AMG-RAG 2025 | 医疗 QA | 自动构建/持续更新的医学 KG + PubMed/WikiSearch | 动态链接新发现，迭代检索外部证据 | 最新外部证据约束 | MedQA F1 74.1%；MedMCQA 66.34% | 知识更新重要，但 agentic 管线偏重 |
| HyKGE 2025 | 医疗问答 | 医学 KG + 假设性文档 | LLM 生成假设 → 定位/剪枝 KG 检索方向 → 多样化知识 | 假设引导检索，补全不完整查询 | 多个医学 QA 数据集，准确率/可靠性提升（数字待正文核实） | 与我们的实体抽取+模糊匹配问题同源；可借鉴“先假设再检索” |
| MedRAG 2025 | 诊断/治疗推荐 | 四层分级诊断 KG + EHR | 相似 EHR 检索 + KG 推理 + 主动追问 | 鉴别诊断差异约束 | DDXPlus + CPDD，降低误诊率 | 分层 KG 可参考；诊断定位超出科普边界 |
| KG-Rank 2024 | 医疗长回答 QA | 医学 KG | 实体识别 → 三元组检索 → ranking/re-ranking | 相关性排序降低噪声 | 4 个医疗 QA，ROUGE-L +18% | 直接支撑我们的 `LIMIT 30` + 实体匹配 |
| KGARevion 2025 | 生物医学知识密集型 QA | Grounded biomedical KG | LLM 先生成候选三元组 → 对照 KG 验证过滤 | 三元组级验证 | 4 个医疗 QA + AfriMed-QA；+5.2% / +10.4% | “先生成再核验”可借鉴为回答后检查 |
| CuraView 2026 | 出院小结幻觉检测 | 患者级 EHR GraphRAG | 句子级证据检索 + E1~E4 证据分级 | 多智能体闭环生成-检测 | 250 患者；E4 F1 0.831；E3+E4 0.823；+50% | 证据分级适合我们的“证据可追溯”展示 |
| Edge GraphRAG 2024 | 全局摘要/语料问答 | LLM 从文档构建实体图 + 社区摘要 | 社区摘要 map-reduce | 无医疗专用约束 | 1M token 语料，comprehensiveness/diversity 优于 vector RAG | 说明 GraphRAG 有多种形态，我们不是全局摘要路线 |
| LightRAG 2024 | 通用 RAG | 文本索引图 + 向量 | 双层检索 + 增量更新 | 图结构约束上下文 | 检索准确率与效率提升（需查正文数字） | “轻量”理念一致；非医疗专用 |
| HippoRAG 2024 | 多跳 QA | KG + Personalized PageRank | 单步图检索 | 图路径约束 | 多跳 QA 最高 +20%；比 IRCoT 便宜 10~30x、快 6~13x | 多跳检索可扩展；我们的 1~2 跳已够科普 |

#### 表 2 · 综述与基准（5 篇）

| 文献 | 类型 | 核心贡献 | 对本报告的作用 |
|---|---|---|---|
| Agrawal 2024 | 综述 | 把 KG 增强 LLM 分为预训练注入、推理增强、生成后核验三类 | 报告总分类骨架 |
| Peng 2024 | 综述 | GraphRAG 工作流：图索引、图检索、图增强生成 | 2.1 节分类依据 |
| Ma 2025 | 综述 | 按 QA 类型与 KG 角色组织 LLM+KG 问答方法，梳理评测 | 避免概念窄化，连接任务类型 |
| MedHallu 2025 | 基准 | 10,000 条 PubMedQA 派生 QA，系统评测医学幻觉检测 | 第 3 节评测批判的核心证据 |
| Benchmarking RAG 2024 | 基准 | MIRAGE：7,663 题、5 个医学 QA 数据集，比较 RAG 设置 | 对比实验设计的参照 |

> 备选基线 MKRAG（AMIA 2024）不进入核心表；若正文需要“纯医学 RAG”对照，可在 2.1 节末补一句。

### 4. 综述报告结构映射（目标 3000~5000 字）

1. **引言（约 600 字）**：医疗问答高风险背景 → 纯 LLM 幻觉的三种表现（编造事实、遗漏禁忌、知识过时）→ KG/GraphRAG 的定位与本文范围（只谈 `KG → LLM`）。引用 Agrawal、Ma、MedHallu。
2. **核心方法分类进展（约 2200 字）**：
   - 2.1 检索增强型 GraphRAG（分类框架引用 Peng 2024）：Edge、LightRAG、HippoRAG、MedGraphRAG、AMG-RAG、HyKGE、MedRAG。
   - 2.2 约束与排序型：KG-Rank、MedRAG 的分层 KG。
   - 2.3 生成后核验型：KGARevion、CuraView。
   - 2.4 评测与基准：MedHallu、Benchmarking RAG for Medicine。
   - 主体末尾放表 1/表 2 的合并版，作为“核心方法横向对比表”。
3. **挑战与开放问题（约 1000 字）**：图谱不完备与更新滞后、子图噪声与上下文过载、实体链接错误放大幻觉、评测指标失真、临床安全边界与可追溯性。
4. **对实践项目的启发（约 1000 字）**：按下表逐条映射，形成“文献结论 → 我们的设计 → 课程证据”的闭环。
5. **结论（约 200 字）**：轻量 GraphRAG 在课程规模下可行，但必须把“证据可追溯 + 空检索兜底 + 科普边界”写进系统设计。

### 5. 与本项目实践的映射

| 文献结论 | 我们的设计 | 课程证据 |
|---|---|---|
| 子图噪声会稀释注意力（KG-Rank、MedGraphRAG） | 1~2 跳子图 + `LIMIT 30` 三元组 + 证据展示 | `docs/overview/13-GraphRAG与Web应用.md` |
| 实体链接错误会放大幻觉（KGARevion、MedGraphRAG） | 问题抽实体 + `rapidfuzz` 匹配规范节点名 | 问答链路代码与测试记录 |
| 空检索静默回退是隐式幻觉（MedHallu、Agrawal） | 未命中时显式兜底，不伪装图谱证据 | 兜底提示与对比案例 |
| 医疗回答需要可追溯（MedGraphRAG、CuraView） | Streamlit `st.expander` 展示命中三元组 | 界面截图 |
| 文本指标不足以衡量事实正确性（MedHallu） | 15~20 题对比“事实一致性/关键禁忌遗漏/可追溯性” | 基线对比表 |
| 知识更新与图谱不完备（AMG-RAG） | 50 病边界 + 统一免责声明 + 不编造剂量 | 系统提示与 README |

### 6. 引用与维护约束

- 文献库共 22 篇 PDF，存于 `docs/research/26-12-10-医疗GraphRAG参考文献/`；报告正文使用其中 15 篇核心引用，7 篇作为备选/扩展。
- 全部文献于 2026-12-10 通过 arXiv API/ACL Anthology/出版社页面核实题名、作者、年份与版本。
- 部分本地 PDF 是 arXiv 版本，但正文引用按正式发表 venue 标注（HyKGE→ACL 2025、MedGraphRAG→ACL 2025、KG-Rank→BioNLP 2024、Benchmarking RAG→Findings of ACL 2024）。
- PDF 仅作本地阅读，`.gitignore` 已排除 `docs/research/**/*.pdf` 与 `docs/references/*.pdf`，避免公开仓库的版权与体积问题；如需与舍友共享，优先发 arXiv/ACL 官方链接。
- 正文引用数字前必须回读论文正文/表格；摘要只用于筛选，不作为最终数据来源。
- 新增文献时：先核实 DOI/arXiv ID → 下载 PDF → 更新本文件文献池与对比表 → 在报告正文补引用。
- 报告初稿已生成：`docs/research/26-12-10-医疗GraphRAG综述报告.docx`（9 页，正文约 4200 汉字，15 篇核心引用，含表 1 的 8 行方法对比）。
