# Serial Port Assistant — Universal AI Agent Instructions

> 通用串口助手指令 — 适用于 OpenAI Codex / Cursor / Windsurf / Aider / 任意 AI Coding Agent
>
> 核心原则: 本工具是一个独立的 Python CLI 脚本，你只需要知道它的路径和命令格式即可使用。

## 安装

```bash
pip install pyserial
```

## 脚本路径

将以下路径保存为变量或直接使用:

```bash
# 按实际路径替换
SERIAL_CLI="/path/to/serial-port-assistant/scripts/serial_cli.py"
```

## 命令参考

### 列出所有可用串口

```bash
python "$SERIAL_CLI" list
```
输出 JSON，包含 `ports` 数组和 `count`。

### 查看串口详细信息

```bash
python "$SERIAL_CLI" info COM3
```
返回设备描述、VID/PID、是否可打开、波特率测试结果。

### 发送数据并等待回复 (最常用)

```bash
# ASCII 模式，支持转义字符 \r \n \t
python "$SERIAL_CLI" txrx COM3 "AT\r\n" -b 115200 -w 2

# HEX 模式 (空格可选)
python "$SERIAL_CLI" txrx COM3 "01 03 00 00 00 01 84 0A" --hex -b 9600

# 完整参数
python "$SERIAL_CLI" txrx <port> <data> \
  -b <baudrate> \
  --bytesize 8 \
  --stopbits 1 \
  --parity N \
  -w <wait_seconds>
```

### 仅发送数据

```bash
python "$SERIAL_CLI" send COM3 "Hello\r\n" -b 115200
python "$SERIAL_CLI" send COM3 "AA BB CC" --hex -b 9600
```

### 仅读取数据

```bash
# 等待 3 秒
python "$SERIAL_CLI" read COM3 -b 115200 --timeout 3

# 收到一次数据就返回
python "$SERIAL_CLI" read COM3 -b 115200 --once --timeout 5
```

### 持续监听 (NDJSON 流式输出)

```bash
python "$SERIAL_CLI" monitor COM3 -b 115200 --timeout 30
```

### 扫描所有串口

```bash
python "$SERIAL_CLI" scan
```
⚠️ 会向所有串口发送测试数据，谨慎使用。

### 交互式终端 (实时双向通信)

```bash
# ASCII 模式
python "$SERIAL_CLI" interact COM3 -b 115200

# HEX 模式
python "$SERIAL_CLI" interact COM3 -b 115200 --hex
```

进入后:
- 输入文本 → 发送 (支持 `\n` `\r` `\t` 转义)
- `/hex` → 切换 HEX 模式
- `/quit` → 退出
- 接收数据实时显示: `[时间戳] ← RX HEX | ASCII`

> 注意: `interact` 是阻塞式终端，适合人类使用。AI Agent 应使用 `txrx` + `monitor` 组合实现自动化双向通信。

## 参数说明

| 参数 | 默认值 | 可选值 | 说明 |
|------|--------|--------|------|
| `-b / --baudrate` | 115200 | 300~921600 | 波特率 |
| `--bytesize` | 8 | 5/6/7/8 | 数据位 |
| `--stopbits` | 1 | 1/1.5/2 | 停止位 |
| `--parity` | N | N/E/O/M/S | 校验位 (无/偶/奇/标记/空格) |
| `--timeout` | 1.0 | 任意浮点数 | 操作超时秒数 |
| `-w / --wait` | 1.0 | 任意浮点数 | txrx 等待回复秒数 |
| `--hex` | false | flag | 数据为 HEX 格式 |
| `--once` | false | flag | read 收到一次即返回 |
| `--raw` | false | flag | read/monitor 直接输出原始字节 |

## AI Agent 使用建议

1. **用户问"有哪些串口"** → `list`
2. **用户想连某个串口** → 先 `info` 确认可用
3. **用户要发指令** → 用 `txrx`，同时看到发送和回复
4. **用户只想看设备输出** → `read` 或 `monitor`
5. **不知道波特率** → 先试 115200，不行换 9600
6. **解析输出** → JSON 中的 `hex` 和 `ascii` 字段可并用展示

## 输出展示格式建议

将 JSON 结果以可读格式呈现给用户:

```
📤 发送 (COM3 @ 115200):
   HEX: 41 54 0D 0A
   ASCII: AT..

📥 回复 (12 bytes):
   HEX: 4F 4B 0D 0A
   ASCII: OK..
```

## 错误处理

脚本返回的 `error` 字段包含中文错误描述，直接展示给用户即可:
- 串口被占用 → 提示关闭其他工具
- 串口不存在 → 提示用 `list` 查看
- HEX 格式错误 → 提示检查格式
