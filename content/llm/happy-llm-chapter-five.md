---
title: Happy-LLM 第五章怎么学
order: 25
summary: 从教材里的 LLaMA2 简化实现，看懂 RMSNorm、RoPE、GQA、SwiGLU 和 forward。
---

第五章动手搭一个 LLaMA2 风格的小模型。我的目标是看懂模型的 forward，能在关键行写对形状，再做一套会产生可比较结果的实验。

## 用教材默认配置走一遍

下面采用 5.1 的示例配置，隐藏维 768，12 层，16 个 Q 头、8 个 KV 头，词表 6,144。取 batch 为 1，输入 3 个 token。一个头的维度是 $768/16=48$。

| 在代码里找什么 | 形状或动作 | 读完要能回答 |
| --- | --- | --- |
| token IDs 和 Embedding | [1, 3] → [1, 3, 768] | 输入里是 token ID 还是浮点向量？ |
| q_proj、k_proj、v_proj | Q 是 [1, 3, 16, 48]，K 和 V 各 [1, 3, 8, 48] | 为什么 K/V 投影只输出 8×48 个特征？ |
| RoPE | 对每个位置的 Q、K 按角度旋转，形状不变 | 为何偏移位置会改变点积分数？ |
| GQA | 16 个 Q 头分 8 组，每组查同一个 KV 头 | 缓存保留了几个位置，几个头？ |
| FFN 与残差 | FFN 中间维变宽，回到输出 [1, 3, 768] | 为什么投影回来才能加输入？ |
| LM Head | [1, 3, 768] → [1, 3, 6144] | 最后一维为什么是词表大小？ |

不同实现可能交换头轴和序列轴的存储顺序。判断代码时要看每条轴代表什么。

## 重点看两处和原版 Transformer 的差异

- **RMSNorm** 用均方根缩放并学习逐维系数，省去 LayerNorm 的减均值步骤。在这一例中它仍对每个 token 的隐藏维进行计算。
- **SwiGLU** 在 FFN 中为输入形成两份投影：一路经过 SiLU 作为门，另一路提供值，两路逐元素相乘，最后投影回隐藏维。面试时可以把它写成 $\operatorname{SiLU}(x W_g)\odot(x W_u)$，再乘下投影。

## 动手：把归一化和门控拆开验算

不用下载模型。先把一个 token 的隐藏向量缩到两维，分别做两个单测。第一个用 `[1,3]` 和各维都加 2 后的 `[3,5]`，对比 RMSNorm 和去均值的 LayerNorm（增益为 1、偏置为 0）。对这组输入，减去均值后都是 `[-1,1]`，所以 LayerNorm 输出相同；RMSNorm 没有减均值，输出不同。这里沿隐藏维归一化，不是把不同 token 混在一起。

第二个单测让两维输入分别走门和值两条投影，各自扩到三维。像 Java 中的两条独立映射：门这一路先过 SiLU，再与值向量逐坐标相乘。注意两路都来自同一个输入，并非拿一个标量开关给整条记录做过滤。

![SwiGLU 前馈层：相同输入走门和值两路，门经 SiLU 后逐元素相乘，再投影回隐藏维。](swiglu-ffn-gate.webp)

```python
from math import exp, isclose, sqrt

def normalize(xs, *, center=False, eps=1e-6):
    mean = sum(xs) / len(xs) if center else 0
    delta = [x - mean for x in xs]
    scale = sqrt(sum(x*x for x in delta) / len(xs) + eps)
    return [x / scale for x in delta]

def linear(xs, weights):
    assert all(len(row) == len(xs) for row in weights)
    return [sum(w*x for w, x in zip(row, xs)) for row in weights]

def silu(x):
    return x / (1 + exp(-x))

x, shifted = [1, 3], [3, 5]
r1, r2 = normalize(x), normalize(shifted)
assert normalize(x, center=True) == normalize(shifted, center=True)
assert not isclose(r1[0], r2[0])
print("RMSNorm", [round(v, 6) for v in r1], [round(v, 6) for v in r2])

# Test the FFN independently; x is its input, not the RMSNorm output above.
gate = linear(x, [[1, 0], [0, 1], [0, 0]])
value = linear(x, [[0, 1], [1, 0], [1, 1]])
gated = [silu(g)*v for g, v in zip(gate, value)]
assert gate == [1, 3, 0] and value == [3, 1, 4] and gated[2] == 0
down = linear(gated, [[1, 0, 1], [0, 1, -1]])
assert len(down) == len(x) and len(gated) == 3
assert isclose(down[0], 2.193175735890015) and isclose(down[1], 2.8577223804673)
print("FFN output", [round(v, 6) for v in down])
```

保存为 `block_parts.py`，运行 `python3 block_parts.py`。RMSNorm 两组输出约为 `[0.447214, 1.341641]`、`[0.727607, 1.212678]`，FFN 输出约为 `[2.193176, 2.857722]`。第三个门分量为 0，对应的值分量即便是 4，乘积也为 0；最后下投影回两维才能与原隐藏态逐坐标做残差相加。SiLU 不是只能取 0 或 1 的门，一般也不是概率。这个实验用的是固定小矩阵，不是教材模型的前向运行，也不比较模型效果。

**再做一步**：只把门投影的第三行从 `[0,0]` 换成 `[1,0]`。第三个门值不再是 0，经 SiLU 后会让第三个乘积变成约 2.924234。先预测下投影的两个输出怎样变化，再修改对应断言自己跑。两者分别加、减这一个量。

## 面试自测

1. **如果改成 MHA，令 KV 头也为 16，其余配置不变？** K、V 每个投影从 384 维增到 768 维。相同序列长度、头维、精度下，理论上每层的 K/V 缓存张量大小各翻倍。
2. **RMSNorm 和 LayerNorm 都会让输入减去均值吗？** 不会。RMSNorm 只按均方根缩放并学习逐维增益；本例两个向量只差一个共同偏移，但 RMSNorm 仍能得到不同输出。
3. **SwiGLU 已经有门和值了，为什么还需要下投影？** 逐元素相乘后的向量仍在 FFN 中间维；下投影将结果映射回模型隐藏维，才便于与同形状的残差相加。

参考：[RMSNorm 原论文](https://arxiv.org/abs/1910.07467) · [GLU 变体原论文](https://arxiv.org/abs/2002.05202)

## 建议实现到哪

- **动手跑**：用很小的配置跑一次 forward，打印 Embedding、Q/K/V、注意力输出和 logits 的形状。再试只换一个未来 token，核对前面位置的 logits 在评估模式下保持一致。
- **看代码走查**：先跟着配置、Attention 和 Block 走一遍。之后查训练循环里目标 token 如何右移、哪些标签不算损失，以及推理时怎样一 token 一 token 更新缓存。
- **实战优先级**：完成小模型前向和掩码验证后，把主要动手时间投入微调。记录基线和微调后的实际差别。

[Happy-LLM 教材](https://datawhalechina.github.io/happy-llm/)
