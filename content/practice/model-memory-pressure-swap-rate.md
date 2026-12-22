---
title: 模型加载后内存快满了，为什么系统还不一定卡？
slug: model-memory-pressure-swap-rate
order: 90
summary: 区分空闲内存、缓存、锁定内存和交换空间，用两个时间点的计数器验证实际换页活动。
---

部署本地模型时，看到系统内存几乎用完，很容易认为必须增加内存。其实内存状态有两个角度：**现在占了多少空间，和正在发生多少内存调度成本。** 两个角度都需要看，尤其是 CPU、GPU 共享系统内存的机器。

## 一、先看内存的用途，而不是只看剩余

以 macOS 活动监视器为例：

| 指标 | 怎么理解 |
| --- | --- |
| 空闲内存 | 当前没被使用的物理页，只是内存情况的一部分。 |
| 文件缓存 | 系统缓存文件来减少重复读取；需要时可让出一部分内存。 |
| 锁定内存（Wired） | 需要留在 RAM 的系统内存，不能把它当成普通闲置缓存。 |
| 压缩内存 | 系统压缩部分内存内容以腾出空间，压缩与解压也有成本。 |
| 已用交换空间（Swap Used） | 当前使用了多少磁盘交换空间；不是每秒读写了多少。 |
| 内存压力 | 系统根据空闲、换页速率、锁定内存和缓存等因素反映内存服务情况。 |

[Apple 的活动监视器说明](https://support.apple.com/guide/activity-monitor/view-memory-usage-actmntr1004/mac)也将内存压力与单纯占用量分开。如果只有很少空闲页、但有可回收缓存，系统可能仍然有良好的交互体验。反过来，持续大量换页或锁定内存长期占很高比例，才更值得关注。

这不是说缓存一定都能马上回收，或只要压力图暂时绿就永远没有问题。观察需要覆盖实际工作负载。

## 二、本地模型为什么需要分别看系统和应用？

在 Apple GPU 的统一内存架构中，CPU 和 GPU 使用同一份系统内存池。某些资源可以双端共享访问，某些资源仅由 GPU 使用，[Metal 资源存储模式文档](https://developer.apple.com/documentation/metal/choosing-a-resource-storage-mode-for-apple-gpus)解释了这个区别。

模型权重、KV Cache、计算工作区和应用自身都要占资源。一个进程的 RSS（常驻内存大小）不是 GPU 资源和整机压力的完整清单，不能把某个进程的 RSS 与所有 GPU 内存、系统锁定内存简单相加，也不能把整个系统锁定内存变化全部归因于一个进程。

Java 开发者可以类比：JVM 的堆大小不是整个 Java 进程或整机的内存大小，堆外缓冲区、线程栈与其他进程也需要空间。读到一个局部指标时，应先确认它的统计口径。

## 三、为什么 Swap Used 很大，也不一定正在卡？

想象两个虚构的十秒测量窗口，开始时都报告 Swap Used 为 4 GiB。

- A：这十秒没有新的换入、换出页；
- B：这十秒换入了 1600 页、换出了 3200 页。

在示例中每页大小是 16 KiB。B 在窗口内发生了换页活动，而 A 没有。仅看起点时的 Swap Used 无法区分它们；B 结束时的交换空间占用也不必等于起点。

这里用标准库写一个小型计数器解析实验，模拟 macOS `vm_stat` 单次输出中涉及的字段。实际采样时页面大小要从输出读取，不要写死；两个快照作差再除以间隔。**这只是按页数折算的流量，不等价于真实磁盘 I/O 字节数或耗时**（压缩等机制会影响实际开销）。

```python
import re

def parse_vm_stat(text):
    size = int(re.search(r"page size of (\d+) bytes", text).group(1))
    def counter(name):
        return int(re.search(rf"^{name}:\s*(\d+)\.", text, re.M).group(1))
    return size, counter("Swapins"), counter("Swapouts")

def rates(before, after, seconds):
    a, si0, so0 = parse_vm_stat(before)
    b, si1, so1 = parse_vm_stat(after)
    if a != b or si1 < si0 or so1 < so0 or seconds <= 0:
        return None  # Counter reset or invalid interval; do not report negative I/O.
    return tuple(round((n * a) / seconds / 2**20, 3)
                 for n in (si1-si0, so1-so0))

def snapshot(swapins, swapouts):
    return (f"Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            f"Swapins: {swapins}.\nSwapouts: {swapouts}.\n")

# Synthetic counters; both test windows are assumed to report Swap Used = 4 GiB.
start = snapshot(10000, 20000)
idle = rates(start, snapshot(10000, 20000), 10)
busy = rates(start, snapshot(11600, 23200), 10)
assert idle == (0.0, 0.0)
assert busy == (2.5, 5.0)
assert rates(start, snapshot(2, 3), 10) is None
print("idle, swap-in/out MiB/s:", idle)
print("busy, swap-in/out MiB/s:", busy)
print("counter reset: discarded")
```

保存为 `swap_rate.py` 后运行 `python3 swap_rate.py`。预期结果：

```text
idle, swap-in/out MiB/s: (0.0, 0.0)
busy, swap-in/out MiB/s: (2.5, 5.0)
counter reset: discarded
```

如果计数器回退，例如系统重启导致累计值清零，不能直接相减得到负速率，应重新开始一个测量窗口。示例只验证算术和异常处理，不是某台电脑或某个模型的真实性能测试。

## 四、如何给一次模型部署做内存验收

在有权操作的自己的设备上，不需要故意运行到内存耗尽。先做三个可比阶段：

| 阶段 | 观察什么 |
| --- | --- |
| 未加载模型 | 基线压力、缓存、锁定空间、交换空间和常用应用交互。 |
| 已加载并处理同样请求 | 同时看模型运行状态、请求耗时、生成速度、压力变化和换页增量。 |
| 正常结束模型进程 | 观察锁定或应用内存是否下降，压力是否恢复；文件缓存不一定立即消失。 |

在 macOS 上，可以直接打开活动监视器的内存标签并只读执行 `vm_stat`。分别保存两个完整的、无间隔参数的单次快照，用真实经过的秒数计算差值。实际输出项随系统版本而变，缺字段就说明当前脚本不适用，不填假值。如果模型运行时支持自身的内存统计，也应结合其口径和系统统计一起查看。

控制模型版本、输入长度、并发量和其他应用负载，分开记录冷加载与热推理。还要关注持续响应时间和错误，而非只在空闲时截一张图。观察到压力持续走高、请求相比基线退化，再考虑减少上下文、并发、模型尺寸，或者增加内存。不要通过强制清缓存来制造一张漂亮的空闲内存截图。

## 面试自测

1. **为什么缓存不等于内存泄漏？** 缓存为性能服务，有自己的生命周期和回收机制；是否泄漏要检查有无持续不可回收的增长。
2. **Swap Used 不变是否证明没有换页？** 不证明。换入、换出可能同时发生，净变化小但活动不少。观察增量计数及实际延迟。
3. **显卡是统一内存，能把系统内存和 GPU 内存相加作为模型容量吗？** 不可以。它们使用同一系统内存资源；实际可用量还受系统、运行时、模型缓存与其他应用限制。
