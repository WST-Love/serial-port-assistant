<p align="center">
  <img src="https://img.shields.io/badge/version-15.0-blue" alt="version">
  <img src="https://img.shields.io/badge/python-3.8+-green" alt="python">
  <img src="https://img.shields.io/badge/platform-Win%20%7C%20Linux%20%7C%20macOS-lightgrey" alt="platform">
  <img src="https://img.shields.io/badge/license-MIT-yellow" alt="license">
</p>

# Serial Port Assistant / 串口助手 v15.0

> Universal serial debugging tool — built for both humans and AI agents.
> <br>
> 通用串口调试工具 — 同时服务于人类工程师与 AI 编程助手。

---

## 🎯 Highlights / 核心亮点

<table>
<tr>
<td width="50%">

**🤖 AI Agent Native**<br>
<sub>All CLI commands output structured JSON. Designed for Claude Code, OpenAI Codex, Cursor, and any AI coding agent.</sub>

</td>
<td width="50%">

**🤖 AI Agent 原生**<br>
<sub>所有 CLI 命令输出结构化 JSON，专为 AI 编程助手设计。</sub>

</td>
</tr>
<tr>
<td>

**🔗 Dual-Mode Sync**<br>
<sub>GUI (for humans) + CLI (for agents). CLI can remote-control the GUI — status stays in sync.</sub>

</td>
<td>

**🔗 双模双向同步**<br>
<sub>GUI 供人交互，CLI 供 Agent 自动化，CLI 可遥控 GUI，状态实时同步。</sub>

</td>
</tr>
<tr>
<td>

**🎨 Modern IDE-Style UI**<br>
<sub>Draggable split pane, Dark/Light themes, polished industrial look.</sub>

</td>
<td>

**🎨 现代 IDE 面板风格**<br>
<sub>可拖拽分隔条、Dark/Light 主题、精修工业质感。</sub>

</td>
</tr>
<tr>
<td>

**🏭 Industrial-Grade**<br>
<sub>Modbus CRC-16, DTR/RTS flow control, hot-plug detection, auto-reconnect.</sub>

</td>
<td>

**🏭 工业级兼容**<br>
<sub>Modbus CRC-16、DTR/RTS 硬件流控、热插拔检测、自动重连。</sub>

</td>
</tr>
</table>

## 📸 GUI / 图形界面

| Feature / 功能 | Description / 说明 |
|---|---|
| 🖥 IDE Panel Layout / IDE 面板布局 | Draggable splitter bar: settings panel + main area. 可拖拽分隔条，左侧设置面板 + 右侧主区域 |
| 🌓 Dark/Light Theme / 主题切换 | One-click toggle between VSCode-style dark and industrial light. 一键切换深色/浅色 |
| 📊 Dual-Column Display / 双栏显示 | HEX \| ASCII side by side, with ← RX / → TX direction arrows. HEX 与 ASCII 并排显示，带收发方向箭头 |
| 📜 Command History / 命令历史 | ↑↓ to recall previous commands. ↑↓ 键回溯已发送命令 |
| ⏱ Timed Send / 定时发送 | Auto-repeat with configurable millisecond interval. 可设毫秒级间隔自动循环发送 |
| 🔢 Modbus CRC-16 | One-click append CRC-16 checksum. 一键追加 Modbus CRC-16 校验码 |
| 📤 Export / 日志导出 | Save logs to `.txt` or `.csv`, with real-time CSV logging. 导出日志为 .txt / .csv，支持实时 CSV 记录 |
| ⚡ Quick Presets / 快捷预设 | Horizontally scrollable preset buttons, unlimited count. 横向滚动快捷发送按钮，无数量限制 |
| ⚙️ Flow Control / 硬件流控 | DTR / RTS control + auto-reconnect, collapsible panel. DTR/RTS 控制 + 自动重连，可折叠高级面板 |
| 🔌 Hot-Plug Detection / 热插拔检测 | Auto-detect serial port connect/disconnect. 自动感知串口插入和拔出 |
| 🔍 Smart Filter / 智能过滤 | Regex + tag filter (RX/TX/SYS/ERR). 正则匹配 + 标签筛选 |

## 🔧 CLI Commands / 命令行

| Command | Description / 说明 |
|---|---|
| `list` | List all available serial ports / 列出所有可用串口 |
| `info <port>` | Show port details + connectivity test / 查看串口详情，含连通性测试 |
| `txrx <port> <data>` | Send data and wait for response ⭐ / 发送数据并等待回复（最常用） |
| `send <port> <data>` | Send only / 仅发送 |
| `read <port>` | Read only / 仅读取 |
| `monitor <port>` | Continuous listen, streaming NDJSON / 持续监听，流式输出 |
| `scan` | Scan all ports for responding devices / 扫描全部串口检测响应设备 |
| `interact <port>` | Interactive terminal, real-time bidirectional / 交互式终端，实时双向 |
| `ctrl <action>` | Remote-control the GUI / 遥控 GUI（双向同步） |

