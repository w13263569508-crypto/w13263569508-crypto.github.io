---
summary: 用样本、特征的形状读懂轴、广播、切片和副本。
---
# Numpy 读码速查（基于 100 题提炼）

## Java 后端读 NumPy 代码：先写出形状

把 `shape` 当成数组的简短接口契约。比如 `scores.shape == (2, 3)` 表示两条样本、三个特征。遇到 `axis` 时，不靠背“按行还是按列”：**先看聚合掉哪一维，再确认剩下什么**。

```python
import numpy as np

scores = np.array([[10, 20, 30], [40, 50, 60]])
assert scores.sum(axis=0).tolist() == [50, 70, 90]  # 去掉样本维
assert scores.sum(axis=1).tolist() == [60, 150]    # 去掉特征维

row_mean = scores.mean(axis=1, keepdims=True)
assert row_mean.shape == (2, 1)
assert (scores - row_mean).tolist() == [[-10, 0, 10], [-10, 0, 10]]
```

![两行三列共用一个广播规则，每行的单个值分配到该行三列](numpy-row-broadcast.jpg)

配图用的是加法。上面减行均值是同一种形状匹配：`(2, 3) - (2, 1)`。实际读代码时，先标出加减两边的形状，然后检查这一步有没有把本该按样本的量用到了特征轴上。

### 动手：看一眼改的是原表还是副本

运行 `col = scores[:, 0]; col[0] = -1`，观察 `scores[0, 0]` 也变成 `-1`。重建原数组，改用 `col = scores[:, 0].copy()` 并重复赋值；原数组仍是 10。这类问题就像 Java 里两个引用指向同一块可变数据。

### 面试自测

- **为什么这里用 `keepdims=True`？** 保留长度为 1 的特征维，得到 `(2, 1)`，明确表示每条样本对应一个均值。
- **所有索引都会返回视图吗？** 不会。基本切片一般返回视图；例如 `scores[:, [0]]` 使用整数数组高级索引，会得到副本。代码会修改中间结果时，要明确是否与原数组共享数据。

下面是原速查表。定位问题时先对照形状和类型，再去查单个 API。


> **目标**：让你看到任何 numpy 代码（包括 Claude Code 生成的）都能秒懂含义。
> **范围**：覆盖 100 题里出现过的全部核心知识点，按"读代码时最先卡住的地方"排列。
> **不需要**：记 API 名字、记参数顺序——这些直接问 Claude Code。

---

## 第一部分：心智模型（90% 的代码都靠这层理解）

### 1. ndarray 三件套：`shape` / `dtype` / `ndim`

每次看到一个数组，先在脑子里念这三个东西，比看代码快 10 倍：

| 属性         | 含义        | 例子                                           |
| ---------- | --------- | -------------------------------------------- |
| `shape`    | 形状（每一维多大） | `(5, 3)` = 5 行 3 列；`(6,7,8)` = 三维            |
| `dtype`    | 每格存什么类型   | `int64` / `float64` / `bool` / `ubyte` / 自定义 |
| `ndim`     | 几维        | = `len(shape)`                               |
| `size`     | 总元素数      | = shape 各维相乘                                 |
| `itemsize` | 每格几字节     | float64 = 8                                  |
| `nbytes`   | 总字节数      | = size × itemsize                            |

### 2. 「轴」(axis) = shape 里的位置

`shape=(5,3)` → axis=0 是行方向(5)，axis=1 是列方向(3)。
**`axis=k` 的含义：沿着这一维操作、把这一维"压扁"。**

```python
arr.sum(axis=0)   # 把行压扁 → 每列各自求和 → 结果 shape=(3,)
arr.sum(axis=1)   # 把列压扁 → 每行各自求和 → 结果 shape=(5,)
arr.sum(axis=(-2,-1))  # 一次压两维（题67）
```

负数轴：`axis=-1` = 最后一维、`axis=-2` = 倒数第二维。

### 3. 视图 vs 拷贝（最常见的坑）

