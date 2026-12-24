---
title: Agent 工具越多越难选？试试按需加载，但不要把它当权限控制
slug: agent-progressive-tool-discovery
order: 110
summary: 将工具注册、发现、加载与执行权限分开，用 Java 小实验验证未加载调用和撤权后的调用都被拒绝。
---

一个 Agent 接入多种工具之后，常见的做法是把所有工具的名称、描述、参数和示例都交给模型。这样实现简单，但工具继续增加时，模型每次决策都可能要面对大量与当前任务无关的选项。

能否让工具注册表保留全部能力，模型只看到它当前需要的一小部分？可以。但这里有两件事必须分别解决：**怎样找到合适的工具，怎样保证工具调用本身是被授权的。**

## 一、按需加载是什么？

用一个虚构的图书馆助手为例，工具目录里有四种能力：

| 工具 | 用途 |
| --- | --- |
| findBook | 搜索图书 |
| readBook | 查看图书资料 |
| checkoutBook | 借出图书 |
| findRoom | 查询阅览室 |

假设当前会话只获得三种能力的权限：findBook、readBook、findRoom，没有借书权限。用户问书的介绍时，模型真正需要的可能只有 readBook。

比较两种接入方式：

- **一次性加载**：把当前已授权的三个具体工具定义都交给模型。
- **渐进式发现**：先提供从工具目录搜索、加载定义的入口，按主题查到 findBook 和 readBook，再按需加载 readBook 的完整定义。

第二种并不自动更快，因为发现和加载也可能增加模型轮次。对任务明确、能力集合很小的场景，可以直接预加载常用且获授权的工具；对能力很多、任务范围变化大的场景，按需加载值得作为一种可测的候选。

在 Java 里，可以把工具目录看作注册了一组实现类的 Map，发现是索引查询，加载是把接口契约交给调用方。执行阶段仍要像普通后端 API 一样检查调用者能否操作目标资源，不能由模型决定自己的权限。

## 二、把职责拆成四层

| 层 | 责任 |
| --- | --- |
| 注册表 Catalog | 管理工具 ID、版本、描述、参数模式和实现绑定 |
| 发现 Discovery | 在当前请求的许可范围内查找候选，返回简短描述 |
| 加载 Load | 按 ID 和版本加载必要的参数定义，绑定当前会话和任务 |
| 执行 Dispatch | 检查实际请求、当前权限、参数及副作用约束，执行并记录结果 |

如果使用成熟的 Agent 框架，先确认它已经提供哪些注册和调用能力；缺少的发现策略用扩展或薄适配层补上。不要因为需要工具搜索，就再实现一套完整模型循环和会话系统。具体集成方式以框架版本实际支持能力为准。

### 发现不是授权

这里有个容易被忽略的边界：工具名可以出现在模型的历史消息中，模型也可能自己猜出一个工具名。即使图书借出工具没有加载过、或者上轮曾经加载但本轮已经撤权，都不能仅靠“这次没有把它传给模型”保证安全。

所以权限判断应该在服务端做。发现阶段过滤目录是为了减少无关或不应暴露的能力；实际执行还要重新检查权限和对象范围。涉及真实状态修改的操作，按产品规约额外校验操作确认和请求版本。

## 三、Java 可运行小实验

下面用一张完全虚构的目录、一份可变权限集合和一组会话内已加载的工具模拟这四层。保存为 ToolDemo.java，使用 JDK 17 或更高版本执行 `java ToolDemo.java`（Java 单文件源码运行模式）。

