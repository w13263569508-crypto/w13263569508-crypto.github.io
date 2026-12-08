# Java 程序员 AI 转型学习路线（最终定稿）

> **背景**：2 年大厂 Java 经验，已完成 Python / numpy / pandas 基础与练习
> **学习场景**：白天上班只看在线文档，晚上/周末动手敲代码
> **核心原则**：每个阶段只有一个主线网站，其余资料是字典，卡住才查
> **每周投入**：工作日 1-1.5h/天 + 周末 3h/天

---

## 先看这张路线图

![从样本行、训练流程到对照检查的学习顺序](java-ai-study-loop.jpg)

把图里的三个部分套到一次小实验：左边是一小份有答案的样本，中间是把输入变成预测的过程，右边是把预测和答案逐项对照。**各阶段都可以先做这个小闭环，没必要等数学全部学完才动手。**

| 先做什么 | 有 Java 经验怎么理解 | 学到什么算过关 |
| --- | --- | --- |
| 清洗一张样本表 | 把 DataFrame 想成一张列有明确类型的表，优先看输入形状和缺失值 | 不看速查，独立完成筛选、分组和合并 |
| 跑一个分类基线 | 像写单元测试一样先定样例、留验证数据，再看规则和模型各自错在哪 | 能用一对难例说清精确率和召回率的区别 |
| 跟一次模型前向 | 像读一条方法调用链，每经过一层标注输入和输出的 shape | 能画出 token 到候选分数的过程，说清哪里有 mask |
| 做一个可复现应用 | 像写集成测试，分别检查检索、工具调用、平台回读 | 能复现一条成功和一条失败，并分清失败发生在哪一步 |

如果卡在某个点，只补解这个问题所需的知识。比如 GQA 卡在“共享了谁”，先画 token 轴和头轴，不必提前读完推理框架。面试问“为什么不先上大模型”时，先讲可解释的规则基线，再说明模型解决了哪个具体漏召回或泛化问题。

## 一、主线总览

| 阶段 | 主题 | 唯一主线 | 时长 |
|---|---|---|---|
| 一 | 机器学习 | 《动手学机器学习》 https://hml.boyuai.com/ | 1-1.5 月 |
| 二 | 深度学习 | 《动手学深度学习》 https://zh.d2l.ai/ （配纸质书） | 1.5-2 月 |
| 三 | 大模型原理 | Happy-LLM https://datawhalechina.github.io/happy-llm/ | 约 1 月 |
| 四 | AI 应用 + 项目 | Spring AI / LangChain4j 官方文档 | 1.5-2 月 |

---

## 二、阶段一：机器学习

### 主线
《动手学机器学习》（上交大）：https://hml.boyuai.com/

### 章节取舍
- 精读：线性回归、逻辑回归、梯度下降、模型评估、过拟合、正则化、决策树、集成学习、神经网络入门
- 略读：SVM、贝叶斯（懂思想即可）、聚类、降维
- 跳过：概率图模型等学术章节

### 必做实战
- [ ] Titanic 闭环：特征工程 → 训练 → 交叉验证 → 提交拿排名 https://www.kaggle.com/competitions/titanic
- [ ] House Prices：先抄高票 Notebook 再独立重做 https://www.kaggle.com/competitions/house-prices-advanced-regression-techniques

### 周末加餐（可选）
- 吴恩达 2022 视频（B站搜"吴恩达 机器学习 2022 中英字幕"），只看本周读过的主题做印证
- Lab 练习题库：https://github.com/greyhatguy007/Machine-Learning-Specialization-Coursera

### 字典（卡住才查）
- 公式推导：南瓜书 https://datawhalechina.github.io/pumpkin-book/
- sklearn API：https://sklearn.apachecn.org/
- 面试严谨定义：西瓜书（只精读第 1-2 章）

### 自检问题
1. test 集预处理为什么必须用 train 集的统计量？
2. 交叉验证比单次 train_test_split 好在哪？
3. feature_importances_ 结果符合直觉吗？

---

## 三、阶段二：深度学习

### 主线
- 白天在线读：https://zh.d2l.ai/ （zh-v2.d2l.ai 为同一内容旧域名）
- 晚上：纸质书 + Jupyter 亲手敲代码（不复制粘贴）
- 配套代码：https://github.com/d2l-ai/d2l-zh

### 章节取舍
| 章节 | 处理 |
|---|---|
| 第 1-2 章 | 快速过，重点看张量操作 |
| 第 3-5 章（线性回归/Softmax/MLP） | 精读，从零实现必须敲懂 |
| 第 6-7 章（CNN） | 精读，此后需要 GPU |
| 第 8-10 章（RNN/注意力/Transformer） | 全书重点，能默写能讲解 |
| 优化算法、计算性能等 | 跳过，按需回查 |

### 环境准备
```bash
conda create -n d2l python=3.9 -y
conda activate d2l
pip install torch torchvision d2l
git clone https://github.com/d2l-ai/d2l-zh.git
cd d2l-zh/pytorch && jupyter notebook
```

### GPU 方案（第 6 章起）
- Kaggle 免费 GPU（每周 30h）：https://www.kaggle.com/
- AutoDL 租卡（按小时计费）：https://www.autodl.com/

### 字典（卡住才查）
- 翻译不通顺：LeeDL-Tutorial 对应章节 https://github.com/datawhalechina/leedl-tutorial
- 疑难问题：官方讨论区 https://discuss.d2l.ai/c/chinese-version/16
- 习题答案：https://datawhalechina.github.io/d2l-ai-solutions-manual/
- Transformer 图解：https://jalammar.github.io/illustrated-transformer/
- 实在读不懂：B站"跟李沐学AI"看对应集当答疑

