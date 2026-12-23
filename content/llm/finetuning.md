---
title: 大模型实战取舍与微调验证
order: 30
summary: 读懂关键路径，把有限的动手时间留给一次可对比的小规模微调。
---

## 先做到什么程度

- **读和画**：从 tokenizer、Embedding、DecoderLayer 一直跟到 logits 和采样，能指出张量形状的关键变化。
- **亲手跑**：做一次小规模 LoRA/SFT，从整理数据到训练、保存和推理。挑一个允许公开分享的任务，例如把公开、模拟的商品标题转成约定 JSON。
- **理解接口并做小验证**：能调用推理接口，能对照代码说清 batch、采样参数和 KV Cache。后续需要做吞吐与显存权衡时，再单独跑部署实验。

## 多轮 SFT 时，为什么用户消息也要进模型？

从 Java 后端的角度，可以把训练样本看成一个请求上下文和一个评分范围：上下文保留整段对话，评分只关注应该学会生成的回复。**不对用户文本计算损失，不等于模型看不到用户文本。**

假设一个虚构的两轮对话：

- 用户：颜色设为红色；助手：收到。
- 用户：刚才设的颜色是什么？助手：红色。

用九个符号模拟 tokenizer 的输出，每个符号只代表一个玩具 token（实际分词通常不是这样）。角色标记 U、A 分别表示用户和助手；ACK 表示收到，RED 表示回答红色；EOS 表示结束。本例故意把 EOS 纳入训练目标；真实模板是否纳入，需要查看其实际标签。

| token 位置（从 0 开始） | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 输入 | U | red | A | ACK | U | AGAIN | A | RED | EOS |
| 计算对应目标的损失 | 否 | 否 | 否 | 是 | 否 | 否 | 否 | 是 | 是 |

![九个输入符号都保留；仅位置 3 的 ACK、7 的 RED 和 8 的 EOS 是本例损失目标。](sft-assistant-label-mask.webp)

这里至少有两类不同的掩码：

- 因果注意力掩码控制当前预测能使用哪些位置，不能看到未来。
- 损失掩码控制哪些目标参与损失聚合（例如某些 PyTorch 实现中用 -100 标记忽略位置）。它本身不删除输入 token，也不代表前缀中的用户信息不会影响后续输出的梯度。

普通 decoder-only 语言模型预测下一个 token，所以本例是位置 2 的输出预测 ACK（位置 3），位置 6 的输出预测 RED（位置 7），位置 7 的输出预测 EOS（位置 8）。实战中先确认模型或训练器是否已经做了移位，不要再手动移一次。

### 一个可运行的标签与截断检查

下面用 JavaScript 的标准环境模拟交叉熵。我们规定：可见前缀包含 red 时，第二个回复的正确 token 概率为 0.75；把这个用户信息错误地从可见上下文删掉时，概率改为 0.25。这些概率是人工设置的，目的仅是验证计分范围和索引，不是训练后模型的真实预测。

```javascript
const ids = ["U","red","A","ACK","U","AGAIN","A","RED","EOS"];
const targets = new Set([3, 7, 8]);  // this toy template includes EOS, not role markers
const keepAll = ids.map(() => true);
function evaluate(keep, n = ids.length) {
  const rows = [];
  for (let t = 1; t < n; t++) {
    if (!targets.has(t)) continue;
    const visible = ids.slice(0, t).filter((_, i) => keep[i]);
    const p = t === 3 ? 0.8 : t === 8 ? 0.9 : visible.includes("red") ? 0.75 : 0.25;
    rows.push({logit: t - 1, labelIndex: t, target: ids[t], p, loss: -Math.log(p)});
  }
  return {rows, mean: rows.reduce((s, row) => s + row.loss, 0) / rows.length};
}
function check(b) { if (!b) throw Error("assertion failed"); }
const baseline = evaluate(keepAll);
const wrongDrop = evaluate(ids.map((_, i) => i !== 1));
const truncated = evaluate(keepAll, 7);
check(JSON.stringify(baseline.rows.map(r => [r.logit,r.labelIndex,r.target])) ===
      JSON.stringify([[2,3,"ACK"],[6,7,"RED"],[7,8,"EOS"]]));
check(baseline.rows[1].p === .75 && wrongDrop.rows[1].p === .25);
check(Math.abs(wrongDrop.mean - baseline.mean - Math.log(3)/3) < 1e-12);
check(truncated.rows.length === 1 && truncated.rows[0].target === "ACK");
console.log("kept context:", baseline.mean.toFixed(6));
console.log("hidden context:", wrongDrop.mean.toFixed(6));
console.log("truncated supervised targets:", truncated.rows.map(r => r.target));
```

