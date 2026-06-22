# Serial Port Assistant (串口助手) v14.0

> 通用串口调试工具 — Claude Code 技能版

## 触发条件

当用户提及以下内容时自动激活：
- 串口、COM 口、串口调试、串口助手、UART、RS232、RS485
- 查看可用串口、连接串口设备、发送/接收串口数据
- 调试单片机 (STM32/ESP32/Arduino/51/AVR)、PLC、GPS、蓝牙模块等

## 核心工具

| 工具 | 路径 | 用途 |
|------|------|------|
| CLI | `{SKILL_DIR}/scripts/serial_cli.py` | 命令行 JSON 输出，Agent 自动化用 |
| GUI | `{SKILL_DIR}/scripts/serial_gui.py` | 图形界面，人类交互用 |
| 批处理 | `{SKILL_DIR}/启动GUI.bat` | Windows 双击启动 GUI |

### 启动 GUI（三种方式）

```bash
# 1. 弹窗启动 (Agent 用)
start "" python "{SKILL_DIR}/scripts/serial_gui.py"

# 2. 直接启动
python "{SKILL_DIR}/scripts/serial_gui.py"

# 3. 双击启动
{DIR}\启动GUI.bat
```

### GUI v14.0 功能 — IDE 面板风格
- 🖥 现代 IDE 面板布局：左侧设置面板 + 可拖拽分隔条 + 右侧主区域
- 🌓 Dark/Light 主题一键切换
- 📊 HEX | ASCII 并排显示，← RX / → TX 方向箭头
- 📜 命令历史 (↑↓ 回溯)
- ⏱ 定时发送 (可设间隔毫秒)
- 🔢 Modbus CRC-16 自动追加
- 📤 导出日志 (.txt / .csv)
- 📝 CSV 实时日志
- ⚡ 快捷发送预设 (横向滚动，无数量限制)
- ⚙️ DTR / RTS 硬件流控 + 自动重连 (可折叠高级面板)
- 🔌 串口热插拔检测
- 🔍 正则过滤 + 标签筛选 (RX/TX/SYS/ERR)

## 命令速查

### list — 列出可用串口
```bash
python "{SKILL_DIR}/scripts/serial_cli.py" list
```

### info — 查看串口详情（含连通性测试）
```bash
python "{SKILL_DIR}/scripts/serial_cli.py" info COM3
```

### txrx — 发送并等待回复 ⭐ 最常用
```bash
# ASCII 模式
python "{SKILL_DIR}/scripts/serial_cli.py" txrx COM3 "AT\r\n" -b 115200 -w 2

# HEX 模式 (空格可选)
python "{SKILL_DIR}/scripts/serial_cli.py" txrx COM3 "01 03 00 00 00 01 84 0A" --hex -b 9600

# 完整参数
python "{SKILL_DIR}/scripts/serial_cli.py" txrx COM3 "data" -b 9600 --bytesize 8 --stopbits 1 --parity N -w 1
```

### send — 仅发送
```bash
python "{SKILL_DIR}/scripts/serial_cli.py" send COM3 "AT\r\n" -b 115200
python "{SKILL_DIR}/scripts/serial_cli.py" send COM3 "AA BB CC" --hex -b 9600
```

### read — 仅读取
```bash
python "{SKILL_DIR}/scripts/serial_cli.py" read COM3 -b 115200 --timeout 3
python "{SKILL_DIR}/scripts/serial_cli.py" read COM3 -b 115200 --once --timeout 5
```

### monitor — 持续监听
```bash
python "{SKILL_DIR}/scripts/serial_cli.py" monitor COM3 -b 115200 --timeout 30
```

### scan — 扫描所有串口检测响应
```bash
python "{SKILL_DIR}/scripts/serial_cli.py" scan
```

### interact — 交互式终端 ⭐ 实时双向通信

> **重要**: `interact` 需要真实终端 stdin，不能通过 Bash 直接运行。必须用新终端窗口启动！

**根据操作系统自动选择启动方式：**

```bash
# Windows — 弹出新 cmd 窗口
start "串口助手 COM3" cmd /k "python {SKILL_DIR}/scripts/serial_cli.py interact COM3 -b 115200"

# Windows HEX 模式
start "串口助手 COM3" cmd /k "python {SKILL_DIR}/scripts/serial_cli.py interact COM3 -b 115200 --hex"

# macOS
open -a Terminal -- python {SKILL_DIR}/scripts/serial_cli.py interact /dev/cu.usbserial -b 115200

# Linux
gnome-terminal -- python {SKILL_DIR}/scripts/serial_cli.py interact /dev/ttyUSB0 -b 115200
```

**当用户说「打开 COM3 交互模式」「连上串口」时：**
1. 先用 `list` 确认串口存在
2. 用 `start cmd /k` 弹出新终端窗口
3. 告知用户终端窗口已打开

进入交互模式后:
- 直接输入文本 → 发送到串口 (支持 `\n` `\r` `\t` 转义)
- `/hex` → 切换 ASCII/HEX 发送模式
- `/quit` 或 Ctrl+C → 退出
- 接收到的数据**实时显示** (带时间戳、HEX、ASCII)

> ⚠️ 在 Agent 自动化场景（非交互），推荐用 `txrx` + `monitor` 组合。

## 工作流程

1. **用户不知道用哪个串口** → 运行 `list`，展示端口表格
2. **验证串口是否可用** → 运行 `info <port>`
3. **发送指令并看回复** → 用 `txrx`（首选）
4. **只发不收** → 用 `send`
5. **只收不发** → 用 `read` 或 `monitor`
6. **不确定波特率** → 先用 115200 尝试，不行换 9600

## 输出展示规范

将 JSON 结果以友好格式呈现：
- HEX 和 ASCII 并排显示
- 不可打印字符用 `.` 表示
- 标注字节数和耗时

## 常用转义字符

| 转义 | 含义 |
|------|------|
| `\r\n` | 回车换行 (CRLF) |
| `\n` | 换行 |
| `\r` | 回车 |
| `\t` | 制表符 |

## 常用设备波特率

| 设备 | 常用波特率 |
|------|-----------|
| Arduino | 9600, 115200 |
| ESP32/ESP8266 | 115200, 921600 |
| STM32 | 115200, 921600 |
| GPS 模块 | 9600 |
| HC-05 蓝牙 | 9600, 38400 |
| PLC | 9600, 19200 |
| USB-TTL (CH340/CP2102) | 任意 |

## 注意事项

- 每次命令独立打开/关闭串口，无需手动管理连接
- 如果串口被占用，会返回明确的中文错误提示
- HEX 模式支持带或不带空格的格式
- `--crc` 标志自动追加 Modbus RTU CRC-16 校验码 (send/txrx 均支持)
- CLI 和 GUI 均可使用，GUI 支持编码选择 (UTF-8/GB2312/ASCII/Latin-1)
- Windows 串口名: COM1, COM3... | Linux: /dev/ttyUSB0 | macOS: /dev/cu.usbserial*
- `scan` 命令会向所有串口发送测试数据，请先断开重要设备连接