### 里程碑
- [ ] 从零实现线性回归（手写梯度下降）
- [ ] PyTorch 手写 MLP 完成 Fashion-MNIST，准确率 >85%
- [ ] 不看代码画出 Transformer 架构图并解释每层作用

---

## 四、阶段三：大模型原理 Happy-LLM

### 主线
Happy-LLM（中文，从手写注意力到训练自己的 LLM）：https://datawhalechina.github.io/happy-llm/

### 字典
- nanoGPT：https://github.com/karpathy/nanoGPT
- LLMs-from-scratch：https://github.com/rasbt/LLMs-from-scratch
- HF NLP 课程中文版：https://huggingface.co/learn/nlp-course/zh-CN/chapter1/1
- 图解 GPT-2：https://jalammar.github.io/illustrated-gpt2/

### 里程碑
- [ ] 手写 Transformer 各模块（attention 能默写——面试硬通货）
- [ ] 亲手训练一个能生成文本的小 LLM
- [ ] 用 HF Transformers 微调 BERT 完成文本分类

---

## 五、阶段四：AI 应用 + 项目（Java 优势区，简历核心）

### 应用开发
| 内容 | 链接 |
|---|---|
| Spring AI（主线） | https://docs.spring.io/spring-ai/reference/ |
| LangChain4j（主线） | https://docs.langchain4j.dev/ |
| Spring AI Alibaba（中文） | https://java2ai.com/ |
| Prompt 工程中文指南 | https://www.promptingguide.ai/zh |
| LLM-Cookbook（中文） | https://datawhalechina.github.io/llm-cookbook/ |
| RAG 开发 llm-universe（中文） | https://datawhalechina.github.io/llm-universe/ |
| MCP 协议 | https://modelcontextprotocol.io/ |
| Agent 理论（Lilian Weng） | https://lilianweng.github.io/posts/2023-06-23-agent/ |

### 微调与部署
| 内容 | 链接 |
|---|---|
| Self-LLM 开源模型实操（中文） | https://github.com/datawhalechina/self-llm |
| LLaMA-Factory 一站式微调（中文） | https://llamafactory.readthedocs.io/zh-cn/latest/ |
| HF PEFT（LoRA/QLoRA） | https://huggingface.co/docs/peft/index |
| Ollama 本地部署 | https://docs.ollama.com/ |
| vLLM 推理服务 | https://docs.vllm.ai/ |
| EvalScope 模型评测 | https://evalscope.readthedocs.io/zh-cn/latest/ |

### 里程碑（做深 > 做多）
- [ ] Spring AI + 向量数据库实现文档问答 RAG 系统
- [ ] （推荐）LangChain4j 实现简化版 coding agent —— 反向拆解 Claude Code
- [ ] 给 Claude Code 写一个自定义 MCP server
- [ ] 端到端项目：LLaMA-Factory 微调 Qwen → vLLM 部署 → Spring AI 接入

---

## 六、Claude Code 使用纪律（贯穿全程）

| 场景 | 用法 |
|---|---|
| 啃理论 | 当翻译官：用 Java 类比解释（nn.Module ≈ 模板方法模式） |
| 读源码 | 当导游：梳理仓库架构、标注张量 shape 变化 |
| 练习 | 当出题官+评审：出变式题、纠正"Java 味"代码 |
| 英文资料 | 当翻译器：翻译 Notebook markdown 和文档 |
| 调试训练 | 当炼丹助手：loss NaN、不收敛、CUDA OOM 交给它 |
| 红线 | 阶段一~三核心代码必须手写，写完才让它 review；阶段四工程代码放开用 |

---

## 七、每日/每周节奏

| 时间 | 安排 |
|---|---|
| 白天（工位碎片时间） | 读当前阶段的主线在线文档 |
| 晚上（1-1.5h，到点就停） | 敲当天读过的代码 / Lab / Kaggle |
| 周六（约 3h） | 写代码跑实验（不可妥协的重头戏） |
| 周日 | 复盘写笔记/博客（1h）+ 吴恩达视频加餐（可选） |

---

## 八、暂缓内容（半年后按需学）

| 内容 | 时机 | 资源 |
|---|---|---|
| 强化学习 | 想深入 RLHF/DPO 原理时 | 《动手学强化学习》 https://hrl.boyuai.com/ |
| CUDA 原理 | 走推理优化方向时 | PyTorch 官方文档 |
| 蒸馏 | 学完微调自然能懂 | HF 相关博客 |

---

## 九、核心原则

1. **岗位定位**：AI 应用工程师（Java+AI），不是算法岗
2. **阶段四是差异化竞争力**：会用 Java 落地企业级 AI 应用的人少，内部转岗吃香
3. **核心代码手写**：面试手写 attention 不能露馅
4. **项目做深不做多**：1-2 个能讲透的项目 > 5 个 demo
5. **留意公司内的 AI 需求**：主动接内部 AI 小需求，生产经验是最强的转型加速器
6. **可持续 > 冲刺**：头疼就停，到点就睡，能坚持半年比任何单日努力都重要
````

这次是完整版，从头到尾没有截断。全选上面代码块内容，保存为 `AI学习路线.md`，用 Obsidian / Typora / 语雀打开即可，里程碑 `- [ ]` 可直接打勾追踪进度。