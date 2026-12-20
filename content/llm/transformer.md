---
title: Transformer 从输入到输出
order: 10
summary: 用「我喜欢你」和具体维度串起 QKV、矩阵计算、掩码、FFN、残差与归一化。
---

这一章整理了学习 Happy-LLM 时讨论的几个问题。例子假设「我」「喜欢」「你」分别是三个 token，真实分词结果取决于 tokenizer。

## Q、K、V 到底是谁的

每个 token 在当前层有一个隐藏向量。把三个向量按行装进矩阵 $X$。想象 Java 里一批三条记录各有 512 个特征，$X$ 的形状就是 $[3,512]$。将 $X$ 分别乘以 $W_Q$、$W_K$、$W_V$，三排记录依然一一对应。Q 用来发起匹配，K 用来参与匹配，V 是匹配后按权重提取的内容。

| 对象 | 示例形状 | 含义 |
| --- | --- | --- |
| X | 3 × 512 | 3 个位置，每个位置有 512 个特征 |
| WQ / WK / WV | 各 512 × 512 | 这一例中是三个独立的可学习投影 |
| 投影后的 Q / K / V | 各 3 × 512 | 每个位置都有自己的三条记录 |
| 拆成 8 头 | 各 8 × 3 × 64 | 每个头看一组 64 维特征 |
| 某头的 QKᵀ | 3 × 3 | 每行一个查询位置，每列一个键位置 |
| 合并后的输出 | 3 × 512 | 每个位置拼回 8 个头，再乘输出投影 |

## 乘完矩阵之后在算什么

取「喜欢」所在的那一行 Q。假设它和「我」「喜欢」「你」点积并缩放后的分数为 2、1、3。对第二行应用因果掩码时，第三列是未来位置，应在 softmax 前设为负无穷。权重近似为 0.73、0.27、0。

如果 $V_{\text{我}}=[2,0]$、$V_{\text{喜欢}}=[0,4]$，这一头的输出约为：

$$
0.73[2,0]+0.27[0,4]=[1.46,1.08]
$$

矩阵乘法把每个查询位置的计算并在一起。把每个 Q 与每个 K 都算一次，得到分数矩阵。对分数的每一行各做一次 softmax，之后乘 V。


![重绘图：我、喜欢、你三行三列的因果注意力矩阵。](attention-causal-redrawn.png)

## 三种注意力用在哪里

| 场景 | Q / K / V 从哪里来 | 可以看哪些位置 |
| --- | --- | --- |
| Encoder self-attention | 都取自 Encoder 当前层的输入 | 一般可看整段输入，有 padding 时需屏蔽 padding |
| Decoder masked self-attention | 都取自 Decoder 当前层的输入 | 只能看当前位置及之前 |
| Encoder–Decoder cross-attention | Q 取自 Decoder，K/V 取自 Encoder 输出 | Decoder 用自己的状态查询源序列 |

原版 Transformer 包含 Encoder 和 Decoder。以 GPT 为代表的 decoder-only 大模型一般用因果 self-attention 叠层，预测下一个 token。读结构图时要先认清是哪个架构。

## 改一个值，检查注意力到底在读谁

把注意力先想成 Java 里的「按相关度加权取数」：Q 是当前要查什么，K 用来打分，V 是最后被加权混合的内容。和 `Map.get(key)` 不同，它可以同时读到多个位置，不一定只取第一名。即使 V 变了，只要 Q 和 K 固定，打分和权重就不会变。

下面用同一组**手工设置的数字**比较两种读法。取当前查询 `[√2, 0]`、三个 Key `[[2,0], [1,1], [3,2]]`，点积再除以 `√2`，得到 `[2, 1, 3]`。三个 Value 分别是 `[2,0]`、`[0,4]`、`[0,8]`。只把最后一个 Value 改成 `[0,80]`，其余都不动。

| 读法 | 第三个位置是谁？ | 三个权重（近似） | 改动前 → 改动后 |
|---|---|---|---|
| Decoder 因果自注意力，查询位于目标第 2 个位置 | 未来的目标位置，被遮住 | 0.731059、0.268941、0 | [1.462117, 1.075766] → 不变 |
| 普通离线 Cross-Attention，源序列无填充 | 源序列第 3 个位置，可见 | 0.244728、0.090031、0.665241 | [0.489457, 5.682050] → [0.489457, 53.579399] |

![两个注意力权重条：因果自注意力给未来目标位置零权重；跨注意力在算例中给第三个源位置约 0.67](attention-masked-vs-cross.webp)

