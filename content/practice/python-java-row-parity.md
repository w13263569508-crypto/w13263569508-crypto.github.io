---
title: "Python 迁到 Java，准确率一样不代表行为一样"
summary: "用四条虚构的图书归还提醒记录，演示如何冻结输入、逐条重放，并找到被总准确率掩盖的迁移差异。"
slug: python-java-row-parity
order: 50
---

一条分类规则从 Python 迁到 Java，跑同一批样本，准确率一个小数点都没变。能上线了吗？不一定。Java 可能改对了一条，也改错了一条。总分没变，用户收到的结果却变了。

## 四条记录，同分但不同结果

拿一个虚构的图书归还提醒服务做例子。旧版约定：距归还日 **不超过 3 天**就提醒；还没拿到归还日就标记待核对。新版不小心把边界写成「小于 3 天」，又把缺失天数当成 0。

| 样本 | 剩余天数 | 复核后的预期 | Python 旧版 | Java 初版 |
|---|---:|---|---|---|
| A | 3 | 提醒 | 提醒 | 等待 |
| B | 缺失 | 提醒 | 待核对 | 提醒 |
| C | 1 | 提醒 | 提醒 | 提醒 |
| D | 8 | 等待 | 等待 | 等待 |

B 的完整记录在事后复核时才补齐；两版运行时都没有这份资料。Java 在 B 上猜对了，不代表把缺失值当 0 是正确的规则。表中把「待核对」算作未给出正确的自动结论，以全量 4 条为分母，因此两版都正确 **3/4**。但两版只在 **2/4** 条记录上输出相同。实际评测还可以把待核对率单独报告，别悄悄从分母里剔除。

## 把迁移验收拆成两道门

1. **行为等价。** 用同一批冻结的输入和配置按样本 ID 比对，不按返回顺序比。若流程里有模型，第一轮把模型返回保存为固定测试输入，不重新跑两遍；否则很难判断差异来自语言移植还是上游波动。先比较最终动作，再定位最早不同的阶段，比如缺失值处理、阈值、同分排序或兜底。重复、缺失的样本 ID 直接判失败。
2. **效果达标。** 用不参与调参的独立样本检验效果，保留正确变错和错误变正的明细。迁移中如果确实想修规则，单独列出预期变化和验收条件，别用总分相同掩盖变化。真实模型与线上输入要另测；冻结回放通过不代表已验证线上表现。

效果考试问「对不对」，等价考试问「还是不是原来的做法」。旧版也有错，两道门都要过。

## 本地复跑

使用 Python 3 和 JDK 17 或以上，不需要第三方库。在同一目录保存两个文件。Java 先跑错版，再跑对齐后的版本。

```java
// Reminder.java
class Reminder {
    public static void main(String[] args) {
        boolean aligned = args[0].equals("aligned");
        for (int i = 1; i < args.length; i++) {
            var fields = args[i].split(":", -1);
            String result;
            if (aligned && fields[1].isEmpty()) {
                result = "REVIEW";
            } else {
                int days = fields[1].isEmpty() ? 0 : Integer.parseInt(fields[1]);
                result = (aligned ? days <= 3 : days < 3) ? "ALERT" : "WAIT";
            }
            System.out.println(fields[0] + " " + result);
        }
    }
}
```

```python
# compare.py
import subprocess

rows = [("A", 3), ("B", None), ("C", 1), ("D", 8)]
truth = {"A": "ALERT", "B": "ALERT", "C": "ALERT", "D": "WAIT"}

def old_rule(days):
    if days is None:
        return "REVIEW"
    return "ALERT" if days <= 3 else "WAIT"

old = {key: old_rule(days) for key, days in rows}
inputs = [f"{key}:{'' if days is None else days}" for key, days in rows]

def java(mode):
    # 倒序传入，确认比较不依赖返回顺序。
    output = subprocess.check_output(
        ["java", "Reminder.java", mode, *reversed(inputs)], text=True
    )
    pairs = [line.split() for line in output.splitlines()]
    result = dict(pairs)
    assert len(result) == len(pairs) and result.keys() == old.keys()
    return result

def accuracy_count(predictions):
    return sum(predictions[key] == label for key, label in truth.items())

broken, aligned = java("broken"), java("aligned")
diff = [key for key in old if old[key] != broken[key]]
assert accuracy_count(old) == accuracy_count(broken) == 3
assert diff == ["A", "B"]
assert old == aligned
print("Correct: Python 3/4, Java initial 3/4")
print("Changed rows:", ", ".join(diff))
print("Aligned Java: exact match on all 4 rows")
```

运行 `python3 compare.py`。把 Java 对齐版的 `<=` 又改成 `<`，最后一个断言就会失败，即使其它行完全一致。这个小例子只验证规则移植和比较逻辑，不是实际模型或部署的验收结果。
