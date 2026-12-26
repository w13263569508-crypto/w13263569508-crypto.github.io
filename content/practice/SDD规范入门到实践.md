---
title: SDD 规范驱动开发：从入门到工程化实践
summary: "用虚构的 CSV 导出需求演示增量规格与回归门禁：新功能测试通过，为什么还要拦住发布？"
---

AI 帮忙写了一个导出功能。第一轮测试通过了，第二轮把导出上限从 100 改到 200，再隐藏邮箱字段。刚改完的两个功能都通过测试，旧的排序却没了。如果只检查本轮需求，就会漏掉这个回归。

**SDD（Specification-Driven Development，规范驱动开发）** 的价值不是要求 AI 写更多文档，而是将容易丢失的需求、设计决定和验收条件放进能审查、能版本化、能验证的工程产物里。

## 一、先把四类信息分开

| 文档 | 回答的问题 | 例如 |
| --- | --- | --- |
| 提案（proposal） | 为什么改、改到什么范围？ | 控制导出文件大小、减少不必要字段 |
| 规格（spec） | 哪些外部行为必须成立？ | 上限 200、按 ID 升序、邮箱不输出 |
| 设计（design） | 怎样实现、有哪些取舍？ | 先排序再截断，用 CSV 库序列化 |
| 任务（tasks） | 怎么分步完成与检验？ | 写回归测试、调整查询、运行整个测试组 |

需求写得清楚不等于实现一定正确。规格评审负责减少歧义，技术评审关注实现和风险，测试验证可观测的行为；三者不能相互替代。

![旧流程示意：意图澄清、行为契约、架构方案和任务拆分，再到代码执行](spec-workflow.png)

对于代码拼写、局部样式等低风险问题，简短的目标和检查项可能已经足够；对于跨模块变更、接口协议和数据写入，需要更完整的规格与验收。

## 二、选择工具：先看要持久化什么

| 方法 | 主要用途 | 使用边界 |
| --- | --- | --- |
| IDE 计划模式 | 先确认改动范围，再执行代码 | 是否保存计划、如何恢复，以具体工具版本为准 |
| GitHub Spec Kit | 用规格、方案、任务组织开发 | 不必为每个小改动强行引入完整流程 |
| OpenSpec | 以变更提案和增量规格组织演进 | 归档前要审查变更和现有规范的冲突 |

