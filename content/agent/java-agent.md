---
title: 用 Java 做 Agent 的实践提纲
order: 10
summary: 从工具调用到可验收任务，整理工作流、上下文、超时和回归评估。
---

## 从一个任务开始

以公开模拟的商品属性审核为例。工具读取属性和候选值，工作流安排读取、判断、预览三个阶段，涉及正式提交时设置明确的人为确认。每一步保存输入、输出、耗时和错误类型，后续能看到失败发生在哪一环。

## 把运行拆开看

| 部件 | 负责什么 | 我会验证什么 |
| --- | --- | --- |
| 模型与工具 | 模型根据任务选工具，工具通过结构化协议读写数据 | 参数校验、工具失败提示、输出大小 |
| 工作流 | 管理可预期的步骤和分支 | 同一状态能重放，失败能定位 |
| 上下文 | 保存当前任务需要的信息，引用大结果 | 上下文长度，压缩后是否遗漏约束 |
| 运行记录 | 记录状态、工具轨迹和时间 | 首字延迟、单次执行是否完成 |
| 评测 | 固定代表性任务做回归 | 最终结果、工具选择、失败处理、延迟分布 |

## 面试自测

- 一个工具超过时间预算或重复执行，下一步状态怎样推进？
- 为什么结果大时要把数据存引用？什么摘要必须保留给模型？
- 慢来自模型首 token、工具调度还是第二轮推理？怎样用事件时间戳判断？
- 工作流固定路径和 Agent 动态决策，可以怎样用在同一个任务里？

下面用一个纯 Java 的小练习把这些问题拆开，先看运行时最容易忽略的两条状态约束。

## 先把 Agent Loop 拆成能检查的状态

假设做一个虚构的图书推荐公告助手。用户要求整理若干书目、生成公告预览，确认后才能发布；其中查询目录是只读工具。模型负责理解需求和生成文本，但预览是否获批、查询结果是否属于当前执行尝试，应由 Java 代码判定。

有两个经常被混淆的编号：

- **预览版本（revision）**：用户看的是某一份具体内容。修改公告后，旧版确认不能授权新版。确认记录应绑定任务、版本、内容摘要和有权确认的人，而不是只存一个 approved 布尔值。
- **执行尝试（attempt）**：只读查询超时后允许重新执行。旧请求的回调可能随后才到，它不能把新任务提前标记为完成。对同一个业务提交的重试，幂等键却仍应保持不变；尝试编号不等于业务幂等键。

![上方：新预览使旧批准失效；下方：超时后旧尝试的返回不能推进新尝试](agent-version-guards.webp)

这两条约束很像后端的乐观锁：状态变更必须符合当前版本，而不是收到一个事件就更新。不要让模型根据自然语言自行推断旧确认是否还有效。

| 事件 | 当前上下文 | 预期状态 |
| --- | --- | --- |
| 修改预览至 V2 | V1 等待确认 | V2 等待确认 |
| 对 V1 的确认晚到 | V2 等待确认 | 拒绝，仍待确认 |
| 确认 V2 | V2 等待确认 | V2 已确认 |
| 第 1 次只读查询超时 | 第 1 次运行中 | 允许启动第 2 次 |
| 第 1 次查询成功回调晚到 | 第 2 次运行中 | 忽略旧回调，仍运行中 |
| 第 2 次成功回调 | 第 2 次运行中 | 完成 |

## 10 分钟练习：把两个版本检查写成纯 Java

保存为 `AgentStateLab.java`，使用 JDK 21（本次验证环境）运行 `java AgentStateLab.java`。这里仅模拟一个任务，两条独立的小状态机；没有模型、数据库、真实工具或发布操作，不依赖第三方框架。

