---
title: 为什么单测全绿，Agent 任务还是跑不通？
summary: 用虚构活动预约验证三道关：合并后仍合法、请求能抵达、重试不会多写。
slug: agent-workflow-real-entry-tests
---

一个 Java 方法的单测能证明它在给定输入下做对了什么，却不能证明模型选对了工具、请求能过接口校验，或超时后没有重复写入。用一个完全虚构的活动预约流程看差别：用户一句话要求批量预约，Agent 整理选项、调用接口，最后回复预约结果。

## 第一关：分别合法，合并后也合法吗？

假设每份预约最多选 **一个集合点、两项附加服务**。第一批解析得到「东门＋饮水、地图」，第二批得到「西门＋耳机」。两批分别校验都通过，去重取并集却变成「两个集合点、三项服务」，两条约束都违反了。**最终提交的对象要再验一次。** 如果没有明确的冲突规则，不要让 Agent 自己猜该删哪个选项。

## 第二关：模拟工具通过，真实接口能接住吗？

单测可以证明「选项合并正确」和「非法组合被拒绝」。下一层用真实 HTTP 请求，把客户端序列化、服务端路由和校验接起来。比如客户端发 `pickupPoints`，服务端只认 `pickupPoint`，两边各自的单测都可能通过。接口测试应同时断言合法请求返回预约号、非法请求不会留下预约记录。只断言收到了 HTTP 200 不够。

## 第三关：回复超时，不代表写入失败

服务端已写入预约，回复却丢了。此时重发最容易产生重复预约。给**一次提交意图**分配一个稳定的幂等键，而不是每次尝试生成新键。相同键和相同请求应返回原结果；相同键但内容变了应拒绝；用户明确发起新的预约，才分配新键。

| 顺序 | 请求 | 预期结果 | 累计写入 |
| --- | --- | --- | ---: |
| 1 | 键 k1，上午场，写入后回复丢失 | 客户端超时 | 1 |
| 2 | 键 k1，重试上午场 | 返回原预约 B1 | 1 |
| 3 | 键 k1，改发下午场 | 冲突，不写入 | 1 |
| 4 | 新意图 k2，预约下午场 | 返回新预约 B2 | 2 |

## 五分钟练习：用标准库复现

这段代码只验证顺序行为，不模拟真实网络或并发。把它复制到 Python 运行，应输出 `最终预约数：2`。

```python
def valid(pickups, extras):
    return len(pickups) <= 1 and len(extras) <= 2

a = ({"东门"}, {"饮水", "地图"})
b = ({"西门"}, {"耳机"})
assert valid(*a) and valid(*b)
assert not valid(a[0] | b[0], a[1] | b[1])

bookings = {}

def submit(key, slot, *, drop_response=False):
    if key in bookings:
        old_slot, receipt = bookings[key]
        return receipt if old_slot == slot else "CONFLICT"
    receipt = f"B{len(bookings) + 1}"
    bookings[key] = (slot, receipt)
    if drop_response:
        raise TimeoutError("saved, but client did not get a response")
    return receipt

try:
    submit("k1", "上午", drop_response=True)
except TimeoutError:
    pass
else:
    raise AssertionError("应模拟一次回复丢失")

assert submit("k1", "上午") == "B1"
assert submit("k1", "下午") == "CONFLICT"
assert submit("k2", "下午") == "B2"
assert len(bookings) == 2
print(f"最终预约数：{len(bookings)}")
```

实际部署时，不能照搬这段「查字典再写」的代码；并发重试下两个请求可能同时看到空结果。应在服务端把幂等检查和业务写入放进同一个原子边界，例如同一数据库事务加唯一约束；如果还要调用外部服务，也要验证下游的去重机制。**验收时从真实用户入口发起预约，再从下游核对记录数、预约号和最终界面。** 模型说「成功」、工具返回 200、数据库只写一次，是三件不同的事。