### Quick Examples / 快速示例

```bash
# List all ports / 列出所有串口
python serial_cli.py list

# Send AT command and read reply / 发送 AT 指令并看回复
python serial_cli.py txrx COM3 "AT\r\n" -b 115200 -w 2

# Send HEX data with CRC / 发送 HEX 数据并自动追加 CRC
python serial_cli.py txrx COM3 "01 03 00 00 00 01" --hex --crc -b 9600

# Remote-control GUI to open port / 遥控 GUI 打开串口
python serial_cli.py ctrl open COM6 -b 115200

# Remote-control GUI to send / 遥控 GUI 发送
python serial_cli.py ctrl send "Hello\r\n"
```

### Common Parameters / 常用参数

| Parameter | Default | Options / 可选值 |
|---|---|---|
| `-b / --baudrate` | `115200` | 300 ~ 921600 |
| `--bytesize` | `8` | 5 / 6 / 7 / 8 |
| `--stopbits` | `1` | 1 / 1.5 / 2 |
| `--parity` | `N` | N (none) / E (even) / O (odd) / M (mark) / S (space) |
| `--timeout` | `1.0` | any float / 任意浮点数 |
| `--hex` | off | flag, enable HEX mode |
| `--crc` | off | flag, append Modbus CRC-16 |

### Escape Characters / 转义字符

| Escape | Meaning |
|---|---|
| `\r\n` | CRLF (carriage return + line feed) |
| `\n` | LF (line feed) |
| `\r` | CR (carriage return) |
| `\t` | Tab |

## 🎯 Use Cases / 适用场景

| Device / 设备 | Typical Baud Rate / 常用波特率 |
|---|---|
| Arduino | 9600, 115200 |
| ESP32 / ESP8266 | 115200, 921600 |
| STM32 | 115200, 921600 |
| GPS Module / GPS 模块 | 9600 |
| HC-05 Bluetooth / 蓝牙 | 9600, 38400 |
| PLC | 9600, 19200 |
| USB-TTL (CH340/CP2102) | Any / 任意 |

Also suitable for: RS232, RS485, Modbus RTU, and any UART-based communication.
<br>
同时适用于：单片机调试、蓝牙透传、PLC 通信、GPS 模块测试等所有串口通信场景。

## 📦 Installation / 安装

```bash
# 1. Install dependencies / 安装依赖
pip install pyserial customtkinter

# 2. Clone or download the project / 克隆或下载项目
git clone https://github.com/<your-username>/serial-port-assistant.git
cd serial-port-assistant

# 3. Launch GUI / 启动 GUI
python scripts/serial_gui.py

# 4. Or use CLI / 或使用 CLI
python scripts/serial_cli.py list
```

## 🏗 Project Structure / 项目结构

```
serial-port-assistant/
├── scripts/
│   ├── serial_gui.py      # GUI application / 图形界面
│   ├── serial_cli.py      # CLI tool / 命令行工具
│   └── serial_server.py   # TCP server for ctrl commands / GUI 遥控服务
├── 启动GUI.bat             # Windows quick-launch / Windows 双击启动
├── SKILL.md               # Claude Code skill definition / 技能定义
├── AGENTS.md              # AI agent instructions / AI Agent 指令
└── README.md
```

## 🛠 Tech Stack / 技术栈

`Python 3.8+` · `pyserial` · `customtkinter` · Cross-platform (Windows / Linux / macOS)

## ⚠️ Notes / 注意事项

- The `scan` command sends test data to **all** serial ports — disconnect sensitive devices first.
  <br>
  `scan` 命令会向所有串口发送测试数据，请先断开重要设备连接。
- On serial port conflict, the tool returns a clear error message in Chinese.
  <br>
  串口被占用时会返回明确的中文错误提示。
- HEX mode accepts both `AABBCC` and `AA BB CC` formats.
  <br>
  HEX 模式支持带或不带空格两种格式。
- GUI supports encoding selection: UTF-8, GB2312, ASCII, Latin-1.
  <br>
  GUI 支持编码选择：UTF-8 / GB2312 / ASCII / Latin-1。

---

<p align="center">
  <sub>Made with ❤️ for embedded engineers and AI agents alike.</sub>
  <br>
  <sub>为嵌入式工程师和 AI Agent 而生。</sub>
</p>