| 操作                | 是视图还是拷贝 | 改动会不会影响原数组 |
| ----------------- | ------- | ---------- |
| `a[1:4]` 切片       | **视图**  | 会          |
| `a[a > 5]` 布尔索引   | **拷贝**  | 不会         |
| `a[[1,3,5]]` 花式索引 | **拷贝**  | 不会         |
| `a.reshape(...)`  | 通常视图    | 会          |
| `a.T` 转置          | 视图      | 会          |
| `a.copy()`        | 拷贝      | 不会         |
| `a.view(...)`     | 视图      | 会          |
| `a.flatten()`     | 拷贝      | 不会         |
| `a.ravel()`       | 尽量视图    | 通常会        |

> 题15 `num[1:-1, 1:-1] = 0` 能改原数组 = 切片是视图。
> 题43 `Z.flags.writeable = False` 把数组锁成只读。

### 4. 广播（broadcasting）—— 形状不一样也能算

**口诀**：从右边对齐 shape，对应位 **要么相等、要么有一个是 1**，否则报错。是 1 的那一维会被"拉伸"，但**不真复制内存**。

```python
np.zeros((5,5)) + np.arange(5)
# (5,5) + (5,)  →  把 (5,) 当 (1,5)，每行都加这一行
```

### 5. 原地 vs 新建（看到 `out=` 就是原地）

```python
a + b              # 新建一个数组
a += b             # 原地，写回 a
np.add(a, b, out=a)  # 原地，写回 a（题35、77 大量出现）
```

看到 `out=` 参数 = **结果直接写到那个数组里、不开新内存**。

---

## 第二部分：创建数组（看到这些写法要秒懂）

```python
# 全 0 / 全 1
np.zeros(10)              # 长度 10 的零向量
np.zeros((10,10))         # 10×10 全 0
np.ones((5,5))            # 全 1

# 单位矩阵 / 对角矩阵
np.eye(3)                 # 3×3 单位矩阵
np.diag([1,2,3,4], k=-1)  # k=-1 表示主对角线下移一行（题18）

# 等差/等距数列
np.arange(10, 50)         # 像 range，左闭右开
np.arange(0, 9).reshape(3,3)
np.linspace(0, 1, 12)     # 0~1 均匀取 12 个，默认两端都包含
np.linspace(0, 1, 11, endpoint=False)  # 不含终点

# 随机
np.random.random((10,10))      # [0,1) 均匀
np.random.uniform(-10, 10, 10) # [-10,10) 均匀
np.random.randint(0, 10, 10)   # 0~9 整数
np.random.rand(5, 10)          # = random，但参数不是元组
np.random.randn(100)           # 标准正态分布（题100）

# 平铺/填充
np.tile(a, (4, 4))                                    # 把 a 当瓷砖贴 4×4 块
np.pad(a, 1, mode='constant', constant_values=0)      # 四周加 1 圈 0
np.broadcast_to(np.arange(5), (5,5))                  # 不复制，只是逻辑上拉成 5×5

# 从生成器吸数据
np.fromiter(gen, dtype=int, count=-1)   # count=-1 表示取到 generator 结束（题38）

# 从字符串读
np.genfromtxt(s, delimiter=",", dtype=int, filling_values=0)  # 题54
```

---

## 第三部分：索引和切片（必懂四种）

### 1. 基本索引
```python
a[2, 3]          # 第 2 行第 3 列
a[1:-1, 1:-1]    # 去掉最外圈
a[::2]           # 每隔一个
a[::-1]          # 反转
a[1::2, ::2]     # 行从1起隔一行 × 列从0起隔一列（题19 棋盘）
```

### 2. 花式索引（用列表/数组当下标）
```python
a[[0, 2, 4]]                  # 挑第 0、2、4 行
a[[0,-1], :] = 0              # 第 0 行和最后一行全置 0（题16）
A[[0, 1]] = A[[1, 0]]         # 交换两行（题72，注意右侧是拷贝所以可行）
```

### 3. 布尔索引
```python
a[a > 5]                       # 选出所有大于 5 的元素
a[(a > 3) & (a < 8)] *= -1     # 范围内的取负（题25）
Z[~E]                          # ~ 是按位取反，~E 表示 E 中 False 的位置
```

> ⚠️ 必须用 `&` `|` `~`，不能用 `and / or / not`；每个条件要加括号。