保存为 `sft_check.js` 并执行 `node sft_check.js`，得到：

```text
kept context: 0.205395
hidden context: 0.571599
truncated supervised targets: [ 'ACK' ]
```

三种情况分别验证了：

1. **保留用户上下文**：三个受监督目标都算对位置。
2. **错误隐藏用户颜色**：第二个回复的模拟损失增大，但这不是模型实测结果；概率变化是我们人为定义的。
3. **只保留前七个 token**：数据看起来仍是合法序列，第二个回答的两个目标却都没了。如果只统计样本条数，可能看不到这样的丢失。

练习：把截断长度改为 8，第二轮回答 RED 将保留，但 EOS 丢失。修改断言检查目标列表；再思考实际项目如何统计每轮剩余的监督 token 数，而不是只检查整个样本是否存在标签。

在真实微调前，用将要使用的 tokenizer、chat template、截断和 collator 打印少量合成样本的输入 token、标签和每轮目标数；检查偏移、结束符和 padding。比如 [Hugging Face TRL 的 SFT 文档](https://huggingface.co/docs/trl/en/sft_trainer)说明对话数据可以启用仅监督助手回复的选项，但需要对应的模板生成区间，部分模型族会自动适配。不能只看到配置开关就认为所有训练样本已经正确。

## 一次微调怎么验收

1. 准备带正确答案的训练和留出样例，让训练集和留出集避免近重复。
2. 先用原模型跑同一套留出题，记录提示词、采样配置、模型版本和基线输出。
3. 跑 LoRA/SFT，记录基座、数据版本、训练超参数和适配器版本。
4. 用与基线相同的推理配置重跑，对比 JSON 合法率、字段准确率和分场景错误。
5. 保存改善、退化和无变化的样例，再决定是否值得继续扩数据。

面试时先说明业务目标，再说为什么选择微调，最后给出对照验证。项目记录里以实际跑出来的结果为准。

## 后续问题（参考答案）

- **基座模型、指令微调模型、LoRA 适配器分别是什么？** 基座模型提供预训练权重，指令微调后模型更适合按照指令回答；LoRA 是一种参数高效的适配方法，不是另一种聊天任务。常见线性层权重维度为 $d_{out} \times d_{in}$，冻结基座矩阵 $W$，训练低秩更新 $BA$（通常带缩放因子）。例如 512×512 的单个无偏置矩阵，rank=8 时两个矩阵合计 8192 个可训练参数，而全量是 262144。只比较该矩阵，不代表整模型显存同比减少。见 [LoRA 原论文](https://arxiv.org/abs/2106.09685)。
- **为什么记录训练模板、推理模板和 tokenizer 版本？** 相同自然语言可能变成不同序列，导致角色边界、终止符或标签发生变化。对照验证要固定这些因素，才能把差异归因到适配器或训练方案。
- **格式错误和判断错误如何分开？** 例如要求 JSON 中颜色为 red，输出纯文本 red 属于格式不合格；输出合法 JSON 但颜色为 blue 则是字段错误。合法格式不是正确答案，应该报告解析成功率及按预先定义口径统计的字段与整条正确率，保留失败样本。
