---
title: 把 GPU 做成服务：开发机真的借到了显卡吗？
slug: remote-inference-service-boundary
order: 85
summary: 区分远程模型 API、远程开发和外接显卡，用独立进程验证接口边界、模型证据和断线行为。
---

写 Java Agent 时有一个很实际的问题：开发机的算力不够，另外一台电脑有 GPU，能不能让两台电脑配合？可以，不过最简单的做法通常不是把 GPU 变成开发机的一块设备，而是让另一台机器提供**推理服务**。

## 一、三种做法不要混淆

| 方式 | 代码实际运行在哪 | 数据怎么走 |
| --- | --- | --- |
| 外接显卡 | 开发机 | 通过受支持的硬件连接与驱动使用显卡 |
| 远程 SSH 开发 | 推理机 | IDE 与终端远程操作，Python 进程在另一台机器 |
| HTTP 推理服务 | Java 应用在开发机，模型进程在推理机 | 请求输入数据，返回模型结果 |

当 Java 用 HTTP 调用另一台机器时，本地 PyTorch 不会因此多出一块 CUDA 设备，两台机器的内存也没有自动合并。模型权重、计算算子、KV Cache 通常由推理服务所在机器管理，调用方只需要知道网络地址和接口协议。

用 Java 后端的思路看，它就像一个独立服务：

```text
开发机：Spring 应用 / Agent
  │  输入、参数、请求标识
  ▼
私有网络 + 访问控制
  │
  ▼
推理机：HTTP 服务 → 模型运行时 → GPU / CPU
  │
  └────────────── 结果或流式内容 → 开发机
```

这样做的收益是业务和算力可以独立部署，不需要把每个 Java 应用都装上 GPU 驱动。代价是多了一个网络边界：推理机休眠、服务重启、请求超时、排队和权限错误都必须被应用处理。

## 二、先通过接口验收，再通过模型验收

例如对着一个兼容接口发送提示词，得到了一段合理的文本。这其实只证明某个服务返回了结果，不能单凭 HTTP 200 断言真实模型运行过，或 GPU 已经加速。模拟服务、缓存、CPU 回退，甚至另外一个模型都可能返回同样的内容。

把验收拆开：

| 关注点 | 需要的证据 |
| --- | --- |
| 接口连通 | 指定地址收到合法请求、返回符合协议的响应 |
| 模型身份 | 实际加载的模型版本或权重标识与预期一致 |
| 计算设备 | 推理机的运行时设备信息、实际推理期间的资源观测 |
| 结果质量 | 可重复的合成任务、基线输出和错误案例 |
| 故障行为 | 停掉预期服务后明确失败，不偷偷改用未授权的后端 |

### 一个不需要 GPU 的实验

这个练习用 Python 标准库启动独立进程，在本机回环地址分配一个临时端口。服务器只是把文字大写，**没有模型**，不读取文件、不调用外部服务。客户端通过 HTTP 发送数据；运行进程不同，模拟的是调用边界而非跨机器网络或真实推理。

```python
import json, multiprocessing as mp, os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import Request, urlopen
from urllib.error import URLError

class Stub(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/generate":
            self.send_error(404)
            return
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        body = json.dumps({
            "text": data["text"].upper(),
            "backend": "stub",
            "pid": os.getpid(),
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

def serve(ready):
    with HTTPServer(("127.0.0.1", 0), Stub) as server:
        ready.send(server.server_port)
        ready.close()
        server.serve_forever()

def generate(port, text):
    req = Request(f"http://127.0.0.1:{port}/generate",
                  data=json.dumps({"text": text}).encode(),
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=2) as response:
        return json.load(response)

if __name__ == "__main__":
    ctx = mp.get_context("spawn")
    recv, send = ctx.Pipe(duplex=False)
    worker = ctx.Process(target=serve, args=(send,))
    worker.start()
    send.close()
    try:
        assert recv.poll(5), "worker did not start"
        port = recv.recv()
        out = generate(port, "hello")
        assert out["text"] == "HELLO"
        assert out["pid"] == worker.pid != os.getpid()
        print("HTTP contract: PASS; separate process: PASS")
        assert out["backend"] == "stub"
        print("GPU acceptance: NOT VERIFIED")
    finally:
        recv.close()
        if worker.is_alive():
            worker.terminate()
        worker.join(5)
        assert not worker.is_alive()
    try:
        generate(port, "hello")
    except (URLError, TimeoutError):
        print("worker stopped: explicit failure")
    else:
        raise AssertionError("unexpected response after worker stopped")
```