```java
class AgentStateLab {
    enum PreviewStatus { PENDING, APPROVED }
    enum RunStatus { RUNNING, TIMED_OUT, DONE }

    record Preview(int revision, PreviewStatus status) {
        Preview revise() {
            return new Preview(revision + 1, PreviewStatus.PENDING);
        }
        Preview approve(int seenRevision) {
            if (seenRevision != revision || status != PreviewStatus.PENDING)
                return this;
            return new Preview(revision, PreviewStatus.APPROVED);
        }
    }

    record Run(int attempt, RunStatus status) {
        Run timeout(int eventAttempt) {
            if (eventAttempt != attempt || status != RunStatus.RUNNING)
                return this;
            return new Run(attempt, RunStatus.TIMED_OUT);
        }
        Run retry() {
            if (status != RunStatus.TIMED_OUT) return this;
            return new Run(attempt + 1, RunStatus.RUNNING);
        }
        Run complete(int eventAttempt) {
            if (eventAttempt != attempt || status != RunStatus.RUNNING)
                return this;
            return new Run(attempt, RunStatus.DONE);
        }
    }

    static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    public static void main(String[] args) {
        var p1 = new Preview(1, PreviewStatus.PENDING);
        var p2 = p1.revise();
        check(p2.approve(1) == p2);
        var approved = p2.approve(2);
        check(approved.status() == PreviewStatus.APPROVED);
        check(approved.approve(2) == approved);
        check(approved.revise().status() == PreviewStatus.PENDING);

        var r1 = new Run(1, RunStatus.RUNNING);
        var expired = r1.timeout(1);
        check(expired.complete(1) == expired);
        var r2 = expired.retry();
        check(r2.complete(1) == r2);
        check(r2.timeout(1) == r2);
        var done = r2.complete(2);
        check(done.status() == RunStatus.DONE);
        check(done.complete(2) == done);
        check(done.retry() == done);
        System.out.println("stale approval rejected; late result ignored; current result accepted");
    }
}
```

预期输出：`stale approval rejected; late result ignored; current result accepted`。代码中的 check 即使没开启 JVM 的 `-ea` 也会执行。

试着去掉 `eventAttempt != attempt`，再运行：旧回调的断言就会失败。去掉预览的版本判断，旧确认同样会提前改变新版本的状态。测试故意在新尝试仍为 RUNNING 时注入旧回调，而不是只测成功路径。

### 从单线程练习到生产系统，还差什么？

- 持久化状态转换：例如在事务里以任务 ID、当前 attempt、RUNNING 状态为条件更新，只有影响行数为 1 才接受结果；并记录事件 ID，识别重复投递。另一个修改者同时更新时，不能靠先查后写。
- 绑定实际确认内容：预览版本必须是不可变内容的引用。确认接口从服务端读取用户身份及当前版本，执行前重新校验内容哈希、权限和审批有效期。不能接受模型自报的确认。
- 处理真实副作用：超时不证明工具未成功。练习只覆盖只读结果的晚到；涉及发布等写入，应先查真实业务状态，使用稳定幂等键和对账。数据库状态保护与外部副作用的去重是不同问题。
- 真正的验收：模拟两个并发回调、进程重启以及响应丢失，检查持久化结果与下游真实记录。上面的不可变对象练习没有证明事务原子性或崩溃恢复。

## 上下文不是唯一的状态存储

一个查询工具返回几千条书目，不必把每条都塞给模型。保存原始结果，用受权限约束的 resultId 和版本引用它；给模型保留摘要（总条数、筛选条件、遗漏范围、关键证据及引用）、当前目标、禁止事项和流程进度。预览是否已通过、当前 attempt 等仍读取服务端权威状态。如果必须再次查询，只读分页比重复把整个工具返回放入 Prompt 更易控量。摘要截断了关键限制，不能靠“模型应该记得”兜底。

## 面试自测：四个回答

**1. 工具超时、重复或乱序回调，怎么处理？** 先区分只读与写入、可重试错误与确定性错误。为每次尝试设截止时间和编号，状态转换时同时校验当前编号及状态；成功结果仅接受一次。对不确定的写入结果，先查询业务状态再决定是否重试，幂等键绑定原业务意图。

**2. 为什么工具大结果只传引用？** 降低上下文长度与误读风险，并允许按需分页读取。摘要保留来源版本、筛选条件、关键证据和剩余约束。引用只能由具备相应访问权限的工具解析，不能把引用 ID 当作访问凭据。

**3. Agent 响应慢如何定位？** 用同一 runId 串起排队、模型请求和首 delta、工具开始结束、下一次模型调用、最终结果等时间戳；跨服务看 trace span，区分串行耗时和并行关键路径。首条有用反馈与最终任务完成分开统计，再查成功率及 P95 延迟，而非只盯首 token。

**4. Workflow 与 ReAct 怎么结合？** 把必须经过的数据校验、确认、写入、最终验收固化为状态路径；将需要理解语义或探索未知信息的节点交给 Agent Loop。给动态节点约束工具范围、预算、停止条件；一旦返回结构化结果，再由确定性代码决定下一状态。两者并不互斥。

延伸练习：在这个 Demo 的极小核心上加一个 `taskId`，创建两个任务且 attempt 都为 1，验证 A 的回调无法改变 B 的状态。再考虑状态如何持久化。先证明边界正确，再接真实模型和工具。
