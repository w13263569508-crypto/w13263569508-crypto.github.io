# Pandas 读码速查（基于 pandas_exercises 11 章 27 个数据集提炼）


先用一个完整例子建立读码顺序，再按主题查常见写法。后半部分保留了原有练习章节地图。

## 先跑一个例子：从逐行订单到按类目汇总

读到一段 Pandas 代码时，先别背 API。顺着问三句：**这一行少了哪些记录？结果还是一张表吗？最后每一行代表什么？**

![订单先按付款状态筛选，再按类目分组，最后为每个类目输出一行汇总](pandas-filter-group-aggregate.webp)

示意图从左到右分别是筛选、分组、聚合，不代表下例的具体行数。把它类比成 Java Stream，就是 `filter → groupingBy → 下游收集器`；写过 SQL 的话，则是 `WHERE → GROUP BY → COUNT / SUM`。这里用整数分表示金额，不需要额外下载数据。

```python
import pandas as pd

orders = pd.DataFrame({
    "category": ["book", "food", "book", "food"],
    "paid": [True, False, True, True],
    "amount_fen": [3000, 900, 4500, 1200],
})

paid = orders.loc[orders["paid"], ["category", "amount_fen"]]
summary = paid.groupby("category", as_index=False).agg(
    orders=("amount_fen", "size"),
    revenue_fen=("amount_fen", "sum"),
)

assert paid.shape == (3, 2)
assert summary.shape == (2, 3)
assert summary.to_dict("records") == [
    {"category": "book", "orders": 2, "revenue_fen": 7500},
    {"category": "food", "orders": 1, "revenue_fen": 1200},
]
```

- `loc[行条件, 列名]` 先过滤，再保留需要的列。被过滤的是未支付的 `food`，不是整个类目。
- `groupby` 只定义分组；调用 `agg` 才得到每组一行的结果。`as_index=False` 让类目仍是普通列。
- `orders=("amount_fen", "size")` 的左边是输出列名，右边是输入列和聚合方法。它数的是组里的行数；如果只数非空金额，要改用 `count`。

**动手试试**：把未支付那条的 `paid` 改成 `True`。不看输出，先预测 `food` 会变成几单、多少分，再改断言验证。答案：2 单，2,100 分；汇总仍然是两行三列。

**面试追问**

1. 顾客想在每条订单旁看见该类目总金额，用 `agg` 还是 `transform`？用 `transform("sum")`；它保留每条订单，把同组的总额填回各行。
2. 为什么同时准备 `size` 和 `count`？空金额不代表订单不存在。`size` 数行，`count` 不计选定列中的缺失值。
3. 两个 Series 的顺序不同，还能直接相加吗？先看索引。Pandas 按标签配对，不保证按第几行相加；只有明确想按位置配对，才先统一行顺序并重置索引。


## 第一部分：心智模型

### 1. 两个核心对象：`Series` 和 `DataFrame`

| 对象           | 是什么             | 类比           |
| ------------ | --------------- | ------------ |
| `Series`     | 一维带索引数组         | Excel 的一列    |
| `DataFrame`  | 二维带行索引+列名的表     | Excel 的一整张表  |
| `Index`      | 行/列的"门牌号"，本身是对象 | 字典的 key，但可重复 |
| `MultiIndex` | 多层索引（层级化）       | 树状目录         |

**每次拿到一个 df，用这五项检查有哪些行和列：**

| 属性 / 方法     | 含义                  |
| ---------- | ------------------- |
| `df.shape` | `(行数, 列数)` 元组       |
| `df.dtypes` | 每列的类型               |
| `df.columns` | 列名（Index 对象，可当 list） |
| `df.index` | 行索引                  |
| `df.info()` | 体检报告：行数+每列非空数+dtype+内存 |

```python
chipo.shape       # (4622, 5)
chipo.columns     # Index(['order_id', 'quantity', 'item_name', ...])
chipo.index       # RangeIndex(start=0, stop=4622, step=1)
chipo.info()      # 一张表的"全身体检"
chipo.dtypes      # 每列的 dtype
```

### 2. 「轴」（axis）= 你在哪个方向上动手

最容易把人绕晕的概念，但有个**超简单的记法**：

> **`axis=0` = 一列一列往下看（每列自己算自己的）**
> **`axis=1` = 一行一行往右看（每行自己算自己的）**

举个例子，假设有这张成绩表 `df`：

```
       语文  数学  英语
张三    80    90    70
李四    60    50    80
王五    90    85    95
```

```python
df.sum(axis=0)
# 每列加自己 → 三个语文加一起、三个数学加一起、三个英语加一起
# 结果: 语文 230, 数学 225, 英语 245

df.sum(axis=1)
# 每行加自己 → 张三总分 240, 李四 190, 王五 270
```

**判断 axis 用哪个的口诀**：你想留下哪个方向，axis 就填**另一个**。
- 想看每个学生的总分（留下"行/学生"）→ 把"列/科目"加掉 → `axis=1`
- 想看每个科目的总分（留下"列/科目"）→ 把"行/学生"加掉 → `axis=0`

```python
df.drop('语文', axis=1)   # 删一整列 → axis=1
df.drop('张三', axis=0)   # 删一整行 → axis=0
df.dropna(axis=0)         # 删含 NaN 的行
df.apply(f, axis=1)       # 把每一行整体喂给 f（按行处理）
```

> 同义词：`axis='index'` ≡ `axis=0`、`axis='columns'` ≡ `axis=1`。

### 3. 索引对齐（pandas 最坑的一点）

**pandas 做加减乘除时，不是按位置算，而是先按行索引（index）配对再算。**

举例对比：

```python
s1 = pd.Series([10, 20, 30], index=['a', 'b', 'c'])
s2 = pd.Series([1,  2,  3 ], index=['b', 'c', 'd'])

s1 + s2
# 结果:
# a    NaN       ← s2 没有 'a'，对不上 → NaN
# b    21        ← 20 + 1，因为 b 配 b
# c    32        ← 30 + 2
# d    NaN       ← s1 没有 'd'
```

看，结果不是 `[11, 22, 33]`（按位置加），而是按 **index 名字** 配对！

**这就是为什么 `reset_index` 和 `set_index` 这么重要**：
- 两张表算不出对的结果 → 多半是 index 没对齐
- 想强制按"第几行"对，先 `reset_index(drop=True)` 把 index 变成 0,1,2,...