### 4. 一维下标 ↔ 多维下标
```python
np.unravel_index(99, (6,7,8))   # 一维位置 99 → (1, 5, 3)（题20）
np.ravel_multi_index(...)        # 反过来
```

### 5. 平铺访问
```python
Z.flat[i]    # 当作一维数组的第 i 个（题61）
```

---

## 第四部分：形状和排列变换

```python
a.reshape(3, 3)         # 改形状（元素总数不变）
a.reshape(3, -1)        # -1 = 让 numpy 自己算
a.T                     # 转置
a.flatten()             # 拉成 1 维（拷贝）
a.ravel()               # 拉成 1 维（尽量视图）
a[..., np.newaxis]      # 加一维 = a[..., None]（题71、93）
a[None, :]              # 在前面加一维
np.atleast_2d(a, b)     # 至少 2 维（题52）
np.meshgrid(x, y)       # 把 x、y 配成网格（题46、56）
```

**`...`（Ellipsis）和 `None`（== np.newaxis）**：

```python
a[..., None]      # 在最后加一维
a[None, ...]      # 在最前加一维
arr[:, :, None]   # 同上，在最后加一维（题71）
```

---

## 第五部分：聚合 / 数学

### 聚合（带 axis 参数）
```python
a.sum() / a.mean() / a.std() / a.min() / a.max()
a.sum(axis=0)
a.argmin() / a.argmax()             # 最小/最大值的位置（题45、50）
a.argsort()                          # 排序后对应的索引
np.argpartition(-a, n)[:n]           # 找最大 n 个的快速版（题89）
```

### 数学函数（取整高频）
| 函数                 | 行为          | 1.7 → | -1.7 → |
| ------------------ | ----------- | ----- | ------ |
| `np.floor`         | 向下取整        | 1     | -2     |
| `np.ceil`          | 向上取整        | 2     | -1     |
| `np.round`         | 四舍五入        | 2     | -2     |
| `np.trunc`         | 朝 0 截断      | 1     | -1     |
| `np.sign`          | 符号 ±1/0     | 1     | -1     |
| `np.abs`           | 绝对值         | 1.7   | 1.7    |
| `np.copysign(x,y)` | 把 y 的符号贴到 x |       |        |

### 矩阵运算
```python
np.matmul(A, B)    # 矩阵乘
A @ B              # 等价（推荐）
A.dot(B)           # 等价

np.linalg.svd(Z)         # 奇异值分解（题82）
np.linalg.matrix_rank(Z) # 矩阵的秩
np.linalg.det(C)         # 行列式（题47）
np.linalg.norm(v, axis=1)  # 向量范数（题78）
```

---

## 第六部分：特殊值 nan / inf

**核心认知**：`nan` 谁都不等于（包括它自己）！

```python
np.nan == np.nan     # False ❗
0 * np.nan           # nan（碰 nan 都 nan）
np.nan - np.nan      # nan
np.inf > np.nan      # False（任何比较都是 False）
np.nan in [np.nan]   # True（in 走 is，特殊）
0.3 == 3 * 0.1       # False（浮点精度，不关 numpy 事）

np.isnan(x)          # 判断 nan 必须用这个
np.isnan(Z).all(axis=0)  # 是否整列都是 nan（题60）
```

---

## 第七部分：警告 / 错误处理

```python
defaults = np.seterr(all="ignore")   # 关警告，返回值是「之前的设置」
... 干事 ...
np.seterr(**defaults)                # 还原现场（** 是字典解包）

with np.errstate(all="ignore"):      # 推荐：只在 with 块里关
    ...
```

---

## 第八部分：dtype / 类型转换

### 基本类型
`int8 / int16 / int32 / int64 / uint8(=ubyte) / float32 / float64 / bool`

### 类型转换
```python
a.astype(int)
a.astype(np.float32)
a.view(np.int32)     # 不复制内存，只是换个类型解读（题53）
```

### 类型范围信息
```python
np.iinfo(np.int32).min / .max     # 整型范围（题48）
np.finfo(np.float64).min / .max / .eps   # 浮点范围 + 最小精度
```

