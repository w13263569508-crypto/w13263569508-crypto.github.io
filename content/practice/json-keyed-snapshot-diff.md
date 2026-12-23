---
title: 两份 JSON 不一样，先区分缺失、别名和真正的值变化
slug: json-keyed-snapshot-diff
order: 100
summary: 以虚构通知配置为例，使用稳定字段键进行结构化比对，将缺失、精确相等、候选别名与值变化分开，再交给 AI 复核。
---

## 一、为什么不能直接把两段 JSON 发给模型？

做配置同步、数据迁移、接口校验时，常常需要比较两份对象数组。直接按数组下标比较，会把顺序改变误判为内容改变；直接按展示名称匹配，又可能把不同的标准值当成同一个。

如果在 Agent 中把整个 JSON 交给 LLM，让模型说“有没有差异”，还会遇到一个问题：模型的文字总结很容易漏掉行，甚至把缺失解释为实际冲突。更稳妥的方式是先用代码算出结构差异，再让模型处理需要语义判断的小部分。

这里使用一个**完全虚构的通知偏好快照**。它不是任何线上数据或真实接口。

## 二、先明确比较的对象和约定

假设两份完整快照来自同一个配置模式，字段键 `key` 在这个模式中稳定且唯一，枚举值由 `code` 表示，`label` 是展示文字。各值允许字符串或者 null。

| 字段键 | 左侧（code / label） | 右侧（code / label） | 判断 |
| --- | --- | --- | --- |
| digest | D1 / daily | D1 / daily | 精确相等 |
| channel | C1 / EMAIL | C2 / email | 候选别名，待复核 |
| quiet_hours | null / null | 未出现 | 仅左侧存在 |
| priority | P1 / normal | P2 / urgent | 值变化 |
| legacy | L1 / on | 未出现 | 仅左侧存在 |
| timezone | 未出现 | T1 / UTC | 仅右侧存在 |

这里最值得注意的是三个边界：

- **没有字段**与**字段存在但值为 null**不是同一回事。前者是集合差异，后者可能表示显式清空或未设置，具体由接口约定决定。快照不完整时，甚至不能把仅左侧存在直接解释为删除。
- `C1 / EMAIL` 与 `C2 / email` 只说明文本忽略大小写后相同；不能据此确认两个枚举 ID 等价。应查询权威字典及适用版本。大小写在某些系统中本身也有语义。
- 只比较同一命名空间内的稳定键。跨系统或跨模式版本时，要先解决字段映射，不能假设相同 ID 就是同一概念。

在 Java 里可以理解为先建立两个 `Map<String, Setting>`，再对 key 的并集逐一判断。构建 Map 时遇到重复键，应该拒绝或按已定义的多值规则处理，不要让后来的值悄悄覆盖前面的值。

## 三、可运行的最小比对程序

以下示例用 Python 标准库演示算法，Java 用 Map、Set 和枚举也能实现相同的分层。这里选择将文本相似的非精确匹配标为 review_alias，而不是自动归一化。

```python
import json
from collections import Counter

# Fictional notification settings; all keys belong to one schema.
left = [
    {"key": "digest", "code": "D1", "label": "daily"},
    {"key": "channel", "code": "C1", "label": "EMAIL"},
    {"key": "quiet_hours", "code": None, "label": None},
    {"key": "priority", "code": "P1", "label": "normal"},
    {"key": "legacy", "code": "L1", "label": "on"},
]
right = [
    {"key": "priority", "code": "P2", "label": "urgent"},
    {"key": "channel", "code": "C2", "label": "email"},
    {"key": "digest", "code": "D1", "label": "daily"},
    {"key": "timezone", "code": "T1", "label": "UTC"},
]
def index(rows):
    result = {}
    for row in rows:
        k = row["key"]
        if k in result:
            raise ValueError("duplicate key: " + k)
        if "code" not in row or "label" not in row:
            raise ValueError("incomplete row: " + k)
        if not isinstance(k, str) or any(
            v is not None and not isinstance(v, str)
            for v in (row["code"], row["label"])
        ):
            raise ValueError("unexpected field type")
        result[k] = (row["code"], row["label"])
    return result

def compare(left, right):
    a, b = index(left), index(right)
    out = {}
    for k in sorted(a.keys() | b.keys()):
        if k not in a:
            out[k] = "right_only"
        elif k not in b:
            out[k] = "left_only"
        elif a[k] == b[k]:
            out[k] = "exact"
        elif (isinstance(a[k][1], str)
              and isinstance(b[k][1], str)
              and a[k][1].casefold() == b[k][1].casefold()):
            out[k] = "review_alias"
        else:
            out[k] = "changed"
    return out

result = compare(left, right)
assert result == compare(left, list(reversed(right)))
assert result == {
    "channel": "review_alias", "digest": "exact",
    "legacy": "left_only", "priority": "changed",
    "quiet_hours": "left_only", "timezone": "right_only",
}
assert compare([{"key": "q", "code": None, "label": None}],
               [{"key": "q", "code": None, "label": None}]) == {"q": "exact"}
assert compare([{"key": "q", "code": None, "label": None}],
               []) == {"q": "left_only"}
try:
    compare(left + [left[0]], right)
except ValueError:
    pass
else:
    raise AssertionError("duplicate identity accepted")
print(json.dumps(result, indent=2))
print(dict(Counter(result.values())))
```