参考：[OpenSpec 官方项目](https://github.com/Fission-AI/OpenSpec)、[GitHub Spec Kit 官方项目](https://github.com/github/spec-kit)。命令、支持的编辑器和目录结构可能随版本变化，安装前查看当前官方文档。这里演示通用流程，不依赖某个编码助手。

对多年演进的系统，不需要一开始就把几十万行代码的规范全部补齐。先从当前要改的模块补起，同时记录旧行为，逐步将已确认的增量规格合并回有效规格集。这就是增量规格适合存量工程的原因。

## 三、增量规格：新需求不等于完整需求

以下是一个完全虚构的图书目录 CSV 导出功能。其中 ID 唯一，标题和邮箱均是虚构数据。

第一版：

| 编号 | 有效要求 |
| --- | --- |
| R1 | 可被标准 CSV 解析器读取，包含 id、title |
| R2 | 返回至多 100 条；不足 100 条时完整返回 |
| R3 | 按数字 ID 升序排序后截断 |

第二版的变更：

- 修改 R2：上限改为 200。
- 新增 R4：导出列只能有 id、title，邮箱字段不得输出。
- R1、R3 未修改，仍然有效。

![规格 v1 将 R2 上限从 100 更新为 200，增加 R4 隐藏邮箱；R1 与 R3 保持有效；第二版门禁包括 R1、R2、R3、R4](sdd-spec-version-regression.webp)

**本轮改动测试 = R2 + R4；第二版完整回归 = R1 + R2（新版）+ R3 + R4。** 旧的 100 条上限已经被替代，不能同时把旧上限和新上限作为发布条件。对于撤销的要求也应标记状态，保留历史而不继续执行旧断言。

## 四、五分钟可运行练习：新的测试通过，旧行为退化

这段 Python 标准库实验模拟 Java 后端的独立验收测试。故意让候选实现使用输入顺序，验证只测试新增和修改项会漏掉旧排序。数据是虚构的，不使用真实邮箱或服务。

```python
import csv
import io

rows = [
    {"id": i, "title": f"Book {i}", "email": f"book{i}@example.invalid"}
    for i in range(205, 0, -1)
]

def export_books(items, *, fix_order):
    selected = sorted(items, key=lambda x: x["id"]) if fix_order else items
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=["id", "title"],
                            extrasaction="ignore")
    writer.writeheader()
    writer.writerows(selected[:200])
    return out.getvalue()

def verify(exporter):
    text = exporter(rows)
    reader = csv.DictReader(io.StringIO(text))
    fields = reader.fieldnames or []
    parsed = list(reader)
    ids = [int(r["id"]) for r in parsed]

    return {
        "R1": {"id", "title"} <= set(fields)
              and all(r["title"] for r in parsed),
        "R2": len(parsed) == 200
              and len(list(csv.DictReader(io.StringIO(exporter(rows[:3]))))) == 3
              and len(list(csv.DictReader(io.StringIO(exporter([]))))) == 0,
        "R3": ids == list(range(1, 201)),
        "R4": fields == ["id", "title"] and "@example.invalid" not in text,
    }

for label, fixed in [("candidate", False), ("fixed", True)]:
    checks = verify(lambda items: export_books(items, fix_order=fixed))
    changed_only = all(checks[r] for r in ("R2", "R4"))
    full = all(checks.values())
    print(label, checks, "changed_only:", changed_only, "full:", full)
    assert changed_only and full == fixed
```

输出（实际运行）：

```text
candidate {'R1': True, 'R2': True, 'R3': False, 'R4': True} changed_only: True full: False
fixed {'R1': True, 'R2': True, 'R3': True, 'R4': True} changed_only: True full: True
```

候选实现只通过本轮变化的两个测试，完整回归却拒绝它；修复排序后四项都通过。测试检查的是最终导出文件，不读取函数内部变量，所以可以替换成 Java HTTP 接口返回的 CSV。实际服务还应补上转义字符、权限、分页一致性、重复 ID、并发数据变更和大数据量等测试。这里没有运行真实服务，也不能证明所有邮箱泄漏路径均被拦截。

## 五、把规范从 Markdown 接到真实交付

可以用任意支持版本控制的工程流程：

1. **提出变更**：列清楚目标、影响范围及不改的行为。遗留系统先从真实回归样例提取现有行为，不把历史缺陷误当作需求。
2. **审查设计**：核对 API 契约、数据、权限、失败与恢复；必要时让负责人明确未决问题。
3. **执行任务**：每个任务关联一个需求 ID。代码改完不是自动完成，至少要有相关测试结果。
4. **独立验收**：用外部入口和最终产物检查有效规格，保留失败样例与证据。不能让执行者为了通过验收而随意删除测试。
5. **归档**：仅在验收通过后，把确认的规格变更纳入主规格。保存代码与规格版本，方便重启、回滚和追溯。

还可分三层降低 AI 执行偏差：

- 规则层：命名、依赖约束和安全边界。安全权限应由运行时执行，而不是仅靠文档。
- 示例层：提供已经验证的 CRUD、接口和测试模板，减少重复解释。
- 接口层：让编码助手在授权范围内读取真实 API Schema、公开需求文档；读取接口不等于自动理解业务，仍要验证。

## 六、面试追问

**Q：SDD 和 TDD 有什么区别？** SDD 先持久化目标行为、设计约束和验收范围，TDD 用失败测试、实现、重构逐步交付行为。可以结合：把规格中的 Given/When/Then 场景转成测试。只有规格说明，没有可执行验证，不等于 TDD。

**Q：为什么不能只测这次改动？** 新增、修改和未修改的需求都可能因为同一段代码变更受到影响。要根据依赖范围选择回归，同时对被替代的旧规格更新或停用测试。

**Q：AI 能否自行判断任务完成并归档？** 可以辅助整理证据，但不能把模型自评当作唯一验收标准。发布门禁读取可信测试结果、权限与业务副作用；对于高风险操作还要有独立审批。

相关实践：[为什么单测全绿，Agent 任务还是跑不通？](agent-workflow-real-entry-tests.html)；[Python 迁到 Java，准确率一样不代表行为一样](python-java-row-parity.html)。