```java
import java.util.*;

public class ToolDemo {
    static final Map<String, String> CATALOG = Map.of(
        "findBook", "book",
        "readBook", "book",
        "checkoutBook", "book",
        "findRoom", "room"
    );
    // One simulated session; policy can change during this session.
    final Set<String> allowed = new HashSet<>(
        List.of("findBook", "readBook", "findRoom"));
    final Set<String> discovered = new HashSet<>();
    final Set<String> loaded = new HashSet<>();
    int executions = 0;

    List<String> search(String topic) {
        var hits = CATALOG.entrySet().stream()
            .filter(e -> e.getValue().equals(topic))
            .map(Map.Entry::getKey)
            .filter(allowed::contains)
            .sorted().toList();
        discovered.addAll(hits);
        return hits;
    }

    boolean load(String id) {
        if (!discovered.contains(id) || !allowed.contains(id))
            return false;
        loaded.add(id);
        return true;
    }

    String call(String id) {
        // Dispatch guard, not just what the model happens to see.
        if (!loaded.contains(id) || !allowed.contains(id))
            return "DENIED";
        executions++;
        return "OK"; // Simulated executor, no external write.
    }

    static void check(boolean ok) {
        if (!ok) throw new AssertionError("unexpected behavior");
    }

    public static void main(String[] args) {
        var demo = new ToolDemo();
        var hits = demo.search("book");
        check(hits.equals(List.of("findBook", "readBook")));
        check(!demo.load("checkoutBook"));
        check(demo.call("findRoom").equals("DENIED"));
        check(demo.load("readBook"));
        check(demo.call("readBook").equals("OK"));

        // Policy revoked after the model already knows the tool.
        demo.allowed.remove("readBook");
        check(demo.call("readBook").equals("DENIED"));
        check(demo.search("book").equals(List.of("findBook")));
        check(demo.executions == 1);

        System.out.println("initial search = " + hits);
        System.out.println("loaded = " + demo.loaded);
        System.out.println("executions = " + demo.executions);
    }
}
```

运行结果如下：

```text
initial search = [findBook, readBook]
loaded = [readBook]
executions = 1
```

程序中验证了这些情况：

| 操作 | 预期 |
| --- | --- |
| 搜索 book | 仅返回获授权的 findBook、readBook |
| 试图加载 checkoutBook | 拒绝 |
| 直接调用获授权、但未加载的 findRoom | 拒绝 |
| 加载 readBook 并调用 | 通过 |
| readBook 撤权后，使用旧定义再次调用 | 拒绝 |
| 重新搜索 book | 只剩 findBook |

实际模拟执行次数为 1。最后一条很关键：即使旧定义仍在 loaded 集合中，调用也必须拒绝，因为 allowed 已经改变。清理模型上下文中的旧工具定义可以改善体验，却不能替代调用时的授权检查。

这只是单进程、单会话、串行的教学状态模型，没有真实工具、模型、网络或副作用，也没有验证并发撤权的原子性。实际的执行入口需要绑定可信用户身份、任务、资源和权限版本，考虑权限检查与外部操作之间的时间差，并在真正产生副作用的服务侧执行授权及必要的幂等控制。

## 四、怎么证明这套方案值得做？

先保留同一套工具调用入口和权限约束，仅将工具暴露策略作为变量，比较以下三组：

1. Eager：每轮直接提供全部当前获授权的工具定义。
2. Lazy：先查目录，再加载必要定义；限制搜索轮次及每轮返回数量。
3. Hybrid：明确任务直接加载常用能力，其余任务按需发现。

固定一批模拟任务和可用工具版本，至少要记录：

- 工具候选覆盖率：需要的工具是否出现在发现结果中。
- 正确工具调用率、任务完成率：查到了是否真的用对、任务是否最终完成。
- 完整请求输入量：不仅统计具体工具定义，还记上目录搜索、加载结果和多轮上下文；同一模型同一计量口径比较。
- 端到端延迟和模型调用轮次：按需加载额外的步骤可能抵消上下文节省。
- 权限回归：未授权、未加载、撤权之后、跨会话访问等测试是否被正确拒绝；正常授权调用也必须能跑通。

如果搜索只返回很少的工具，却频繁漏掉正确能力，就要调整发现策略，必要时给出受控的补充查询，不是要求模型凭空猜工具。如果某类任务具有稳定、明确的工具集，直接加载往往更简单。

## 五、面试追问

**按需加载是否一定能降低成本？** 不一定。它能减少一开始提供的工具定义范围，却增加搜索与加载步骤；需要以完整任务的输入量、调用轮次、质量和延迟判断。

**为什么不让模型自己判断哪些工具有权限？** 模型输出是请求，不是授权依据。权限需要由可信服务端根据实际调用者及资源校验，不能只信任提示词、工具列表或历史消息。

**为什么不直接重写 Agent 运行时？** 先以最薄的扩展验证发现策略和调用边界，保持已有执行入口不变，再根据实际框架能力决定是否需要重构。少写一套重复运行时不代表删除必要的权限校验、版本控制和审计机制。
