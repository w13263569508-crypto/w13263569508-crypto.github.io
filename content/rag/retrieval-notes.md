---
title: Elasticsearch 向量检索与 RAG 复盘
order: 10
summary: 用 Java 项目视角讲清切块、Embedding、召回、重排与引用。
---

## 一次完整问答经过什么

1. 按文档结构切块，给每块保留文档 ID、章节路径和可追溯位置。
2. 对片段做 Embedding，在 Elasticsearch 保存向量和过滤字段。
3. 根据问题使用向量、关键词或规则召回候选。先确认正确片段能否进 Top K，再决定是否加重排。
4. 取证据拼上下文，回答时带上具体出处。缺少证据时允许说明缺口。
5. 保留错例，逐段标记是召回、排序、拼接还是生成出了问题。

## 怎么从数据项目讲到面试

属性归一化也用召回，但检索只负责找到候选，后续还要判定是否等价。可以拿「保湿」与「保湿精华」示意：相关性高，语义身份却可能不同。评估时单独记候选是否召回和最终是否误判。

## 面试自测

- 向量相似度高为什么还可能不适合直接当答案？怎样测混合召回有没有收益？
- 结构化过滤放在检索前还是检索后，候选规模和覆盖率会发生什么？
- 评价 RAG 时如何区分召回覆盖、排名质量、证据忠实度和端到端延迟？

后续实践计划：整理一套公开样例，用同一组问题对比关键词、向量和混合召回，记录正确证据首次出现的位置。

## 从 Java 查询到 RAG：先决定什么可以搜

在普通 Java 后端里，用 SQL 查询某一版本的文档时，我们通常会先写 WHERE，再 ORDER BY，最后 LIMIT。向量检索也需要明确候选的资格。Embedding 的相似度只反映模型在某种表示空间中的相关程度，不负责保证内容正确、权限合法或版本最新。

例如搭建一个虚构的文档问答助手，问题是“当前版报告的提交截止日是星期几？”我们给四个片段指定了相似度分数，用来单独讨论过滤策略，不依赖真实 Embedding。

| 片段 | 版本 | 预设分数 | 内容 |
| --- | --- | ---: | --- |
| a | 2025 | 0.99 | 报告截止日：星期五 |
| b | 2025 | 0.95 | 复核人：编辑 |
| c | 2026 | 0.90 | 报告截止日：星期四 |
| d | 2026 | 0.80 | 复核人：编辑 |

假设 2026 是指定版本、Top K 取 2。全局排名前两条是 a,b，之后再丢弃旧版本，结果一条不剩。先限制到指定版本再取前两条，则返回 c,d。正确证据 c 本来就在库中，两个策略使用了相同分数；结果的差异来自候选处理顺序。

![过滤前后的 Top 2 对比，先排序只留下旧版 a、b，过滤后为空；先过滤保留 c、d，再排序得到两个片段](rag-filter-before-topk.webp)

图中的分数、文档和年份都是教学设定。左侧得到零条，右侧得到两条，但右侧两条都不一定能回答当前问题：d 说的是复核人。

### 与 Elasticsearch 的对应关系

在 Elasticsearch 当前文档中，过滤条件放在 kNN 条款内部，表示在近似向量查询时约束候选；如果在 `bool` 查询里把 filter 写成 kNN query 的同级条件，则该过滤发生在向量检索之后。后者可能返回少于 K 的结果，即便符合条件的文档数量足够。

下面是示意请求，假设 `edition` 已映射为 keyword，`embedding` 为维度 3 的 dense_vector，例子里的向量只是占位的数字，实际使用要由同一 Embedding 模型产生。以下请求未连接 Elasticsearch 执行。

```json
{
  "knn": {
    "field": "embedding",
    "query_vector": [0.2, 0.3, 0.5],
    "k": 2,
    "num_candidates": 10,
    "filter": {"term": {"edition": "2026"}}
  },
  "size": 2
}
```

对于近似 HNSW 检索，过滤越严格不代表延迟越低；搜索可能需要探索更多候选。要分别测量延迟和召回，在实际部署版本中确认支持的查询形式及参数。版本约束、访问权限这类硬条件应在服务端执行，不能仅写在提示词里。

