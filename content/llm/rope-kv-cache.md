---
title: RoPE、GQA 与 KV Cache
order: 20
summary: 区分 token 轴和注意力头轴，算清共享了什么、缓存里留下了谁。
---

我之前卡在一句话：「每个字都会变成 Q、K、V，共用一个 KV 后还怎么区分『我』『喜欢』『你』？」先把两个维度拆开：**一个维度数 token，另一个维度数头。GQA 和 MQA 只在头这一维共享。**

## 用三个 token 看清共享

假设有 4 个 Q 头，GQA 用 2 个 KV 头，每头维度是 64。Q0、Q1 查 KV0，Q2、Q3 查 KV1。用 Java 数据表理解，每组都按位置保存三条记录。

| 位置 | KV0 组中保存 | KV1 组中保存 |
| --- | --- | --- |
| 0，我 | K₀(我)、V₀(我) | K₁(我)、V₁(我) |
| 1，喜欢 | K₀(喜欢)、V₀(喜欢) | K₁(喜欢)、V₁(喜欢) |
| 2，你 | K₀(你)、V₀(你) | K₁(你)、V₁(你) |

Q0 和 Q1 共用 KV0 的三条位置记录，但它们用不同的 Q 投影。例如 Q0(你) 和 Q1(你) 参与点积后，可以得到两套不同的注意力权重。

| 结构 | Q 头 | KV 头 | 例子中每层保存的 K 张量 |
| --- | --- | --- | --- |
| MHA | 4 | 4 | 4 × 3 × 64 |
| GQA | 4 | 2 | 2 × 3 × 64 |
| MQA | 4 | 1 | 1 × 3 × 64 |

V 的形状和表中 K 的形状相同。实际缓存还要计入 batch 和模型层数。等长 batch 下，同一头维假设的缓存近似为 $2 \times B \times L \times T \times H_{KV} \times D \times \text{每元素字节数}$。对比上表，在其他条件相同时，GQA 的 KV 存储是 MHA 的一半。


![重绘图：4 个 Q 头分成两组，各组查询自己的 KV 头。](gqa-token-head-redrawn.png)

## KV Cache 里是谁的

以常见的 decoder-only 因果模型为例。输入 prompt 时，每一层把这一段 token 可复用的 K、V 存起来。后续把新 token 喂给这一层时，计算新 token 的 Q、K、V，通过新 Q 查询已有及当前 token 的 K、V，并把新 token 的 K、V 追加进这一层的缓存。

历史 Q 的用途是当时生成其位置的输出，下一步需要的是新 Q 查询历史 K、V。不同层的 K、V 各自生成并各自保存。普通全量因果注意力里，每一步仍需访问它能看到的历史缓存，序列变长依然会增加解码开销。

## RoPE 在旋转什么

以常见实现为例，RoPE 把 Q、K 的特征分成二维小组，根据 token 位置和频率旋转这些二维向量。以一对二维特征 $(1,0)$ 做演示：旋转 90° 后它成了 $(0,1)$。两点各自旋转后再做点积，分数利用的是角度差。对每个二维组有：

$$
(R_m q)^\top(R_n k)=q^\top R_{n-m}k
$$

不同频率让模型能从不同尺度感知位置间距。RoPE 通常应用于 Q 和 K，V 仍负责携带被聚合的内容。

## 解码时，新 token 也要参与本轮注意力

先理解一次完整的时间线。假设 prompt 有两个位置 0、1，prefill 计算并保存这两行 K/V，从最后位置的输出可以预测第一个新 token。把这个新 token 作为位置 2 喂回模型时：

- 4 个 Q 头分别产生自己的 Q，各自只读取所属 KV 组里的位置 0、1、2；
- 当前 token 的 K/V 虽然刚算出来，也必须参与本轮计算。普通因果掩码允许看自己，不允许看未来；
- 后续位置 3 到来时，两组 KV 各有四条位置记录。不是把旧位置压成一条，也不是把 Q 头变少。

![Prefill 保存两个位置的两组 K/V；解码位置 2 时新加一行，四个 Q 头仍按两组读取。](gqa-kv-cache-decode.webp)

用 Java 的逻辑结构理解，就是 `cache[position][kvHead]`。追加一条记录改变的是位置轴；多个查询共享同一个组改变的是头轴。实际张量排列可能不同，不能把这个伪结构当作所有框架的内存布局。

### 做一次可复现的对照

下面用四个二维向量模拟连续输入，固定一层、四个 Q 头、两个 KV 头。为了便于手算，RoPE 每个位置增加 0.5 弧度，Q/K/V 投影也由简单函数给定。它不是实际模型的词向量或训练结果。

把「每次重算整个已知前缀的 K/V」作为参考，与「保留旧 K/V，只计算本轮新 K/V」对照。两条路径使用同一个注意力计算函数，因此检验的是缓存构造是否正确，不是独立验证注意力内核。再故意引入两个错误：遗漏当前行、只将当前 Q 和 K 的 RoPE 位置重置为 0（旧缓存保持原位置）。

