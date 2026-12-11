# 和鲸 NumPy + Pandas 训练营复习笔记

从 DataFrame 取数练到 Titanic 风格的生存预测。这篇先用四行合成数据分清**筛选、缺失值判断、删除**，再用年龄填补看懂一个常见错误：还没切分训练和测试数据，就用全表算中位数。

## 先看取数结果，再决定删不删

```python
import pandas as pd

people = pd.DataFrame({
    "age": [18, None, 38, None],
    "fare": [7.5, 12.0, None, 9.0],
}, index=["A", "B", "C", "D"])

missing_age = people["age"].isna()
assert missing_age.tolist() == [False, True, False, True]
assert people.loc[missing_age, ["fare"]].index.tolist() == ["B", "D"]
assert people.iloc[:2].index.tolist() == ["A", "B"]
assert people.dropna(subset=["age"]).index.tolist() == ["A", "C"]
assert people.dropna().index.tolist() == ["A"]
assert missing_age.to_numpy().shape == (4,)
```

- `loc` 按索引标签或布尔条件取数，`iloc` 按位置取数。`people["age"]` 是一维的 Series，`people[["age"]]` 仍是二维表。
- `isna()` 只返回缺失标记，不删除行。用 Pandas 继续做筛选时，保留 Series 的索引；真的需要 NumPy 数组时，再调用 `.to_numpy()`。
- `dropna(subset=["age"])` 只检查年龄，所以保留年龄已知但票价缺失的 C；不传 `subset` 时，默认任一列缺失就删行。这两个调用都没有修改原表。

## 填年龄：先切分，再学习填充值

![训练集算出年龄中位数 31，只把这个数传给留出集填空；留出集不回传数据](titanic-train-only-imputation.webp)

假设训练年龄是 18、24、38、42、缺失、缺失，留出集是 80、缺失。**训练阶段只能看到前一组**，所以中位数是 `(24 + 38) / 2 = 31`。如果先把两组拼起来再算，80 就会把中位数变成 38。即使没有用到生存标签，也已经让留出数据影响了预处理。

```python
import numpy as np
from sklearn.impute import SimpleImputer

train_age = np.array([[18], [24], [38], [42], [np.nan], [np.nan]])
holdout_age = np.array([[80], [np.nan]])

imputer = SimpleImputer(strategy="median")
train_filled = imputer.fit_transform(train_age)
holdout_filled = imputer.transform(holdout_age)

assert imputer.statistics_.tolist() == [31.0]
assert train_filled.ravel().tolist() == [18, 24, 38, 42, 31, 31]
assert holdout_filled.ravel().tolist() == [80, 31]

# 只为演示错误：别把这个填充值用于正式评估。
pooled = np.vstack([train_age, holdout_age])
assert SimpleImputer(strategy="median").fit(pooled).statistics_.tolist() == [38.0]
```

把 `fit` 想成 Java 对象的初始化：它读取训练数据，把学到的中位数存进对象；`transform` 只用已经存好的值处理新输入。将填补器与分类器放进同一个 scikit-learn `Pipeline`，交叉验证时可以让每折的填充值只从该折训练部分拟合。[scikit-learn：预处理如何避免数据泄漏](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)

**动手试试**：把留出集的 80 改成 10。先预测正确和错误做法的填充值，再修改断言。答案：正确仍是 31；错误把 10 混入后变成 24。

## 随机森林填年龄，和随机森林预测生存，不是一件事

| 步骤 | 输入 | 输出 |
| --- | --- | --- |
| 填年龄 | 票价、舱位等预测时可得的特征 | 连续值 Age，用回归模型 |
| 预测生存 | 填补后的年龄及其他可用特征 | 类别 Survived，用分类模型 |

练习时先做训练集的中位数基线，再在同一套训练侧切分下比较随机森林填补。对每折，只用该折训练部分中年龄已知的行训练年龄回归器，然后给该折训练和验证部分的缺失年龄填值。把两套填补结果交给同一个生存分类器，用相同指标比较；最终测试集留到方案选定后再用。如果单独比较年龄填得准不准，可以在验证数据里人为遮住已知年龄，然后和真值比较。原本就缺失的年龄没有真值。这里给的是验证方法，不是训练营成绩。

## 面试追问

1. **没用 Survived，只在全表算中位数，也算泄漏吗？** 算。留出数据改变了训练阶段学到的填充值，例子里从 31 变成了 38。
2. **填年龄能不能把 Survived 当输入？** 不能。真正预测时不知道是否生存，用它填年龄等于把答案提前喂给后续分类器。
3. **年龄回归误差更小，生存分类一定更准吗？** 不一定。两者优化的是不同目标，是否换填补方法要看同一评估方案下的生存分类结果。