复跑得到以下分组：

```text
review_alias: 1
exact:        1
left_only:    2
changed:      1
right_only:   1
```

代码还验证了数组逆序不会改变输出、显式空值与缺失可区分、重复字段键会拒绝。在例子规定的字符串/null 模式内，Map 建立后查找每个键平均为常数时间，遍历并集本身平均需要 O(n+m)；为了稳定输出，这里还排序了键，额外 O(k log k)，k 为并集键数。它不是完整的通用 JSON diff，不处理任意嵌套结构、数组多值语义或跨版本字典。

## 四、不要用一个“相似度”吞掉不同的分母

两个快照的字段交集是 3 个，左侧有 5 个，右侧有 4 个，并集有 6 个。

| 观察项 | 本例结果 | 用途 |
| --- | --- | --- |
| 左侧字段在右侧的覆盖 | 3/5 | 从左侧看漏了什么 |
| 右侧字段在左侧的覆盖 | 3/4 | 从右侧看新增了什么 |
| 字段集合 Jaccard | 3/6 | 对称看字段重叠程度 |
| 公共字段的精确一致率 | 1/3 | 只比较双方都存在的字段 |
| 公共字段的候选别名 / 值变化 | 1 / 1 条 | 定位复核和实际变化 |

如果只看共同字段，可能忽略缺失字段；如果拿共同字段中的相同值除以所有字段，又会把覆盖问题和取值问题混在一起。公共字段为空时，应返回“无共同字段，无法计算一致率”，而不是随便给 0 或 100%。

这些数字是合成算例的结果，不能当成模型准确率。仅左侧或仅右侧存在也不直接代表业务错误；需要区分全量快照、部分响应和 PATCH。

## 五、接入 Agent 时，模型应该放在哪里？

我会把流程拆成三个职责：

1. **确定性解析与比较**：校验结构、数据类型及键唯一性，输出每条差异及左右值。
2. **语义复核**：对候选别名检索标准字典；如果需要 LLM 辅助，它只能提供候选关系和依据，遇到未知或冲突则保留待确认状态。代码或规则对最终枚举 ID 做校验。
3. **汇总与验收**：由程序统计每种状态，模型基于已统计的结构化结果解释；结果集合必须覆盖全部并集键，且每个键只出现一次。若需同步写入，另行确定哪些变化允许应用，并使用目标版本检查，避免把比较期间的其他更新覆盖掉。

这样不仅减少模型输入，还能独立测试两类问题：比较程序有没有漏项，语义判断有没有误合并。不能因为文本相似，就省略标准值校验。

## 六、面试追问

**为什么不能只用 JSON 字符串相等？** 对象字段书写顺序、格式空白、数组顺序的含义都需要区分。对于本例按稳定键定义的集合，数组位置不是身份；但对有顺序含义的数组，排序反而可能丢失真实变化。

**一个 ID 不同但展示名称相同的值，能直接合并吗？** 不能。先查明确的字典和版本约定；相同或相似的文本最多是一条候选证据。无证据时保留冲突或未知。

**如何验证 AI 给出的差异总结？** 将程序产出的差异列表作为事实源，检查总结中每个键是否存在、状态是否一致、是否遗漏重要类别。切勿用模型描述替代确定性的集合统计。