```python
df['a'] / df['b']     # 同一行的 a 列除以 b 列（按 index 内对齐，所以总对）
```

### 4. 要改原表，直接对原表赋值

旧版本的切片可能是视图，也可能是副本，不能依赖切片来修改原表。Pandas 3.0 起，Copy-on-Write 是唯一模式：修改取出的结果，不会连带修改原表；链式赋值也不能更新原表。想改原表，直接对 `df.loc[行条件, 列名]` 赋值；想保留独立副本，可以显式调用 `.copy()`。

```python
df = pd.DataFrame({"name": ["张三", "李四"], "age": [20, 30]})
df.loc[df["age"] > 25, "name"] = "old"
assert df["name"].tolist() == ["张三", "old"]
```

参见 [Pandas 官方文档：Copy-on-Write](https://pandas.pydata.org/docs/user_guide/copy_on_write.html)。

### 5. 原地 vs 新建 —— pandas 默认是"洁癖"，不动原表

```python
df.sort_values('x')                  # ← 返回一个排好序的新 df，原 df 没动！
df.sort_values('x', inplace=True)    # 在当前 DataFrame 上改
df = df.sort_values('x')             # 让变量指向排序结果；其他引用不随之更换
```

**初学者最常见的 bug**：

```python
df.dropna()        # 写了这行以为 NaN 被删了，结果 df 一行没少
df = df.dropna()   # 这样才真的删
```

> 现代 pandas 推荐**不要用 `inplace=True`**，全部用 `df = df.xxx(...)` 风格，更清楚也方便链式调用。

### 6. 缺失值 NaN —— 谁都不等于它自己

```python
import numpy as np

np.nan == np.nan        # False ❗ NaN 连自己都不等于
np.nan == None          # False
np.nan > 0              # False
np.nan < 0              # False
```

所以**不能用 `==` 找 NaN**，必须用专门方法：

```python
df['x'].isnull()        # 等价 df['x'].isna()，返回布尔 Series
df['x'].notnull()       # 等价 notna
df['x'].isnull().sum()  # 这列有几个 NaN（True 当 1 加）

df.dropna()             # 删任何含 NaN 的行
df.dropna(axis=1)       # 删任何含 NaN 的列
df.fillna(0)            # 用 0 填 NaN
df.fillna(df.mean())    # 用每列均值填 NaN（典型套路）
```

---

## 第二部分：读数据 / 看数据（每个练习的开头）

```python
import pandas as pd
import numpy as np

# 最常用的瑞士军刀
chipo = pd.read_csv(url, sep='\t')              # TSV → 指定 sep='\t'
users = pd.read_table(url, sep='|', index_col='user_id')  # read_table 默认 sep='\t'
df    = pd.read_csv(url, parse_dates=[0])        # 读时直接解析日期列
df    = pd.read_csv(url, sep="\s+", header=None) # 多空格分隔 + 没表头
df    = pd.read_csv(url, names=cols)             # 没表头时手动给列名
df    = pd.read_csv(url, skiprows=1, nrows=100)  # 跳行 / 限行
df    = pd.read_csv(url, na_values=['?'])        # 把 '?' 当成 NaN

# 看
df.head()        # 前 5 行
df.head(10)
df.tail(3)
df.sample(5)     # 随机抽 5 行
df.info()        # ★ 必看：行数、每列非空、dtype、内存
df.describe()    # 数值列：count/mean/std/min/25%/50%/75%/max
df.describe(include='all')   # 含字符串列
df.dtypes
df.shape
df.columns
df.index
df.values        # 底层 numpy array（不带索引）
df.memory_usage()
```

**常见数据集来源**：直接 `pd.read_csv('https://raw.githubusercontent.com/.../xxx.csv')` 读 GitHub raw，不用先下载。

---

## 第三部分：选数据（四大流派）

> **先打个底**：pandas 给了 4 种取数据的方式，刚学很容易混。一图概括 ——
>
> - `[]`：**直觉派**。`df['列名']` 取列，`df[切片]` 取行。但混用容易踩坑。
> - `loc`：**按名字**取行列。"我要叫张三那行的语文那列"。
> - `iloc`：**按位置**取行列。"我要第 0 行第 2 列"，不管它叫啥。
> - `at` / `iat`：单个格子专用、最快版，几乎只取标量。

### 1. 中括号 `[]` —— 直觉但容易踩坑

```python
df['col']        # 选一列 → Series
df[['a', 'b']]   # 选多列 → DataFrame（注意双重方括号）
df[0:3]          # 选行（切片！不是列！）
df[df['age']>20] # 布尔索引选行
```

**为什么有"单层 vs 双层方括号"？** 一个例子看懂：

```python
df['age']      # → Series：[20, 30, 40]，一维
df[['age']]    # → DataFrame：还是一张表（一列），二维
# 应用：sklearn 训练时 X 必须是二维，所以用 df[['age']]
```

> ⚠️ 单 `[]` **不能用整数索引行**（`df[0]` 会去找列名为 0 的列）。要按位置取行用 `iloc`。

### 2. `.loc[]` —— 按"名字"取（label）

```python
df.loc[5]                       # 索引值=5 的那一行
df.loc[2:4]                     # 标签 2 到 4（★ 闭区间，含 4）
df.loc[:, 'a':'c']              # 列 a 到 c（含 c）
df.loc[df['x']>0, 'name']       # 布尔行 + 指定列
df.loc[df['x']>0, ['a','b']]    # 布尔行 + 多列
df.loc[5, 'name'] = 'Tom'       # 单步原地改值（不会触发警告）
```

**举例**（上面的成绩表，假设把"姓名"设成 index）：

```python
df.loc['张三']                   # 张三那一整行 → Series
df.loc['张三', '数学']            # 张三的数学 → 90
df.loc['张三':'李四', '语文':'数学']  # 张三到李四（含李四） × 语文到数学（含数学）
df.loc[df['数学'] > 80, '英语']   # 数学>80 的人的英语成绩
```

### 3. `.iloc[]` —— 按"第几个"取（integer location）

```python
df.iloc[0]            # 第 0 行
df.iloc[0:3]          # 前 3 行（左闭右开，不含 3）
df.iloc[:, 0]         # 第 0 列
df.iloc[3:7, 3:6]     # 行位置 3~6、列位置 3~5（Euro12 题型）
df.iloc[-1]           # 最后一行
df.iloc[[0, 2, 4]]    # 花式索引
```

**`loc` 和 `iloc` 最爱坑人的差别（闭区间 vs 半开）**：

```python
# 假设 index 是 [10, 20, 30, 40, 50]
df.loc[20:40]    # → 标签 20、30、40 三行（★含尾）
df.iloc[1:3]     # → 第 1、2 两行（★不含 3，跟 Python 切片一样）
```

> **一句话记牢**：`loc` 用名字 + 闭区间；`iloc` 用位置 + 左闭右开。

### 4. `.at[]` / `.iat[]` —— 单个格子（最快）

```python
df.at[5, 'name']     # 等价 loc[5, 'name']，但只能取标量
df.iat[0, 2]         # 等价 iloc[0, 2]
```

> 跟 `loc/iloc` 的区别：只能取**一个**值，不能切片。但比 `loc` 快很多，循环里大量取单值时用这个。

### 5. 布尔过滤（最常用）

```python
df[df['quantity'] > 1]
df[(df['x'] > 0) & (df['y'] < 5)]   # ★ 必须 & 不能 and，且每个条件加括号
df[df['name'].isin(['A','B'])]      # 在集合内
df[~df['name'].isin(['A','B'])]     # 不在集合内（~ 取反）
df[df['name'].str.startswith('Mr')] # 字符串方法（见下文 str accessor）
df[df['date'].between('2020', '2021')]
df.query('x > 0 and y < 5')         # 字符串表达式（少用）
```

**最常见的报错**：

```python
df[df.x > 0 & df.y < 5]            # ❌ 报错：& 优先级比 > 高
df[(df.x > 0) & (df.y < 5)]        # ✅ 必须给每个条件加括号

df[df.x > 0 and df.y < 5]          # ❌ 报错：Series 不能整体当真值
# 因为 Python 的 and 想问"这一整列是 True 还是 False？" → pandas 答不出来
```

---

## 第四部分：列的增删改

```python
# 新增列
df['total'] = df['price'] * df['qty']      # 直接赋值
df = df.assign(total=lambda d: d.price * d.qty)  # 链式风格

# 改列名
df.rename(columns={'old': 'new'})
df.columns = ['a', 'b', 'c']               # 整体替换

# 删列
df.drop(columns=['a', 'b'])
df.drop('a', axis=1)
del df['a']

# 类型转换
df['price'] = df['price'].astype(float)
df['date']  = pd.to_datetime(df['date'])
df['cat']   = df['cat'].astype('category')
```

### 字符串处理（`.str` 访问器）

```python
chipo['item_price'].str.replace('$', '').astype(float)   # 去 $ 转 float（02.Chipotle 经典题）
df['name'].str.lower()
df['name'].str.upper()
df['name'].str.strip()
df['name'].str.contains('pizza', case=False, na=False)
df['name'].str.startswith('Mr')
df['name'].str.len()
df['name'].str.split(' ')
df['name'].str.split(' ', expand=True)   # 展开成多列
df['name'].str.extract(r'(\d+)')         # 正则提取
```

> 看到 `.str.xxx`：先把整列当字符串、再对每个元素调 xxx。

### 时间处理（`.dt` 访问器）

```python
df['date'] = pd.to_datetime(df['date'])
df['date'].dt.year
df['date'].dt.month
df['date'].dt.day
df['date'].dt.dayofweek          # 0=周一
df['date'].dt.day_name()
df['date'].dt.isocalendar().week # ISO 周数
df['date'] - pd.Timedelta(days=1)
pd.date_range('2020-01-01', periods=10, freq='D')
```

> Apple_Stock / Wind / Investor_Flow / Getting_Financial_Data 全都是 `to_datetime` + `set_index('date')` + `resample(...)` 三连。

---

## 第五部分：apply / map / 三件套

刚接触时分不清 `map` / `apply` / `applymap`，**先看这个对照表**：

| 方法            | 作用对象   | 喂给函数的东西        | 典型用途              |
| ------------- | ------ | -------------- | ----------------- |
| `s.map(f)`    | Series | 一个个**元素**       | 元素级映射 / 字典查找替换    |
| `s.apply(f)`  | Series | 一个个**元素**       | 和 map 类似（但能传额外参数）  |
| `df.apply(f)` | DataFrame | 默认一**列**（一个 Series） | 列汇总 / 跨列计算（axis=1）|
| `df.applymap(f)`（旧版本） | DataFrame | 每个**单元格** | 改用 `df.map(f)`     |

**用具体例子看四者区别**，假设有这张表：

```
   姓名    年龄
0  zhang   20
1  li      30
```

```python
# ① s.map：每个元素调一次函数
df['年龄'].map(lambda x: x + 1)
# → 0  21
#   1  31

# ② s.map 配字典 = "查字典替换"
df['姓名'].map({'zhang': '张三', 'li': '李四'})

# ③ df.apply(axis=0)：默认每列丢进函数（函数收到的是 Series）
df.apply(lambda col: col.max() - col.min())
# 注意 col 是一整列！

# ④ df.apply(axis=1)：每行丢进函数（函数收到的是 Series，列名当 key）
df['描述'] = df.apply(lambda row: f"{row['姓名']}今年{row['年龄']}岁", axis=1)
# 跨列计算就靠这个

# ⑤ df.applymap / df.map：每个单元格各调一次
df[['姓名']].map(lambda s: s.capitalize())   # 'zhang' → 'Zhang'
```

**真实练习里出现过的**（04.Students）：

```python
# 把 Mjob、Fjob 两列的字符串全部首字母大写
df[['Mjob','Fjob']].applymap(lambda s: s.capitalize())   # 老版本写法；3.0 起移除
df[['Mjob','Fjob']].map(lambda s: s.capitalize())        # pandas ≥ 2.1

# BMI 跨列计算
df['bmi'] = df.apply(lambda r: r['kg'] / r['m']**2, axis=1)

# 多列聚合
df.groupby('g').agg({'x':'sum', 'y':'mean'})
df.groupby('g').agg(['min','max','mean'])
```

> **一句话记牢**：
> - 单列一对一变换 → `map`
> - 多列联合算成新列 → `apply(..., axis=1)`
> - 分组后算每组的统计量 → `groupby().agg()`

---

## 第六部分：分组 GroupBy（pandas 最常考的事）

**核心口诀：split → apply → combine（拆 → 算 → 拼）。**

举个最容易懂的例子：你有全班学生的成绩表，想算"每个班的平均分"。
1. **split**：按"班级"列把表拆成几小份（每个班一份）
2. **apply**：每一份分别算平均分
3. **combine**：把所有班的结果拼回一张小表

```python
df.groupby('班级')['成绩'].mean()
# 班级
# 一班   85.3
# 二班   78.1
# 三班   90.7
```

> ⚠️ **重点**：`df.groupby('班级')` 本身不算东西，它只是"分好组了等指令"。**必须跟一个动作**（`.sum() / .mean() / .agg(...) / .apply(...)`）才出结果。

### 常见写法

```python
# 单列分组 + 单聚合
chipo.groupby('item_name')['quantity'].sum()       # → Series
chipo.groupby('item_name')[['quantity']].sum()     # → DataFrame（双方括号）

# 多列分组（生成 MultiIndex）
df.groupby(['country', 'year']).mean()

# 多聚合：agg
df.groupby('g').agg(['min', 'max', 'mean'])        # 每列都算这三个
df.groupby('g').agg({'x': 'sum',
                     'y': ['mean','std'],
                     'z': lambda s: s.max()-s.min()})

# 聚合后改列名（pandas ≥ 0.25 命名聚合）
df.groupby('g').agg(total=('x','sum'),
                    avg_y=('y','mean'))

# 各种 size / count
df.groupby('g').size()             # 每组多少行（不含 NaN 处理差异）
df.groupby('g').count()            # 每列非 NaN 计数
df.groupby('g')['x'].nunique()     # 每组不同值的个数

# groupby + apply：自己定义聚合
df.groupby('g').apply(lambda d: d.nlargest(3, 'x'))   # 每组前 3

# 分组后排序（03.Occupation 经典）
df.groupby('occupation').age.mean().sort_values(ascending=False)
df.groupby(['occupation','gender']).agg({'gender':'count'})

# 分组 + 跨组占比（占比题）
g = df.groupby(['occupation','gender']).agg({'gender':'count'})
g.div(df.groupby('occupation').size(), level='occupation') * 100
```

### `transform` vs `agg` vs `apply` 的区别

最容易绕的是 **transform**，但它解决的问题超常见。

| 方法          | 返回形状       | 用途                    |
| ----------- | ---------- | --------------------- |
| `agg`       | 每组缩成 1 行   | 求和、均值、自定义聚合           |
| `transform` | **保持原长度**  | 给每行加"本组均值"这种衍生列       |
| `apply`     | 任意（最灵活也最慢） | 写不出 agg/transform 时兜底 |

**举例感受 transform 的妙用**：

假设 10000 个学生的成绩表，你想给每行加一列"本班平均分"（每个学生都看到自己班的均值）：

```python
# ❌ 用 agg 不行 —— agg 把每组缩成 1 行，丢失原始 10000 行
df.groupby('班级')['成绩'].mean()   # 只剩 3 行（3 个班）

# ✅ transform —— 算每组的均值，但"广播"回每一行
df['班级均值'] = df.groupby('班级')['成绩'].transform('mean')
# 每个学生都拿到他班的均值（同班的人这列值一样）

# 进阶：算每行的"组内 z-score"（标准化）
df['z'] = df.groupby('班级')['成绩'].transform(lambda s: (s - s.mean()) / s.std())
df['班级人数'] = df.groupby('班级')['成绩'].transform('count')
```

> 一句话：**`agg` 缩、`transform` 不缩、`apply` 啥都能但慢。**

### `unstack` / `stack` —— 把分组结果摊开成宽表

groupby 多列后会得到"长表"（MultiIndex Series），看着累。`unstack` 把它摊成"宽表"，一眼看完。

**举例**：

```python
df.groupby(['regiment','company']).size()
# regiment   company
# Dragoons    1st       2
#             2nd       3
# Nighthawks  1st       4
#             2nd       1
# dtype: int64                       ← 长表，看着累

df.groupby(['regiment','company']).size().unstack()
# company     1st  2nd
# regiment
# Dragoons     2    3                ← 宽表，一眼看完
# Nighthawks   4    1
```

```python
df.groupby('regiment').describe().unstack()            # 03.Regiment 经典
```

---

## 第七部分：合并 / 拼接

三种方法很容易混，**先看用什么场景**：

| 方法       | 场景一句话                     | 类比 SQL          |
| -------- | ------------------------- | --------------- |
| `concat` | 几张**长得一样**的表，上下接起来 / 左右接起来 | UNION ALL       |
| `merge`  | 两张表**通过共同的列**配对           | JOIN（最像 SQL）    |
| `join`   | 两张表**通过 index**配对          | merge 的 index 版 |

### `concat` —— 拼起来（不看键，按索引对齐）

**例子：上下拼接**（拼接 2 年的销售记录）

```python
df_2023 = pd.DataFrame({'name':['A','B'], 'sales':[100, 200]})
df_2024 = pd.DataFrame({'name':['C','D'], 'sales':[300, 400]})

pd.concat([df_2023, df_2024])
#   name  sales
# 0   A    100
# 1   B    200
# 0   C    300        ← ★ 索引重复了！
# 1   D    400

pd.concat([df_2023, df_2024], ignore_index=True)
#   name  sales
# 0   A    100
# 1   B    200
# 2   C    300        ← 索引重排 0..n-1
# 3   D    400
```

**例子：左右拼接**

```python
pd.concat([df1, df2], axis=1)               # 左右拼成更宽的表
pd.concat([s1, s2, s3], axis=1).reset_index()   # 05.Housing 经典：3 个 Series 拼成 DataFrame
```

### `merge` —— 按键 JOIN（最像 SQL）

**例子**：学生表 + 成绩表，按 `student_id` 配对：

```python
students = pd.DataFrame({'student_id':[1,2,3], 'name':['张三','李四','王五']})
scores   = pd.DataFrame({'student_id':[1,2,4], 'score':[90,80,70]})

pd.merge(students, scores, on='student_id')          # inner：只保留两边都有的
#   student_id  name  score
# 0         1   张三    90
# 1         2   李四    80         ← 张三李四，王五没成绩被丢、id=4 也被丢

pd.merge(students, scores, on='student_id', how='left')   # 保留左表全部
# 多出 王五 → score 为 NaN

pd.merge(students, scores, on='student_id', how='outer')  # 两边都保留
# 多出 王五 score NaN 和 id=4 name NaN
```

**其他常见参数**：

```python
pd.merge(left, right, left_on='id', right_on='uid')   # 列名不同时分别指定
pd.merge(left, right, on=['a','b'])                   # 多键配对
pd.merge(left, right, on='k', suffixes=('_x','_y'))   # 重名列加后缀

# DataFrame 也有 merge 方法（链式风格更常见）
all_data.merge(data3, on='subject_id')
all_data.merge(data3, on='subject_id', how='outer')
```

### `join` —— 按 index 合并（用得少）

```python
df1.join(df2, how='left')           # 默认按 index
df1.set_index('k').join(df2.set_index('k'))   # 等价 merge on='k'
```

> **记牢这句话**：
> - 几张表上下罗起来 → `concat`
> - 想 SQL JOIN → `merge`
> - 已经设好 index 想拼 → `join`

---

## 第八部分：重塑（pivot / melt / stack）

这一节本质就两个动作：**"长表 ↔ 宽表" 互转**。

**先看什么是长表 vs 宽表**：

```
# 长表（一行一个观测）           # 宽表（一行一个对象）
姓名  科目  分数                  姓名  语文  数学  英语
张三  语文  80                    张三   80    90    70
张三  数学  90                    李四   60    50    80
张三  英语  70                    王五   90    85    95
李四  语文  60
李四  数学  50
李四  英语  80
...
```

数据库喜欢长表（一行一记录），看分析报表喜欢宽表（一目了然）。pandas 在两者之间切换。

### `pivot` —— 长 → 宽（一对一）

```python
df.pivot(index='姓名', columns='科目', values='分数')
# 把"姓名"留作 index，"科目"展成列名，"分数"填进格子
#       数学  英语  语文
# 张三   90    70    80
# 李四   50    80    60
```

> ⚠️ `pivot` 要求 (index, columns) 组合**唯一**，重复了就报错。要聚合用 `pivot_table`。

### `pivot_table` —— 带聚合的 pivot（一对多）

**例子**：销售记录里同一店同一天可能有多笔，想看每店每天的总销售：

```python
df.pivot_table(index='店铺', columns='日期', values='销售额', aggfunc='sum')
df.pivot_table(index='店铺', columns='日期', values='销售额', aggfunc=['sum','mean'])
df.pivot_table(index=['year','week'], columns='ticker',
               values=['Open','Close'], aggfunc='mean')   # 09.Finance 经典
```

### `melt` —— 宽 → 长（pivot 的逆操作）

```python
# 上面那张宽成绩表 → 还原成长表
df.melt(id_vars=['姓名'], value_vars=['语文','数学','英语'],
        var_name='科目', value_name='分数')
```

### `stack` / `unstack` —— 行列互转（操作 MultiIndex）

可以理解为"针对 MultiIndex 的 pivot/melt"：

```python
df.stack()       # 把最内层"列名"塞进行 index 的最内层（宽→长）
df.unstack()     # 反过来（长→宽）
df.unstack(level=0)
df.unstack(level='ticker')
```

### `crosstab` —— 频数交叉表

```python
pd.crosstab(df['country'], df['gender'])             # 每国每性别多少人
pd.crosstab(df['country'], df['gender'], normalize='index')   # 每国男女占比
```

---

## 第九部分：时间序列（09 章主战场）

时间序列的**万能三件套**几乎所有题都这么开头：

```python
df['Date'] = pd.to_datetime(df['Date'])    # ① 列变成 datetime 类型
df = df.set_index('Date')                  # ② 设成索引（解锁超能力）
df = df.sort_index()                       # ③ 按时间排序（resample 才对）
```

### 切片：DatetimeIndex 的"超能力"

设完 DatetimeIndex 后，可以**用字符串直接选时间段**：

```python
df['2015']                      # 整年（一个字符串就行！）
df['2015-01']                   # 一个月
df['2015-01':'2015-06']         # 一段（★ 闭区间）
df.loc['2015-01-15']
df.first('5D')                  # 头 5 天
df.last('1M')                   # 最后一个月
df.asfreq('D')                  # 重设频率（不聚合，缺位 NaN）
```

### `resample` —— 时间版的 groupby

**类比**：`groupby('班级')` 是按"班级"分组，`resample('M')` 是按"月份"分组。

```python
df.resample('M').mean()          # 把日数据 → 按月分组 → 算每月均值
df.resample('W').sum()           # 周
df.resample('Q').agg({'x':'sum','y':'mean'})
df['Close'].resample('BM').mean()    # 09.Apple 经典：每月最后一个工作日均值
df.resample('Y').sum()               # 09.Investor 经典
```

**常见 freq 代号**：

| 代号       | 含义        |
| -------- | --------- |
| `D` / `B` | 日 / 工作日   |
| `W`      | 周末（默认周日）  |
| `M` / `MS` | 月末 / 月初  |
| `Q` / `QS` | 季末 / 季初  |
| `Y` / `YS` (或 `A`/`AS`) | 年末 / 年初  |
| `H` / `T(min)` / `S` | 时 / 分 / 秒 |

### 滚动 / 累积 / 位移

这几个函数看着杂，**核心都是"对相邻几个值做点事"**：

```python
df['ma5']  = df['close'].rolling(5).mean()     # 移动平均：每点用最近 5 天的均值
df['cum']  = df['x'].expanding().sum()         # 累积：第 n 行 = 前 n 行的和
df['ret']  = df['close'].pct_change()          # 涨跌幅：(今天 - 昨天) / 昨天
df['d']    = df['x'].diff()                    # 一阶差分：今天 - 昨天
df['lag1'] = df['x'].shift(1)                  # 整列下移 1 行（"昨天"列）
df['lead1'] = df['x'].shift(-1)                # 整列上移 1 行（"明天"列）
```

**举例**：股票数据算"今日收盘比昨天涨了多少"

```python
df['昨天'] = df['close'].shift(1)
df['涨幅'] = df['close'] - df['昨天']
# 等价：
df['涨幅'] = df['close'].diff()
```

### 时间差

```python
(df.index.max() - df.index.min()).days   # 09.Apple：数据集跨多少天
pd.Timedelta(days=7)
df['date'] + pd.Timedelta('30D')
```

---

## 第十部分：排序 / 去重 / 排名 / 频次

```python
# 排序
df.sort_values('x')                          # 按列升序
df.sort_values('x', ascending=False)         # 降序
df.sort_values(['a','b'], ascending=[True,False])
df.sort_index()                              # 按索引排
df.sort_index(axis=1)                        # 按列名排

# 取最/最小 N
df.nlargest(5, 'x')
df.nsmallest(3, 'x')

# 去重
df.drop_duplicates()
df.drop_duplicates(subset=['name'])
df.drop_duplicates(subset=['name'], keep='last')
df['name'].duplicated()                      # 哪些是重复（布尔 Series）
df['name'].unique()                          # 去重后的值（np.array）
df['name'].nunique()                         # 不同值的个数

# 频次
df['name'].value_counts()                    # 降序计数
df['name'].value_counts(normalize=True)      # 占比
df['name'].value_counts(bins=5)              # 连续值分箱后计数
df['name'].mode()                            # 众数

# 排名
df['rank'] = df['score'].rank(ascending=False, method='min')

# 极值位置
df['x'].idxmax()                # 最大值在哪行（索引名）—— 02/04/06 高频
df['x'].idxmin()
df['x'].argmax() / argmin()     # 最大值在第几位（位置）

# 离散化
pd.cut(df['age'], bins=[0,18,35,60,100], labels=['child','young','mid','old'])   # 等距分箱
pd.qcut(df['x'], q=4)            # 等频分箱（4 个分位段）
```

**`cut` 和 `qcut` 区别一句话**：

- `cut(bins=[0,18,35,60,100])`：**按值分**。比如 19 岁的人不管多少个，都进 `young` 桶。
- `qcut(q=4)`：**按人数分**。不管值多大，把所有人按排名平均切成 4 段（每段人数相等）。

**举例**：

```python
ages = pd.Series([10, 12, 15, 20, 22, 60, 65, 80])

pd.cut(ages, bins=[0, 18, 60, 100])
# (0,18], (0,18], (0,18], (18,60], (18,60], (18,60], (60,100], (60,100]
# 按"年龄段"切，每段人数不一定相等

pd.qcut(ages, q=4)
# 8 个人切 4 段 → 每段 2 个人
# 不管年龄分布如何，结果总是均匀的 4 段
```

---

## 第十一部分：缺失值 / 删除 / 替换

```python
# 检测
df.isnull()           df.isna()
df.notnull()          df.notna()
df.isnull().sum()              # 每列 NaN 个数 ★必备
df.isnull().sum().sum()        # 总 NaN 数

# 删除
df.dropna()                    # 删任何含 NaN 的行
df.dropna(how='all')           # 整行都 NaN 才删
df.dropna(subset=['x','y'])    # 仅看这两列
df.dropna(axis=1, thresh=10)   # 列里至少 10 个非 NaN 才保留

# 填充
df.fillna(0)
df.fillna({'x': 0, 'y': df['y'].mean()})   # 不同列不同填法
df.fillna(method='ffill')      # 向前填（用上一个非 NaN）
df.fillna(method='bfill')      # 向后填
df['x'].interpolate()          # 线性插值（时间序列常用）

# 替换值
df.replace(99, np.nan)
df.replace({'?': np.nan, '-': np.nan})
df['x'].replace([1,2,3], 'low')

# 删行/删列
df.drop(index=[0,1])
df.drop(columns=['a','b'])
df.drop('a', axis=1)                      # 10.Wine 经典：drop 多列
df.iloc[:, 3:]                            # 切片删法（10.Iris：留后面几列）

# 重置/设置索引
df.reset_index()                          # 索引变成普通列
df.reset_index(drop=True)                 # 索引直接丢
df.set_index('date')
df.set_index(['country','year'])          # MultiIndex
```

---

## 第十二部分：统计描述

```python
df.describe()                            # 默认仅数值列
df.describe(include='all')               # 含字符串
df.describe(include=['object'])          # 仅字符串

# Series 单列
s.mean() / median() / std() / var()
s.min() / max() / sum() / count()        # count 不含 NaN
s.quantile(0.25)
s.skew() / kurt()                        # 偏度 / 峰度
s.cumsum() / cumprod() / cummax() / cummin()

# DataFrame 整体（axis 控制方向）
df.mean(axis=0)     # 每列均值
df.mean(axis=1)     # 每行均值
df.corr()           # 相关系数矩阵
df.cov()            # 协方差矩阵
df['x'].corr(df['y'])
```

---

## 第十三部分：可视化（第 7 章主战场）

pandas 的 `.plot` 是 matplotlib 的封装；seaborn 是更高阶。

```python
import matplotlib.pyplot as plt
import seaborn as sns
%matplotlib inline

# pandas 自带 plot
df['col'].plot()                          # 默认折线
df.plot(kind='line')
df.plot(kind='bar')        df.plot.bar()
df.plot(kind='barh')
df.plot(kind='hist', bins=30)             # 直方图
df.plot(kind='box')                       # 箱线图
df.plot(kind='scatter', x='a', y='b')
df.plot(kind='pie', y='val')
df['x'].plot(kind='hist')

# 子图
fig, ax = plt.subplots(figsize=(10, 4))
df.plot(ax=ax)
ax.set_xlabel('Date'); ax.set_ylabel('Price')
ax.set_xlim(0, 100); ax.set_ylim(0, 1)
plt.title('xxx'); plt.show()

# seaborn 常用（07 章）
sns.set(style='whitegrid')
sns.scatterplot(x='total_bill', y='tip', data=tips)
sns.boxplot(x='day', y='total_bill', data=tips)
sns.stripplot(x='day', y='total_bill', data=tips, jitter=True)
sns.jointplot(x='total_bill', y='tip', data=tips, kind='reg')
sns.pairplot(tips, hue='sex')
sns.lmplot(x='Age', y='Fare', data=titanic, hue='Sex')
sns.FacetGrid(tips, col='time').map(plt.hist, 'tip').add_legend()
sns.distplot(tips['tip'])     # 旧版本；新版用 displot/histplot
sns.despine()                 # 去掉上/右边框
```

---

## 第十四部分：创建 Series / DataFrame（08 章）

```python
# Series
pd.Series([1,2,3])
pd.Series([1,2,3], index=['a','b','c'])
pd.Series({'a':1, 'b':2})

# DataFrame 从字典（最常用）
pd.DataFrame({'name': ['A','B'], 'age': [1, 2]})
pd.DataFrame({'name': ['A','B']}, index=['x','y'])

# 从多个 Series
pd.DataFrame([s1, s2, s3])
pd.concat([s1, s2, s3], axis=1).reset_index()

# 从二维数组
pd.DataFrame(np.random.rand(3, 4), columns=list('abcd'))

# 空 → 逐列填
df = pd.DataFrame()
df['name'] = ['A','B']

# 改列顺序
df = df[['c','a','b']]
df = df.reindex(columns=['c','a','b'])
```

---

## 第十五部分：陷阱合集（看代码必看）

每条都附**真实出错场景**，看一眼就能记住。

### ① 链式索引 + 赋值 → 改了个寂寞

```python
# 场景：想给所有 age > 25 的人改名字 'old'
df[df.x > 0]['y'] = 1            # ❌ 链式赋值，不要用它修改原表
df.loc[df.x > 0, 'y'] = 1        # ✅ 单步搞定
```
> 一次对原表赋值才是明确的写法。启用 Copy-on-Write 时，链式赋值无法修改原表。

### ② `loc` 是闭区间、`iloc` 是左闭右开

```python
# 假设索引是 [10, 20, 30, 40, 50]
df.loc[20:40]    # → 3 行（含 40）
df.iloc[2:4]     # → 2 行（位置 2, 3，★不含 4）
```

### ③ 单方括号 `[]` 取行 vs 取列容易混

```python
df[0:3]        # ✅ 切片 → 取前 3 行
df[0]          # ❌ KeyError，因为它去找"列名为 0 的列"
df[['a','b']]  # ✅ 取多列（双方括号）
df[['a']]      # → DataFrame（一列但保持二维）
df['a']        # → Series（一维）
```
> sklearn 训练时 `X` 必须是二维，所以经常看到 `df[['feature']]` 而不是 `df['feature']`。

### ④ 布尔条件必须 `& | ~`，每个条件加括号

```python
df[(df.x>0) & (df.y<5)]      # ✅
df[df.x>0 & df.y<5]          # ❌ 报错：& 优先级比 > 高，被解析成 df.x > (0 & df.y) < 5
df[df.x>0 and df.y<5]        # ❌ 报错：Series 不能整体当真值
```

### ⑤ NaN 用 `==` 比永远是 False

```python
# 场景：想找 x 列为 NaN 的行
df[df.x == np.nan]    # ❌ 结果永远空表
df[df.x.isnull()]     # ✅
```

### ⑥ 聚合前先明确要聚合哪些列

```python
df = pd.DataFrame({"g": ["A", "A", "B"], "name": ["x", "y", "z"], "val": [1, 2, 3]})
totals = df.groupby("g")["val"].sum()
assert totals.to_dict() == {"A": 3, "B": 3}
```

不要假定非数字列会自动消失：当前版本 `GroupBy.sum()` 的 `numeric_only` 默认是 `False`，字符串可能被拼接，有些类型不能求和。明确选列，或给每个输出指定聚合规则。参见 [Pandas 官方文档：GroupBy.sum](https://pandas.pydata.org/docs/reference/api/pandas.api.typing.DataFrameGroupBy.sum.html)。

### ⑦ `inplace=True` 不返回值

```python
df = df.dropna(inplace=True)   # ❌ df 变成 None！下一行就报错
df.dropna(inplace=True)        # ✅ 但不推荐
df = df.dropna()               # ✅ 推荐这种
```

### ⑧ `read_csv` 读出来的字符串可能带空格

```python
df = pd.read_csv('xxx.csv')
df['name']                  # 'Tom ' 带个尾空格
df['name'].str.strip()      # 取数后先 strip 一下
```

### ⑨ 整数列出现 NaN 会被升格成 float

```python
df['年龄'] = [20, 30, np.nan]
df['年龄'].dtype             # float64！不是 int64

# 原因：numpy 的 int 类型本身没有 NaN 这个值
# pandas ≥ 1.0 提供"可空整数"类型 Int64（大写 I）
df['年龄'] = df['年龄'].astype('Int64')   # 现在能存 NaN 又是整数
```

### ⑩ 排序后忘了 reset_index → 索引变乱

```python
df.sort_values('score')
# 索引会变成 [3, 0, 5, 2, 1, 4]，后面 iloc 取数会很懵
df = df.sort_values('score').reset_index(drop=True)   # ✅ 重排索引
```

### ⑪ merge 后行数突然暴涨 → 多对多

```python
# 场景：你以为 a 和 b 都是 1 对 1 配对，merge 后却多出一堆
# 原因：实际是多对多 → 笛卡尔积爆炸
pd.merge(a, b, on='k', validate='one_to_one')   # 加 validate 一旦不是 1:1 直接报错
# 可选：'one_to_many' / 'many_to_one' / 'many_to_many'
```

### ⑫ 字符串型数字按字典序比，不按数值

```python
# 场景：02.Chipotle 经典 —— item_price 列原本是 '$2.39' 这种字符串
df[df['price'] > 10]                            # ❌ 当 price 是 str 时按 ASCII 字典序比
# '9' > '10' 因为 '9' > '1'

df['price'] = df['price'].str.replace('$','').astype(float)
df[df['price'] > 10]                            # ✅ 转完 float 才能正确比较
```

### ⑬ `apply` 默认 axis=0，跨列计算容易忘 `axis=1`

```python
df.apply(lambda r: r['kg'] / r['m']**2)         # ❌ 函数收到的是一整列，KeyError
df.apply(lambda r: r['kg'] / r['m']**2, axis=1) # ✅ 每行一个 Series
```

---

## 第十六部分：读代码时的「翻译模板」

看到一段陌生 pandas 代码，**按这个顺序**在心里念，几乎不会卡：

1. **这是 Series 还是 DataFrame？** —— 单方括号 vs 双方括号、`.iloc[0]` vs `.iloc[[0]]`
2. **shape / dtypes 大概是什么？** —— 行列数、每列是 int/float/str/datetime/category
3. **index 是默认 RangeIndex 还是被 set_index 过？** —— 决定 loc 怎么用、resample 能不能用
4. **这一行在选数据、变形、还是聚合？** —— `[]/loc/iloc` / `pivot/stack` / `groupby/agg`
5. **`axis=` 是 0（行方向，每列汇总）还是 1（列方向，每行汇总）？**
6. **有没有索引对齐？** —— 二元运算时 index/columns 对不上就 NaN
7. **是视图还是拷贝？是不是链式赋值？** —— `loc[行,列] = v` 才安全
8. **遇到 NaN 了吗？** —— `isnull/dropna/fillna`，`==` 永远比不出 NaN
9. **看到 `groupby` / `merge` / `pivot` / `resample`** —— 翻这份文档对应章节

---

## 第十七部分：练习项目章节地图

| 章节 | 数据集 | 主练 |
|---|---|---|
| 01 Getting & Knowing | Chipotle | `read_csv(sep='\t')`、`head/info/shape/columns/index/dtypes`、`groupby+sum+sort_values` |
| 01 | Occupation | `read_csv(sep='|', index_col=)`、`describe`、`shape/tail` |
| 01 | World Food | `read_csv` 大文件、`dtypes/values/columns` |
| 02 Filtering & Sorting | Chipotle | `str.replace`、`astype(float)`、布尔过滤、`drop_duplicates`、`idxmax`、`loc + 条件` |
| 02 | Euro12 | `iloc` 切片矩形区域、`sort_values` 多列、`loc[行条件, 列列表]` |
| 02 | Fictional Army | 手写 `pd.DataFrame`、`set_index`、`iloc/loc` 对比 |
| 03 Grouping | Alcohol | `groupby` 单列 + `mean/median` |
| 03 | Occupation | `groupby` 多列 + `agg({'col':'count'})` + 占比题（`.div(..., level=)`） |
| 03 | Regiment | `groupby + describe + unstack`、`size/keys` |
| 04 Apply | Students | `apply(lambda)` + `map`/`applymap`、字符串 `.capitalize()` 批处理 |
| 04 | US Crime | `to_datetime` → `set_index` → `resample('10AS').sum()`、`idxmax` |
| 05 Merge | Auto MPG | `concat` 上下拼、`random` 抽样、`loc` |
| 05 | Fictitious Names | `concat` + `merge` 标准三件套（inner/outer） |
| 05 | Housing Market | 多 Series → `concat(axis=1) → reset_index`、`rename`、`to_frame` |
| 06 Stats | US Baby Names | `value_counts`、`groupby+sum`、`idxmax`、`drop`、`sort_values` |
| 06 | Wind Stats | `to_datetime`(三列拼)、`resample('M'/'A'/'W')`、`agg(['min','max','mean','std'])`、`isnull/notnull` |
| 07 Visualization | Chipotle | `plot(kind='scatter')`、`xlabel/ylabel/ylim` |
| 07 | Online Retail | `cut`、`groupby+agg`、`isin`、`map`、`xticks/yticks` |
| 07 | Scores | 直接画 scatter |
| 07 | Tips | seaborn：`pairplot/stripplot/boxplot/jointplot/distplot`、`set_style`、`despine` |
| 07 | Titanic | `hist`、`pie`、`lmplot`、`set_xlim/ylim`、`tight_layout` |
| 08 Creating | Pokemon | 字典 → `pd.DataFrame`、改列名、调列顺序 |
| 09 Time Series | Apple Stock | `to_datetime` → `set_index` → `sort_index` → `resample('BM').mean()`、`(max-min).days` |
| 09 | Getting Financial | `DatetimeIndex.isocalendar().week`、`pivot_table` 多列 + 多 aggfunc、`concat` 多股票 |
| 09 | Investor Flow | `to_datetime` → `set_index` → `resample('Y'/'Q'/'M').sum()`、`dropna` |
| 10 Deleting | Iris | `dropna`、`isnull`、`iloc` 删列、`reset_index` |
| 10 | Wine | `drop(columns)`、`isnull/notnull`、`random` 注入 NaN、`reset_index(drop=True)` |
| 11 Indexing | — | 综合 `set_index/reset_index/MultiIndex/loc/iloc/at/iat` |

---

## 附：按主题汇总（出现过的全部 API）

| 主题 | API |
|---|---|
| 读写 | `read_csv`, `read_table`, `to_csv`, `read_excel`, `to_excel` |
| 检视 | `head`, `tail`, `sample`, `info`, `describe`, `shape`, `columns`, `index`, `dtypes`, `values`, `memory_usage` |
| 选数据 | `[]`, `loc`, `iloc`, `at`, `iat`, `query`, `isin`, `between` |
| 列操作 | `rename`, `drop`, `assign`, `astype`, `replace`, `pop` |
| 字符串 | `str.lower/upper/strip/replace/contains/startswith/endswith/split/extract/len/cat` |
| 时间 | `to_datetime`, `date_range`, `Timedelta`, `dt.year/month/day/dayofweek/isocalendar/day_name`, `DatetimeIndex` |
| apply 家族 | `apply`, `map`, `applymap`(旧)/`DataFrame.map`(新), `agg`, `transform`, `pipe` |
| 缺失值 | `isnull`/`isna`, `notnull`/`notna`, `dropna`, `fillna`, `interpolate`, `replace` |
| 去重 / 频次 | `drop_duplicates`, `duplicated`, `unique`, `nunique`, `value_counts`, `mode` |
| 排序 / 极值 | `sort_values`, `sort_index`, `nlargest`, `nsmallest`, `rank`, `idxmax`, `idxmin`, `argmax`, `argmin` |
| 分组 | `groupby`, `agg`, `transform`, `filter`, `size`, `count`, `apply`, `get_group` |
| 合并 | `concat`, `merge`, `join`, `append`(已弃用) |
| 重塑 | `pivot`, `pivot_table`, `melt`, `stack`, `unstack`, `crosstab`, `wide_to_long` |
| 索引 | `set_index`, `reset_index`, `reindex`, `rename_axis`, `MultiIndex`, `swaplevel` |
| 时间聚合 | `resample`, `rolling`, `expanding`, `shift`, `diff`, `pct_change`, `asfreq`, `first`/`last` |
| 离散化 | `cut`, `qcut` |
| 统计 | `mean/median/std/var/sum/min/max/count/quantile/skew/kurt/corr/cov/cumsum/cumprod` |
| 类型 | `astype`, `to_numeric`, `to_datetime`, `Categorical` |
| 可视化 | `plot.{line,bar,barh,hist,box,scatter,pie,area,kde}`, `boxplot`, `hist` |
| seaborn | `set/set_style`, `scatterplot`, `boxplot`, `stripplot`, `jointplot`, `pairplot`, `lmplot`, `FacetGrid`, `distplot`/`displot`, `despine` |

---

> **结语**：写 pandas 交给 Claude Code，你的工作转向**审稿**——
> 扫一眼是 Series 还是 DataFrame、index 是不是你想要的、axis 方向对不对、有没有踩 NaN 和链式赋值的坑。
> 这份文档**只为读懂代码服务**，不需要背任何 API。看到陌生 API 就回来翻一下对应章节就够。