这里特意复用数字，方便只比较可见性和 V 的作用；实际模型里两处注意力的输入和投影并不相同。**因果自注意力里，Q/K/V 都来自目标侧；在 Encoder–Decoder Cross-Attention 里，Q 来自目标侧解码状态，K/V 来自源侧编码输出。** 普通离线翻译可以读完整的可见源序列；如果某些源位置是填充，仍可以遮住，并不是所有 Cross-Attention 都不需要掩码。参见 [Transformer 原论文 §3.1–3.2](https://arxiv.org/abs/1706.03762)。

### 跑一次对照，不用框架

```python
from math import exp, isclose, sqrt

q = [sqrt(2), 0]
keys = [[2, 0], [1, 1], [3, 2]]
values = [[2, 0], [0, 4], [0, 8]]
changed = values[:2] + [[0, 80]]

def read(vs, blocked):
    scores = [sum(a*b for a, b in zip(q, k)) / sqrt(2) for k in keys]
    largest = max(s for i, s in enumerate(scores) if i not in blocked)
    exp_scores = [0.0 if i in blocked else exp(s - largest)
                  for i, s in enumerate(scores)]
    weight = [e / sum(exp_scores) for e in exp_scores]
    output = [sum(w * v[j] for w, v in zip(weight, vs)) for j in range(2)]
    return weight, output

causal_before = read(values, {2})
causal_after = read(changed, {2})
cross_before = read(values, set())
cross_after = read(changed, set())

assert causal_before == causal_after and causal_before[0][2] == 0
assert cross_before[0] == cross_after[0]
assert isclose(causal_before[1][1], 1.075766, abs_tol=1e-6)
assert isclose(cross_before[1][1], 5.682050, abs_tol=1e-6)
assert isclose(cross_after[1][1], 53.579399, abs_tol=1e-6)
for _, output in [causal_before, causal_after, cross_before, cross_after]:
    print([round(x, 6) for x in output])
```

### 面试追问

1. **目标有 2 个位置、源有 3 个位置，跨注意力分数矩阵为什么不是方阵？** 每个目标位置各问一次，每次给 3 个源位置打分，因此单头的分数形状是 `2 × 3`。输出仍有 2 行，每行是对应查询对 V 的加权结果。
2. **为什么不能先做 Softmax，再把未来位置乘零就完事？** 未来位置原本占了分母，乘零以后可见位置的权重之和会小于 1。要在 Softmax 前屏蔽，或者清零后对剩余权重重新归一化；这个练习假设每一行至少有一个位置可读。
3. **只改 V，注意力权重会变吗？** 在这一次计算且 Q、K 固定的前提下，不会。但可见位置的 V 变了，输出可以变。真实模型的后续层可能根据改变后的输出算出不同的 Q 或 K，所以不要把这里的控制实验推广到整个模型。

## FFN、残差和 LayerNorm

- **FFN**：对每个位置单独应用同一套变换。示例是 512 → 2048 → 512，中间有非线性。2048 表示中间层每个位置的特征数。
- **残差**：把子层输出加回子层输入，要求形状一致。原版 Encoder 每层有注意力和 FFN 两个子层，每个各有一个残差。堆 6 层时共有 12 次这种相加。原版 Decoder 每层增加 cross-attention，结构随模型变化。
- **LayerNorm**：在典型 Transformer 中，每个位置对自己的隐藏维做归一化。例如某个位置归一化自己的 512 个数。它不靠 batch 内其他样本统计；该位置进入 LayerNorm 前的向量仍可携带前面注意力引入的上下文。BatchNorm 的训练统计通常跨批次样本，有些输入形状还会跨空间位置。
- **Pre-Norm 与 Post-Norm**：Pre-Norm 在子层前归一化，常见形式是 $x+F(\operatorname{LN}(x))$。Post-Norm 在残差相加后归一化，形式是 $\operatorname{LN}(x+F(x))$。

## 词表大小怎么影响参数量

词表大小 $V$ 是 tokenizer 可以输出的 token ID 数目。Embedding 表通常有 $V \times d_{\text{model}}$ 个参数。语言模型输出投影把每个位置的隐藏向量转换为词表上 $V$ 个分数，若与输入 Embedding 权重绑定，两者共享这一份矩阵。

## 面试自测

1. 说出示例中 $QK^\top$ 的两条轴各对应什么，为什么不是 512 × 512。
2. 面试官给一句「我喜欢你」，用「喜欢」的位置解释掩码、softmax 和 V 加权。
3. 同样的词出现在两个位置时，解释位置、上下文和隐藏状态分别何时产生区别。
4. 给定 6 个 EncoderLayer，数出注意力子层、FFN 子层与残差次数。

### 参考

- [Attention Is All You Need](https://arxiv.org/abs/1706.03762)
- [Happy-LLM](https://datawhalechina.github.io/happy-llm/)