参考：[Elastic 官方文档：Filter approximate kNN results](https://www.elastic.co/docs/solutions/search/vector/knn/filtered-knn-search)。

## 小练习：候选找到了，引用就正确了吗？

检索后还要检查回答使用的证据。用 Node.js 直接执行下面的独立 JavaScript 文件（不需要依赖包），验证两种过滤策略和三种引用结果。所有分数由表格直接指定，因此是精确排序的小实验，不是 HNSW、实际 Elasticsearch 或真实 Embedding 的测试。

```javascript
const docs = [
  {id:"a", edition:"2025", score:.99, fact:"report_due=Friday"},
  {id:"b", edition:"2025", score:.95, fact:"review_owner=editor"},
  {id:"c", edition:"2026", score:.90, fact:"report_due=Thursday"},
  {id:"d", edition:"2026", score:.80, fact:"review_owner=editor"},
];
const ranked = [...docs].sort((a,b)=>b.score-a.score);
const current = d=>d.edition==="2026";
const post = ranked.slice(0,2).filter(current);
const pre = ranked.filter(current).slice(0,2);

const grade = (hits,id,fact)=>({
  exists: hits.some(d=>d.id===id),
  supports: hits.some(d=>d.id===id && d.fact===fact)
});
const output = {
  post: post.map(d=>d.id),
  pre: pre.map(d=>d.id),
  correct: grade(pre,"c","report_due=Thursday"),
  wrong: grade(pre,"d","report_due=Thursday"),
  unseen: grade(pre,"c","report_due=Friday")
};
const expected = {
  post:[], pre:["c","d"],
  correct:{exists:true,supports:true},
  wrong:{exists:true,supports:false},
  unseen:{exists:true,supports:false}
};
if(JSON.stringify(output)!==JSON.stringify(expected))
  throw Error("Unexpected results");

if(JSON.stringify(ranked.slice(0,3).filter(current).map(d=>d.id))
    !== JSON.stringify(["c"])) throw Error("Unexpected top3");
console.log(JSON.stringify(output,null,2));
```

输出的关键结果：

| 测试 | 返回片段 | 引用存在 | 支持当前答案 |
| --- | --- | --- | --- |
| 全局 Top 2 后过滤 | 无 | 不适用 | 不适用 |
| 先过滤，再 Top 2 | c,d | 不适用 | 不适用 |
| 引用 c，回答星期四 | c,d | 是 | 是 |
| 引用 d，回答星期四 | c,d | 是 | 否 |
| 引用 c，回答星期五 | c,d | 是 | 否 |

程序中的 supports 只做结构化事实字符串的比较，因为这个数据集是专门设计的；真实自由文本要进一步核对引用片段、事实、否定、时间和适用范围，不能用简单字符串相等冒充语义蕴含评测。

把全局 K 增大到 3，再过滤会返回 c；如果是 4 就返回 c,d。这个例子说明后过滤可能通过增加召回数量来补救，但不能保证每个查询都充足；它还会改变召回成本。证据不足时，说明不知道当前版的答案，不要拿旧版内容凑一个回答。

## 把 RAG 评估拆成可定位的指标

同一个问题的标注正确证据集合只有 {c}。在本例中：

- 后过滤 Top 2：实际返回数 0，正确证据覆盖率 0/1。
- 前过滤 Top 2：实际返回数 2，正确证据覆盖率 1/1，精确率 1/2，第一条就是正确证据，倒数排名 1/1。
- 回答阶段：即使两种引用的存在率都为 1（每种实验分别有一条引用），也只有引用 c 且回答星期四的示例通过事实支持检查。

上线前，先给问题集标注允许使用的文档版本和支持答案的证据；再统一 K，分别比较关键词、向量与混合召回的 Recall@K、MRR、实际返回条数与端到端耗时。重排只能重新组织已经召回的候选，不会自动补回未进入候选集的片段。如果候选覆盖不错但答案错误，继续定位上下文截断、版本冲突、错误引用及生成环节。

## 面试自测参考答案

**为什么相关度高仍不能直接当答案？混合召回怎么评价？** 分数衡量相关性，不验证事实、时效或适用范围。固定问题集和 K，记录正确片段是否进入候选、首次排名及无结果情况，使用同样的约束对比单路和混合召回，再单独测重排。不能只用少数成功截图证明效果。

**结构化过滤先做还是后做？** 前过滤在符合条件的文档中寻找近邻；后过滤先取近邻再排除不合格文档，可能少于 K。对权限或有效版本首先保证硬约束，针对实际向量索引测试过滤选择性、候选数量、召回与延迟，而不是推断过滤一定更快。

**怎样区分召回、排名、忠实度和延迟？** Recall@K 看可用证据覆盖，MRR 或 NDCG 看排名（NDCG 适合有等级标注的相关性）；引用支持检查回答中的事实是否得到引用内容支持；计时把检索、重排和生成分别记录，并观察端到端延迟。最终答案正确与否需要单独评估，不能被检索指标代替。