保存为 `service_boundary.py` 后运行 `python3 service_boundary.py`。预期三行结果：

```text
HTTP contract: PASS; separate process: PASS
GPU acceptance: NOT VERIFIED
worker stopped: explicit failure
```

第一行是接口和进程边界通过；第二行刻意没有通过 GPU 验收。真实服务不能只信任业务响应里的一个 `backend` 字符串，还需要在推理机独立确认配置、模型及设备运行情况。最后一行是负向用例：停止指定服务后客户端没有悄悄使用本地替代结果。这个实验没有测远程带宽、真实模型准确率或 GPU 性能。

## 三、把实验换成真实模型服务

以 Ollama 的本地 API 为例，先在推理机安装与系统、显卡、驱动匹配的版本，并准备有权使用的本地模型。用 `ollama list` 选择已安装的模型标识，再在**推理机自己**通过回环接口测试：

```bash
curl -fsS --max-time 120 http://127.0.0.1:11434/api/generate \
  -H 'Content-Type: application/json' \
  -d '{"model":"REPLACE_WITH_LOCAL_MODEL","prompt":"Explain what an HTTP request is.","stream":false}'
```

替换模型名再执行。[Ollama 生成接口](https://docs.ollama.com/api/generate)支持流式和非流式响应；这里先用非流式简化联调。在端点能返回以后，检查运行时的 `ollama ps`，其 PROCESSOR 列可以辅助判断模型是加载至 GPU、CPU 还是两者都有。实际请求期间结合服务器日志和设备监控核对，避免只看模型已加载的状态。[Ollama 本地 FAQ](https://docs.ollama.com/faq)

确认本机服务以后，再把客户端的地址改成经过授权的私有访问入口。不要把本地模型接口直接暴露给公网；例如 [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve) 可在私有网络中代理本地服务，仍需配置谁能访问它。Ollama 本地接口本身不要求 API 鉴权，不能把 SDK 中随便填写的 API Key 当作登录保护。[认证说明](https://docs.ollama.com/api/authentication) 多用户场景建议另加鉴权、配额与请求大小限制，模型服务不可用时保留明确的失败状态。

## 四、网络是否会成为瓶颈？

不要用显卡理论算力直接推导 API 延迟。模型和后端已经确定后，分别记录：

- 客户端的端到端耗时、首个非空文本块时间（开启流式时）、最终输出时间。
- 服务器的排队、模型载入、输入处理、生成耗时；如果框架提供计时字段，阅读各自的定义，不把它们随意相加。
- 请求与响应的实际大小、同时在处理的任务数、错误率和超时情况。

文字生成常见的输入输出量与模型权重大小无关；音频、图片、视频的传输成本则可能显著。模型权重固定位于推理机并不意味着每种任务的网络成本都小。冷启动和热模型状态也应分开测。

对于长任务（例如音频转写）可以进一步设计任务 ID、进度查询和有界队列。只有在请求重试语义明确时自动重试；已经提交成功却未收到响应的任务尤其要注意重复计算或重复写入。

## 面试追问

1. **为什么开发机的模型 SDK 能调用远程 GPU，却不能直接把本机 tensor 放到远程显卡？** SDK 通过 RPC/HTTP 发任务，远端进程拥有设备句柄、内存与运行时；这与本机设备驱动是不同接口。
2. **为什么模型 API 返回 200 不够？** 它只证实一次协议交互，仍要验模型身份、实际设备、质量及错误行为。
3. **如何定位“GPU 明明很快，Agent 仍然很慢”？** 拆分客户端计时和推理服务内部阶段，再控制输入、模型、冷/热和并发做对照，避免把排队或传输误当 GPU 计算。
