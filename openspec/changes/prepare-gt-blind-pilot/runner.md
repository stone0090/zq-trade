# G · 单例推理执行器

只处理一份已渲染的匿名文本。这里没有选样、产包、提示修改、真实标注、写库或回读操作。控制端仍须遵守 [首批交接条件](handoff.md)。工具验证通过不代表实标已放行。

## 接入

在工作树根目录用主仓解释器。由控制端直接连接管道或传递内存对象。每例新建一个进程，批内不向后续例回送结果。不可将输入、映射、结果或事件写入命令行、日志、工作树或会话。生产调用须捕获输出并检查退出码，禁止将真实输出显示到终端。

```sh
/Users/stone/Code/github/stone0090/zq-trade/venv/bin/python -B -I scripts/gt_blind_runner.py --timeout 180
```

- stdin 是 G 的 render 返回文本的 UTF-8 字节，最多 1 MiB，以 EOF 结束。不可再包一层 JSON。执行器接受任意非空合法文本，**没有核验输入来自 render**。C 须在调用前锁定版本、模板、行情和入口。
- 返回码 0 时 stdout 仅有模型返回的单个 JSON 对象原始 UTF-8 字节，不追加换行。最大 64 KiB。调用方应持续排空输出管道。非零退出时废弃全部输出，常规失败只向 stderr 写 BLIND_RUNNER_ERROR。进程异常、中途断管或外部终止也不得采纳部分结果。
- 进程内可用 `from scripts.gt_blind_runner import run, BlindRunnerError` 和 `answer_json = run(rendered, timeout=180)`。传 str，返回 bytes。超时为正数秒，默认 180，最多 900。CLI 时限含读入、子进程双向传输和等待退出。应由控制端另设外层时限，处理调用方自身阻塞或异常退出。
- 仅当执行成功，C 才能用同一份包和独立锁调用原 G 的 `validate(packet_json, answer_json, **locks)`，并按已验收协议处理。合法 JSON 对象也可能不是有效六维答案。失败不降档、不复用上下文、不代填、不自动重试。

## 实际防护

1. 目标环境为 macOS，需本机 /usr/bin/sandbox-exec 和可信 PATH 上的 codex。每次在 /tmp 下新建空目录，离开后自动清理。stdin 直传，子进程独立进程组，只继承 HOME 与 PATH，另设 LANG 和 RUST_LOG。stderr 丢弃，不保存消息、原始输出或子进程日志。不传认证参数，不解析凭据。Codex CLI 使用自身已有认证。
2. 固定 `codex exec --ephemeral --ignore-user-config --strict-config --sandbox read-only --skip-git-repo-check -m gpt-6.3-astra -c model_reasoning_effort=high --json --color never -`。完整开关见脚本的 _COMMAND。只在本进程配置 OpenAI Responses HTTP，关闭 WebSocket，不设置自定义端点。默认连接在本机合成探测中曾产生重试错误，任何错误事件都必须拒绝。
3. 关闭历史持久化、记忆读写、项目文档、内置技能、搜索、shell、统一执行、应用、插件、钩子、浏览器、计算机操作、图像、代理协作等入口。MCP 配置设空，审批策略 never。显式启用跳过主机技能发现，抑制该实验功能的通用提示。没有关闭事件校验。
4. 额外的 macOS 路径限制使 AGENTS.md 和 AGENTS.override.md、常见本地技能、记忆、历史、会话、工作树及名为 zq-trade 的目录对 CLI 不可用。策略用 ENOENT 表示路径不可见，避免默认的权限错误触发 CLI 的错误事件。无沙箱启动能力时不降级。
5. 逐行解析 stdout，仅依次允许 thread.started、turn.started、item.completed（唯一 agent_message，phase 为 final_answer）、turn.completed（白名单 usage）。限定字段、类型与大小，拒绝重复键、非法 UTF-8 和非标准数字常量。每行最多 512 KiB，总量 1 MiB。任何工具、评论、错误、未知或多余事件均拒绝。读完 EOF、子进程成功退出后才交付答案。失败或超时清理进程组。

## 证据和限制

- 本机 codex-cli 0.177.1。用临时假 HOME 和假 CODEX_HOME 做 debug prompt-input 对照。仅设 project_doc_max_bytes=0 时项目指令消失，全局指令仍可见。加路径限制和关闭内置技能后，合成全局、项目指令及技能列表不再出现，合成用户消息仍在。此探针用于验证该版本的上下文组装行为，无法逐字审计真实请求。
- 只读与路径限制并非全盘隔离，路径黑名单不会覆盖任意副本、所有别名和系统注入。CLI 仍需访问认证与网络，执行器不能证明客户端零缓存、服务端零留存，也不能指定或证明模型服务端实际修订。子进程组清理不能覆盖自行脱离进程组的程序。
- 本机严格配置不支持通用的 tool_choice=none 或 tools.enabled=false。逐项禁用加事件检查能拒收可见的违规行为，无法证明模型端工具清单为空、CLI 完整上报每个内部动作，或撤销事件到达前已发生的动作。若验收要求可证明的绝对禁工具，须由控制端另行核实执行环境，在此之前保持准备态。
- 环境、CLI 版本、功能旗标或事件字段变化均需重新验证。失败先对合成输入排查，不得为接纳真实结果扩大事件白名单。禁用 shell、插件等依赖本版 CLI 对功能开关的实现。

## 本地复验

仅下列第一条是纯离线单测。第二条会通过现有 CLI 发出一次极小的合成模型请求。真实数据禁止使用此终端示例。

```sh
/Users/stone/Code/github/stone0090/zq-trade/venv/bin/python -B -I tests/test_gt_blind_runner.py
printf '%s\n' '仅做合成通信测试。不要调用任何工具。只输出 JSON 对象 {"smoke":true}。' | /Users/stone/Code/github/stone0090/zq-trade/venv/bin/python -B -I scripts/gt_blind_runner.py --timeout 90
```

## 本轮记录

2026-12-14 在指定工作树直接执行，离线测试 12 项通过，包含 macOS 原生路径拒绝与普通文件可读对照。受另一个 Seatbelt 沙箱约束的进程中嵌套启动会失败，执行器没有无沙箱后备路径。使用上述合成输入经完整包装器调用本机 Codex CLI，退出码 0，stdout 为 14 字节预期 JSON 对象，stderr 为空。未触及任何真实行情或答案，未接通写库和回读。