### 结构化 dtype（每格是个小柜子）
```python
color = np.dtype([("r", np.ubyte),
                  ("g", np.ubyte),
                  ("b", np.ubyte),
                  ("a", np.ubyte)])
arr = np.zeros(10, dtype=color)
arr[0]['r'] = 255       # 按字段名访问

# 嵌套结构化（题51）
np.zeros(10, [('position', [('x', float), ('y', float)]),
              ('color',    [('r', float), ('g', float), ('b', float)])])
```

---

## 第九部分：日期时间

```python
np.datetime64('today')                 # 今天
np.datetime64('today') - np.timedelta64(1)   # 昨天
np.arange('2016-07', '2016-08', dtype='datetime64[D]')  # 7 月每一天
```
单位代号：`Y / M / D / h / m / s / ms / us / ns`

---

## 第十部分：集合 / 查找类

```python
np.nonzero([1,2,0,0,4,0])     # 非零位置 → (array([0,1,4]),)
np.where(cond, x, y)          # 三目：cond 真取 x、假取 y
np.where(cond)                # 仅一参 = np.nonzero
np.intersect1d(A, B)          # 交集（自动去重排序）
np.union1d(A, B)              # 并集
np.setdiff1d(A, B)            # 差集
np.unique(A)                  # 去重
np.unique(A, axis=0)          # 按行去重（题66、96）
np.array_equal(A, B)          # 形状+值都相等
np.allclose(A, B)             # 数值近似相等（带容差）
```

---

## 第十一部分：高频中级操作

### bincount —— 按整数下标计数/累加（题64、65、68、74、83）
```python
np.bincount(I)                    # 数 I 里每个整数出现几次
np.bincount(I, weights=X)         # 按下标累加 X 的对应值
np.bincount(I).argmax()           # 出现最多的值
np.repeat(np.arange(len(C)), C)   # bincount 的反操作
```

### add.at / 累加器
```python
np.add.at(Z, I, 1)        # 按 I 中的下标给 Z 加 1，重复下标会重复加（题64）
np.add.reduce(Z)          # 等价 np.sum(Z)，但更快（题41）
np.add.reduceat(Z, idx)   # 分段求和（题87 块和）
np.subtract.outer(X, Y)   # 外积版减法 → 形成 (len(X), len(Y)) 矩阵（题47）
```

### 沿轴排序
```python
Z[Z[:,1].argsort()]    # 按第 1 列排序整个数组（题59）
```

### 滑动窗口
```python
from numpy.lib.stride_tricks import sliding_window_view
sliding_window_view(Z, window_shape=3)        # 1D 滑窗（题75、76、81）
sliding_window_view(Z, window_shape=(3, 3))   # 2D 滑窗（题84、87）
```

### 其它常用
```python
np.diff(x)               # 相邻差分（题98）
np.cumsum(a)             # 累积和
np.interp(xnew, x, y)    # 一维线性插值（题98）
np.percentile(arr, [2.5, 97.5])   # 百分位（题100）
np.roll(a, shift, axis)           # 循环位移（题73）
np.put(Z, idx, value)             # 按一维位置批量赋值（题57）
np.random.choice(range(N), k, replace=False)  # 从 0~N-1 抽 k 个不重复
np.unpackbits(a, axis=1)          # 把整数展成二进制位（题95）
```

---

## 第十二部分：einsum（爱因斯坦求和，看到不要慌）

**口诀**：字符串 `'ij,jk->ik'` 描述形状变化——重复的字母是要"求和合并"的轴。

```python
np.einsum('i->', A)         # = np.sum(A)
np.einsum('i,i->i', A, B)   # = A * B（逐元素）
np.einsum('i,i', A, B)      # = np.inner(A, B) 内积
np.einsum('i,j->ij', A, B)  # = np.outer(A, B) 外积
np.einsum('ij,ji->i', A, B) # 取 A@B 的对角线（题69）
np.einsum('ij,ij->i', r, v) # 逐行点积（题78）
```

类似的还有 `np.tensordot`（题86）。

---

## 第十三部分：性能 / 高级 stride 技巧

