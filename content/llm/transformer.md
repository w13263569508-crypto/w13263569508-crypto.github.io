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
