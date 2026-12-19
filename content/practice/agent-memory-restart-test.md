---
title: "Agent 说「记住了」，重启后怎么验？"
summary: "用虚构的时间格式偏好测试新会话、进程重启、用户纠正和撤销，分清模型猜对与系统真的读到了记录。"
slug: agent-memory-restart-test
order: 45
---

在一个虚构的活动公告助手里，用户说：「以后时间用 12 小时制。」Agent 当场回答「记住了」。同一个窗口再问，它答对了。**这只能证明当时的上下文里有这句话，不能证明下次还能用。** 测长期记忆，要把原对话拿走，再重启真正读取记忆的进程。

## 测的不是答对一次，而是状态有没有改变

这里假定没有偏好时，应用默认用 24 小时制。所有输入都是虚构的。每一步都开启新会话，问题里不重复提及格式，也不要让测试脚本把历史对话混进请求。

| 步骤 | 只问「下午三点半怎么写？」 | 还要断言什么 |
|---|---|---|
| 从未设置 | 15:30 | 来源是默认值，不是命中偏好 |
| 保存「12 小时制」，重启 | 3:30 PM | 读取到了已落盘的偏好 |
| 用户更正为「24 小时制」，再重启 | 15:30 | 读取到了新版本，不是碰巧走默认 |
| 用户撤销，再重启 | 15:30 | 回到默认，不允许旧版偏好复活 |

最后两步的文字答案完全一样，状态却不一样。只断言正文，无法看出系统有没有忽略纠正或撤销。后端测试最好同时断言**读到的版本、最终采用的来源、实际输出**。版本和来源可以从测试接口或事件里取，不必显示给最终用户。

## 一个能复跑的最小例子

把下面保存成 `memory_lab.py`，运行 `python3 memory_lab.py`。每次读写都启动**独立 Python 进程**；各进程只共享临时目录中的数据库，不共享变量或聊天内容。用追加记录表示修改，`NULL` 表示最新事件是撤销，读取时不能过滤掉它再找旧值。

```python
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

def worker(file, action, value=None):
    with closing(sqlite3.connect(file)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS pref ("
                   "revision INTEGER PRIMARY KEY, clock TEXT)")
        if action == "write":
            db.execute("INSERT INTO pref(clock) VALUES (?)", (value,))
            return
        row = db.execute("SELECT revision, clock FROM pref "
                         "ORDER BY revision DESC LIMIT 1").fetchone()
        rev, clock = row or (0, None)
        origin = "saved" if clock is not None else "default"
        output = "3:30 PM" if clock == "12h" else "15:30"
        print(f"{rev} {origin} {output}")

def replay():
    with TemporaryDirectory() as directory:
        db = str(Path(directory) / "prefs.sqlite")
        def call(*args):
            return subprocess.check_output(
                [sys.executable, __file__, db, *args], text=True
            ).strip()
        def expect(wanted):
            actual = call("read")
            assert actual == wanted, (wanted, actual)
            print(actual)
        expect("0 default 15:30")
        call("write", "12h")
        expect("1 saved 3:30 PM")
        call("write", "24h")
        expect("2 saved 15:30")
        call("write")
        expect("3 default 15:30")

if len(sys.argv) == 1:
    replay()
else:
    worker(*sys.argv[1:])
```

把查询改成 `WHERE clock IS NOT NULL ORDER BY revision DESC LIMIT 1` 再跑：前面仍能过，最后一项会失败，因为它错误地读回了第二版。这里用的是 [Python sqlite3 的事务上下文](https://docs.python.org/3/library/sqlite3.html#how-to-use-the-connection-context-manager)，写入正常退出时提交；数据库连接另行关闭。例子验证的是单机顺序读写，不涉及模型、跨实例同步、并发冲突或断电恢复。

## 接到实际 Agent 时，怎么分层验？

- **先验存储。** 对同一个测试档案，保存、更正、清除后通过新进程读取。再用另一个测试档案验证不会读到前者的偏好。示例数据库只服务一个档案，没有实现多用户隔离。
- **再验规则和回答。** 把读到的版本和生效来源记入测试记录，分别判断「取到了没」「有没有采用」「文字是否一致」。能从当前请求确定的临时指令，是否覆盖长期偏好，应有明确规则，并测完本次后长期设置是否仍在。
- **区分撤销和删除。** 上面的撤销只是停止使用旧偏好，数据库仍留有历史记录。用户如果要求真正删除，还要按产品规则处理原记录、索引、缓存和备份，不能把一条撤销事件当成删除完成。

「Agent 记住了」不该只是一句回复。可以先用重启前后的**版本和行为**证明最小链路，再做真实模型的对话验收。