```python
np.lib.stride_tricks.as_strided(Z, shape, strides)
# 直接操控内存步长，能"零拷贝"做出滑窗、错位矩阵（题76、81、84）
# 危险但快——sliding_window_view 是它的安全封装

np.set_printoptions(threshold=float("inf"))  # 打印不省略（题49）
```

---

## 第十四部分：陷阱合集（看代码必看）

```python
# ① from numpy import * 会覆盖内置 sum（题26）
sum(range(5), -1)                # 9（-1 是 start）
from numpy import *
sum(range(5), -1)                # 调的是 np.sum，-1 是 axis → 10

# ② 链式比较坏掉
Z < Z > Z                        # Python 解释为 (Z<Z) and (Z>Z) → 数组报错

# ③ list × N 和 array × N 不一样
[1,2,3] * 2                      # [1,2,3,1,2,3]
np.array([1,2,3]) * 2            # [2,4,6]

# ④ nan 转 int 行为未定义
np.array([np.nan]).astype(int)   # 警告，结果不可信

# ⑤ 整数除整数 = nan / inf 也合法
np.array(0) / np.array(0)        # nan
np.array(0) // np.array(0)       # 0（带警告）

# ⑥ Z<-Z 不是「Z 小于负 Z」语法歧义
# Python 把它解析成 Z < -Z，是合法的（题27）
```

---

## 第十五部分：读代码时的「翻译模板」

看到一段陌生 numpy 代码，**按这个顺序**在心里念，几乎不会卡：

1. **shape 是什么？** —— 几维、各维多大？
2. **dtype 是什么？** —— 整型、浮点、还是结构化？
3. **这一行在改形状还是改值？** —— reshape / 索引赋值 / 算术
4. **有没有广播？** —— 两侧 shape 不同必有
5. **是视图还是拷贝？** —— 切片是视图；花式索引、布尔索引是拷贝
6. **`axis=` 是哪一维？** —— 沿这一维压扁
7. **有 `out=`、`+=`、`view()` 吗？** —— 那是原地操作，会改原数据
8. **看到 `einsum` / `as_strided` / `bincount`**？ —— 翻这份文档第 11–13 节

---

## 附：100 题里出现过的所有"工具"按主题分类

| 主题    | 用到的 API                                                                                                                                                               |
| ----- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 创建    | zeros, ones, eye, diag, arange, linspace, random.{random,uniform,randint,rand,randn,choice,shuffle}, tile, pad, broadcast_to, fromiter, genfromtxt, meshgrid, indices |
| 形状    | reshape, T, flatten, ravel, newaxis/None, atleast_2d, expand_dims                                                                                                     |
| 索引    | nonzero, where, unravel_index, flat, take, put                                                                                                                        |
| 聚合    | sum, mean, std, min, max, argmin, argmax, argsort, argpartition, all, any, cumsum, diff, percentile                                                                   |
| 数学    | floor, ceil, round, trunc, sign, abs, copysign, sqrt, exp, sin, cos, arctan2, power, negative, logical_not                                                            |
| 矩阵    | matmul, @, dot, linalg.{svd,matrix_rank,det,norm}, tensordot                                                                                                          |
| 类型    | astype, view, dtype, iinfo, finfo                                                                                                                                     |
| 集合    | intersect1d, union1d, setdiff1d, unique, array_equal, allclose, isnan                                                                                                 |
| ufunc | add.at, add.reduce, add.reduceat, subtract.outer, multiply, divide                                                                                                    |
| 高级    | bincount, repeat, roll, einsum, sliding_window_view, stride_tricks.as_strided, ndenumerate, ndindex, nditer                                                           |
| 时间    | datetime64, timedelta64                                                                                                                                               |
| 错误    | seterr, errstate                                                                                                                                                      |
| 打印    | set_printoptions, info                                                                                                                                                |
|       |                                                                                                                                                                       |

---

> **结语**：写 numpy 交给 Claude Code，你的工作转向**审稿**——
> 扫一眼 shape/dtype 是否符合预期、有没有视图陷阱、广播方向对不对、`axis` 是哪一维。
> 这份文档**只为读懂代码服务**，不需要背任何 API。看到陌生 API 就回来翻一下，对应主题查到就够。