```javascript
// Vanilla JavaScript: one layer, one sequence, four Q heads and two KV heads.
const X = [[1,0],[0,2],[2,1],[1,-1]];
const group = [0,0,1,1];
function rot([a,b],p) {
  const c=Math.cos(p*.5), s=Math.sin(p*.5);
  return [a*c-b*s,a*s+b*c];
}
function q([a,b],h) { return [[a,b],[b,-a],[a+b,b],[a,a-b]][h]; }
function kv([a,b],p) {
  return [[rot([a,b],p),[a+b,b]],[rot([b,a+b],p),[a,a-b]]];
}
function out(x,p,rows) {
  return group.map((g,h)=>{
    const [a,b]=rot(q(x,h),p);
    const entries=rows.map(row=>row[g]);
    const scores=entries.map(([[k0,k1]])=>(a*k0+b*k1)/Math.sqrt(2));
    const w=scores.map(s=>Math.exp(s-Math.max(...scores)));
    return [0,1].map(d=>entries.reduce((s,[,v],i)=>s+w[i]*v[d],0)/
                       w.reduce((s,z)=>s+z,0));
  });
}
const close=(a,b)=>a.flat().every((x,i)=>Math.abs(x-b.flat()[i])<1e-12);
const check=(ok,msg)=>{if(!ok) throw Error(msg);};
const cache=X.slice(0,2).map(kv);
const report=[];
for(const t of [2,3]) {
  const current=kv(X[t],t);
  const baseline=out(X[t],t,X.slice(0,t+1).map(kv));
  const cached=out(X[t],t,[...cache,current]);
  const omitted=out(X[t],t,cache);
  const reset=out(X[t],0,[...cache,kv(X[t],0)]);
  check(close(cached,baseline),'all four Q heads match');
  check(!close(cached,omitted),'current position must be visible');
  check(!close(cached,reset),'global position must not reset');
  check(!close([cached[0]],[cached[1]]),'shared KV does not imply equal output');
  cache.push(current);
  check(cache.length===t+1 && cache.every(r=>r.length===2),'token vs KV head count');
  report.push({t,positions:cache.length,kvHeads:2,correct:cached[0].map(x=>+x.toFixed(6)),
    missingCurrent:omitted[0].map(x=>+x.toFixed(6)),resetPosition:reset[0].map(x=>+x.toFixed(6))});
}
const bytes=(L,B,T,H,D,elementBytes)=>2*L*B*T*H*D*elementBytes;
check(bytes(32,1,4096,32,128,2)===2*1024**3,'MHA dense KV');
check(bytes(32,1,4096,8,128,2)===512*1024**2,'GQA dense KV');
check(bytes(32,1,8192,8,128,2)===1024**3,'doubling positions doubles KV');
check(bytes(32,1,4096,1,128,2)===64*1024**2,'MQA dense KV');
console.table(report);
```

复制到 `decode.js`，运行 `node decode.js`。每一步断言检查全部四个 Q 头，下面只展示 Q0 的两个输出分量，保留六位小数。

| 解码位置 | 可见位置 / KV 组数 | 正确输出（缓存与重算一致） | 遗漏当前行 | 当前位置重置为 0 |
| --- | --- | --- | --- | --- |
| 2 | 3 / 2 | [2.677176, 1.250205] | [1.918939, 1.837878] | [2.768098, 0.918057] |
| 3 | 4 / 2 | [1.596425, 0.316785] | [2.342451, 0.932132] | [0.468197, -0.546974] |

注意：本例是固定 GQA 结构的重算与缓存对照，不是在证明 MHA 和 GQA 的输出相同。真实位置编码可能有偏移，物理缓存槽也不一定等于 position ID。

### 缓存占多少内存？

沿用前面的公式，假设 32 层、batch=1、头维 128、32 个 Q 头、4096 个位置、BF16 每元素 2 字节。MHA 取 32 个 KV 头时，K/V 张量占 2 GiB；GQA 取 8 个时为 512 MiB；MQA 取 1 个时为 64 MiB。如果 GQA 的位置数增加到 8192，仅 K/V 张量就增至 1 GiB。这里计算的是理想等长稠密张量的有效载荷，不含模型权重、临时空间、内存碎片、填充和其他实现开销，也不据此推断实际延迟。

**练习**：先把上面代码里的 `[...cache,current]` 改为 `cache`，运行并观察哪个断言失败；恢复后，再只改当前的位置参数为 0。为什么两个错误都不能通过？为什么即使 Q0 和 Q1 共用 KV，也不一定得到相同输出？

## 面试自测

1. 有 32 个 Q 头、8 个 KV 头，每个 KV 头由几个 Q 头共享？
2. MQA 里 prompt 长度是 100 时，每层一个 KV 头有多少个 token 位置？
3. 用一句话分别解释 RoPE、KV Cache、GQA 的职责，再说一次为什么同组 Q 仍然能得到不同注意力分数。
4. 给定 batch、序列长度、层数、KV 头数和头维，估算 BF16 缓存大小。


参考答案：

1. 4 个 Q 头共享一个 KV 头。
2. 仍有 100 个位置；共享的是头，不是 token。
3. RoPE 让 Q/K 的点积包含相对位置信息；KV Cache 复用历史 K/V；GQA 让若干 Q 头共享 KV 投影。Q 不同就可能产生不同点积和输出。
4. 先数 K 与 V 两份，再乘 batch、层、位置、KV 头、头维和每元素字节数。BF16 为 2 字节。位置翻倍时，在上述稠密缓存假设下有效载荷也翻倍。

追问：如果缓存还没落盘（或还没追加到持久结构），本轮是否可以计算？可以，只要参与注意力的输入包含旧 K/V 和当前 K/V；追加时间不是关键，可见范围才是关键。

### 参考

- [RoFormer / RoPE](https://arxiv.org/abs/2104.09864)
- [GQA](https://arxiv.org/abs/2305.13245)
- [Hugging Face：Cache explanation](https://huggingface.co/docs/transformers/en/cache_explanation)
