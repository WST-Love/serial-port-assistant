#!/usr/bin/env python3
"""
Serial Port Assistant CLI  v2.0
================================
通用串口助手命令行工具 — 适配 Claude Code / OpenAI Codex / Cursor / 任何 AI Agent

设计原则:
  - 所有命令输出 JSON，方便 AI 解析
  - 无状态设计：每次命令独立打开/关闭串口
  - 跨平台：Windows/Linux/macOS
  - 自文档化：--help 即可了解全部功能

依赖: pip install pyserial
"""

import argparse
import json
import sys
import time
import threading
import struct
import socket
from datetime import datetime

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    print(json.dumps({"error": "pyserial 未安装，请运行: pip install pyserial"}))
    sys.exit(1)


# ═══════════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════════

def fmt_hex(data: bytes) -> str:
    return " ".join(f"{b:02X}" for b in data)


def fmt_ascii(data: bytes) -> str:
    return "".join(chr(b) if 32 <= b < 127 else "." for b in data)


def ts() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def unescape(s: str) -> str:
    """处理转义字符: \\n \\r \\t \\\\ \\0 \\xHH"""
    return s.encode("utf-8").decode("unicode_escape")


def parse_hex(s: str) -> bytes:
    """解析 HEX 字符串 (空格可选): 'AA BB CC' 或 'AABBCC'"""
    s = s.replace(" ", "").replace("\n", "").replace("\t", "")
    return bytes.fromhex(s)

def modbus_crc16(data: bytes) -> bytes:
    """Modbus RTU CRC-16 (低字节在前)"""
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return struct.pack("<H", crc)


# ═══════════════════════════════════════════════
# 串口操作
# ═══════════════════════════════════════════════

BYTESIZE_MAP  = {5: serial.FIVEBITS, 6: serial.SIXBITS, 7: serial.SEVENBITS, 8: serial.EIGHTBITS}
STOPBITS_MAP  = {1: serial.STOPBITS_ONE, 1.5: serial.STOPBITS_ONE_POINT_FIVE, 2: serial.STOPBITS_TWO}
PARITY_MAP    = {"N": serial.PARITY_NONE, "E": serial.PARITY_EVEN, "O": serial.PARITY_ODD,
                 "M": serial.PARITY_MARK, "S": serial.PARITY_SPACE}
PARITY_NAMES  = {"N": "无校验", "E": "偶校验", "O": "奇校验", "M": "标记", "S": "空格"}

BAUDRATES = [300, 1200, 2400, 4800, 9600, 14400, 19200, 38400,
             57600, 115200, 230400, 460800, 921600]


def open_port(args) -> serial.Serial:
    """打开串口，统一错误处理"""
    try:
        ser = serial.Serial()
        ser.port = args.port
        ser.baudrate = args.baudrate
        ser.bytesize = args.bytesize
        ser.stopbits = args.stopbits
        ser.parity = args.parity
        ser.timeout = args.timeout
        ser.open()
        return ser
    except serial.SerialException as e:
        msg = str(e)
        if "Access is denied" in msg or "Permission" in msg:
            die(f"串口 {args.port} 被占用，请关闭其他串口工具后重试")
        elif "does not exist" in msg or "FileNotFound" in str(e):
            die(f"串口 {args.port} 不存在，请用 'list' 命令查看可用串口")
        else:
            die(f"无法打开串口 {args.port}: {msg}")


def die(msg: str, code=1):
    print(json.dumps({"error": msg}, ensure_ascii=False))
    sys.exit(code)


# ═══════════════════════════════════════════════
# 子命令实现
# ═══════════════════════════════════════════════

def cmd_list(args):
    """列出所有可用串口"""
    ports = serial.tools.list_ports.comports()
    result = []
    for p in sorted(ports, key=lambda x: x.device):
        result.append({
            "device": p.device,
            "name": p.name or "",
            "description": p.description or "",
            "hwid": p.hwid or "",
            "manufacturer": p.manufacturer or "",
            "pid": f"0x{p.pid:04X}" if p.pid else None,
            "vid": f"0x{p.vid:04X}" if p.vid else None,
            "serial_number": p.serial_number or "",
            "location": p.location or "",
        })
    print(json.dumps({"ports": result, "count": len(result)}, ensure_ascii=False))


def cmd_info(args):
    """显示指定串口的详细信息（尝试打开测试）"""
    # 先查基本信息
    ports = serial.tools.list_ports.comports()
    info = None
    for p in ports:
        if p.device.upper() == args.port.upper():
            info = {
                "device": p.device,
                "description": p.description or "",
                "hwid": p.hwid or "",
                "manufacturer": p.manufacturer or "",
                "pid": f"0x{p.pid:04X}" if p.pid else None,
                "vid": f"0x{p.vid:04X}" if p.vid else None,
                "serial_number": p.serial_number or "",
            }
            break

    if info is None:
        die(f"未找到串口 {args.port}，请用 'list' 查看可用串口")

    # 尝试打开测试连通性
    try:
        ser = serial.Serial(args.port, timeout=0.5)
        info["can_open"] = True
        info["is_open"] = ser.is_open
        ser.close()
    except Exception as e:
        info["can_open"] = False
        info["open_error"] = str(e)

    # 测试常用波特率是否可打开
    baud_tests = {}
    for br in [9600, 115200, 921600]:
        try:
            s = serial.Serial(args.port, baudrate=br, timeout=0.2)
            baud_tests[str(br)] = "ok"
            s.close()
        except Exception:
            baud_tests[str(br)] = "failed"

    info["baudrate_tests"] = baud_tests
    print(json.dumps(info, ensure_ascii=False))


def cmd_send(args):
    """发送数据"""
    crc = None
    if args.hex:
        try:
            data = parse_hex(args.data)
        except ValueError as e:
            die(f"HEX 格式错误: {e}")
    else:
        data = unescape(args.data).encode("utf-8")

    ser = open_port(args)
    try:
        if args.crc:
            crc = modbus_crc16(data)
            data += crc
        n = ser.write(data)
        ser.flush()
        print(json.dumps({
            "status": "ok",
            "port": args.port,
            "baudrate": args.baudrate,
            "bytes_sent": n,
            "data_hex": fmt_hex(data),
            "data_ascii": fmt_ascii(data),
            "crc": fmt_hex(crc) if args.crc else None,
        }, ensure_ascii=False))
    finally:
        ser.close()


def cmd_read(args):
    """读取数据"""
    ser = open_port(args)
    try:
        deadline = time.time() + args.timeout
        all_data = bytearray()
        chunks = 0
        while time.time() < deadline:
            remaining = deadline - time.time()
            ser.timeout = max(0.01, min(remaining, 0.5))
            chunk = ser.read(ser.in_waiting or 1)
            if chunk:
                all_data.extend(chunk)
                chunks += 1
            if args.once and all_data:
                break

        if all_data:
            raw = bytes(all_data)
            result = {
                "status": "ok",
                "port": args.port,
                "baudrate": args.baudrate,
                "bytes_read": len(raw),
                "chunks": chunks,
                "data_hex": fmt_hex(raw),
                "data_ascii": fmt_ascii(raw),
            }
            # 如果指定了 --raw，只输出原始字节
            if args.raw:
                sys.stdout.buffer.write(raw)
                sys.stdout.buffer.flush()
                return
        else:
            result = {
                "status": "timeout",
                "port": args.port,
                "bytes_read": 0,
                "message": f"在 {args.timeout}s 内未收到数据",
            }
        print(json.dumps(result, ensure_ascii=False))
    finally:
        ser.close()


def cmd_monitor(args):
    """持续监听"""
    ser = open_port(args)
    total_bytes = 0
    try:
        deadline = time.time() + args.timeout
        ser.timeout = 0.1
        while time.time() < deadline:
            if ser.in_waiting:
                data = ser.read(ser.in_waiting)
                total_bytes += len(data)
                # 逐行输出 NDJSON，方便 AI 实时解析
                if args.raw:
                    sys.stdout.buffer.write(data)
                    sys.stdout.buffer.flush()
                else:
                    print(json.dumps({
                        "timestamp": ts(),
                        "bytes": len(data),
                        "hex": fmt_hex(data),
                        "ascii": fmt_ascii(data),
                    }, ensure_ascii=False), flush=True)
            else:
                time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        if not args.raw:
            print(json.dumps({"status": "done", "total_bytes": total_bytes}, ensure_ascii=False))
        ser.close()


def cmd_txrx(args):
    """发送后等待回复（最常用命令）"""
    if args.hex:
        try:
            send_data = parse_hex(args.data)
        except ValueError as e:
            die(f"HEX 格式错误: {e}")
    else:
        send_data = unescape(args.data).encode("utf-8")

    ser = open_port(args)
    try:
        if args.crc:
            crc = modbus_crc16(send_data)
            send_data += crc
        ser.write(send_data)
        ser.flush()

        # 等待回复
        deadline = time.time() + args.wait
        recv_data = bytearray()
        while time.time() < deadline:
            remaining = deadline - time.time()
            ser.timeout = max(0.01, min(remaining, 0.5))
            chunk = ser.read(ser.in_waiting or 1)
            if chunk:
                recv_data.extend(chunk)

        recv = bytes(recv_data)
        result = {
            "status": "ok" if recv else "no_reply",
            "port": args.port,
            "baudrate": args.baudrate,
            "tx": {
                "bytes": len(send_data),
                "hex": fmt_hex(send_data),
                "ascii": fmt_ascii(send_data),
            },
            "rx": {
                "bytes": len(recv),
                "hex": fmt_hex(recv),
                "ascii": fmt_ascii(recv),
            },
        }
        print(json.dumps(result, ensure_ascii=False))
    finally:
        ser.close()


def cmd_scan(args):
    """扫描所有串口，测试哪些有设备响应"""
    ports = serial.tools.list_ports.comports()
    results = []
    for p in ports:
        entry = {"device": p.device, "description": p.description or "", "responsive": False}
        for br in [9600, 115200]:
            try:
                ser = serial.Serial(p.device, baudrate=br, timeout=0.3)
                # 发送简单的换行，看是否有回复
                ser.write(b"\r\n")
                time.sleep(0.3)
                if ser.in_waiting:
                    data = ser.read(ser.in_waiting)
                    entry["responsive"] = True
                    entry["baudrate"] = br
                    entry["response_hex"] = fmt_hex(data)
                    entry["response_ascii"] = fmt_ascii(data)
                    ser.close()
                    break
                ser.close()
            except Exception:
                pass
        results.append(entry)

    print(json.dumps({"scan_results": results, "count": len(results)}, ensure_ascii=False))


def cmd_interact(args):
    """交互式串口终端 — 实时查看收发的数据"""
    ser = open_port(args)
    print(f"\n{'='*60}")
    print(f"  串口交互模式 — {args.port} @ {args.baudrate}bps {PARITY_NAMES[args.parity_letter]}")
    print(f"  直接输入发送 | Ctrl+C 退出 | /hex 切换 | /help 帮助")
    print(f"  转义: \\\\n=\\n \\\\r=\\r \\\\t=\\t")
    print(f"{'='*60}\n", flush=True)

    running = threading.Event()
    running.set()
    hex_mode = args.hex
    print_lock = threading.Lock()

    def reader():
        while running.is_set():
            try:
                n = ser.in_waiting
                if n:
                    data = ser.read(n)
                    with print_lock:
                        sys.stdout.write(f"\r\033[K[{ts()}] \033[36m← RX\033[0m {fmt_hex(data)}  |  {fmt_ascii(data)}\n")
                        sys.stdout.flush()
                else:
                    time.sleep(0.05)
            except Exception:
                break

    t = threading.Thread(target=reader, daemon=True)
    t.start()

    def safe_input():
        """跨平台非阻塞 input 包装"""
        if hex_mode:
            sys.stdout.write("\033[33mHEX>\033[0m ")
        else:
            sys.stdout.write("\033[32m>\033[0m ")
        sys.stdout.flush()
        return input()

    try:
        while True:
            try:
                line = safe_input()
            except EOFError:
                break

            line = line.strip()
            if not line:
                continue
            # 命令
            if line == "/hex":
                hex_mode = not hex_mode
                with print_lock:
                    print(f"[系统] HEX 发送模式: {'开 🔢' if hex_mode else '关 📝'}")
                continue
            if line in ("/quit", "/exit", "/q"):
                break
            if line == "/help":
                with print_lock:
                    print("""
  ╔══════════════════════════════════════╗
  ║  串口交互模式 — 命令帮助             ║
  ╠══════════════════════════════════════╣
  ║  /hex    切换 HEX/ASCII 发送模式    ║
  ║  /quit   退出交互                   ║
  ║  /help   帮助                       ║
  ║  直接输入 发送到串口 (支持转义)     ║
  ║  HEX模式: 输入如 41 54 0D 0A       ║
  ╚══════════════════════════════════════╝""")
                continue

            # 发送
            if hex_mode:
                try:
                    data = parse_hex(line)
                except ValueError:
                    with print_lock:
                        print(f"[错误] HEX 格式无效: {line}")
                    continue
            else:
                try:
                    data = unescape(line).encode("utf-8")
                except Exception as e:
                    with print_lock:
                        print(f"[错误] 编码失败: {e}")
                    continue

            ser.write(data)
            ser.flush()
            with print_lock:
                sys.stdout.write(f"\r\033[K[{ts()}] \033[33m→ TX\033[0m {fmt_hex(data)}  |  {fmt_ascii(data)}\n")
                sys.stdout.flush()
    except KeyboardInterrupt:
        pass
    finally:
        running.clear()
        t.join(timeout=1)
        ser.close()
        print(f"\n串口 {args.port} 已关闭。再见！")


# ═══════════════════════════════════════════════
# CLI 参数定义
# ═══════════════════════════════════════════════

def add_port_args(p):
    """为子命令添加标准串口参数"""
    p.add_argument("port", help="串口名 (COM3, /dev/ttyUSB0, /dev/cu.usbserial)")
    p.add_argument("-b", "--baudrate", type=int, default=115200, choices=BAUDRATES,
                   help="波特率 (默认 115200)")
    p.add_argument("--bytesize", type=int, default=8, choices=[5,6,7,8],
                   help="数据位 5/6/7/8 (默认 8)")
    p.add_argument("--stopbits", type=float, default=1, choices=[1, 1.5, 2],
                   help="停止位 1/1.5/2 (默认 1)")
    p.add_argument("--parity", type=str, default="N", choices=["N","E","O","M","S"],
                   help="校验位 N(无)/E(偶)/O(奇)/M(标记)/S(空格) (默认 N)")
    p.add_argument("--timeout", type=float, default=1.0,
                   help="操作超时秒数")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Serial Port Assistant CLI — 通用串口调试命令行工具",
        epilog="示例: serial_cli.py list  |  serial_cli.py txrx COM3 'AT\\r\\n' -b 115200"
    )
    parser.add_argument("-S", "--server", metavar="HOST:PORT", default=None,
                        help=f"连接后台服务 (默认 {DEFAULT_SERVER})")
    sub = parser.add_subparsers(dest="command", required=True,
                                title="子命令", metavar="<命令>")

    # ---- list ----
    sub.add_parser("list", help="列出所有可用串口")

    # ---- info ----
    p_info = sub.add_parser("info", help="查看指定串口的详细信息")
    p_info.add_argument("port", help="串口名")

    # ---- scan ----
    sub.add_parser("scan", help="扫描所有串口，检测哪些有设备响应 (谨慎使用)")

    # ---- interact (交互终端) ----
    p_int = sub.add_parser("interact", help="交互式串口终端 [实时双向通信]")
    add_port_args(p_int)
    p_int.add_argument("--hex", action="store_true", help="默认使用 HEX 发送模式")

    # ---- ctrl (GUI 遥控) ----
    p_ctrl = sub.add_parser("ctrl", help="遥控 GUI 串口助手 [CLI↔GUI 双向同步]")
    ctrl_sub = p_ctrl.add_subparsers(dest="ctrl_action", required=True, title="遥控动作")

    p_ctrl_open = ctrl_sub.add_parser("open", help="驱动 GUI 打开串口")
    p_ctrl_open.add_argument("port", help="串口名 (COM6)")
    p_ctrl_open.add_argument("-b", "--baud", type=int, default=115200, help="波特率 (默认 115200)")

    ctrl_sub.add_parser("close", help="驱动 GUI 关闭串口")

    p_ctrl_send = ctrl_sub.add_parser("send", help="驱动 GUI 发送数据")
    p_ctrl_send.add_argument("data", help="发送内容 (支持 \\n \\r \\t)")
    p_ctrl_send.add_argument("--hex", action="store_true", help="数据为 HEX")
    p_ctrl_send.add_argument("--crc", action="store_true", help="追加 Modbus CRC-16")

    ctrl_sub.add_parser("status", help="获取 GUI 当前状态")
    ctrl_sub.add_parser("readlog", help="读取 GUI 最近日志")
    ctrl_sub.add_parser("list", help="通过 GUI 列出可用串口")

    p_ctrl_info = ctrl_sub.add_parser("info", help="通过 GUI 查看串口详情")
    p_ctrl_info.add_argument("port", help="串口名")

    # ---- open (服务端模式 - 持久打开串口) ----
    p_open = sub.add_parser("open", help="[服务端] 打开串口 (持久连接)")
    add_port_args(p_open)

    # ---- close (服务端模式 - 关闭串口) ----
    sub.add_parser("close", help="[服务端] 关闭串口")

    # ---- status (服务端模式 - 查看状态) ----
    sub.add_parser("status", help="[服务端] 查看后台服务状态")

    # ---- send ----
    p_send = sub.add_parser("send", help="发送数据到串口")
    add_port_args(p_send)
    p_send.add_argument("data", help="要发送的数据 (支持 \\n \\r \\t 转义)")
    p_send.add_argument("--hex", action="store_true", help="数据为 HEX 格式")
    p_send.add_argument("--crc", action="store_true", help="自动追加 Modbus CRC-16")

    # ---- read ----
    p_read = sub.add_parser("read", help="从串口读取数据")
    add_port_args(p_read)
    p_read.add_argument("--once", action="store_true", help="收到一次数据后立即返回")
    p_read.add_argument("--raw", action="store_true", help="直接输出原始字节 (不包装 JSON)")

    # ---- monitor ----
    p_mon = sub.add_parser("monitor", help="持续监听串口数据 (NDJSON 输出)")
    add_port_args(p_mon)
    p_mon.add_argument("--raw", action="store_true", help="直接输出原始字节")

    # ---- txrx (最常用) ----
    p_txrx = sub.add_parser("txrx", help="发送数据并等待回复 [最常用]")
    add_port_args(p_txrx)
    p_txrx.add_argument("data", help="要发送的数据")
    p_txrx.add_argument("--hex", action="store_true", help="数据为 HEX 格式")
    p_txrx.add_argument("--crc", action="store_true", help="自动追加 Modbus CRC-16")
    p_txrx.add_argument("-w", "--wait", type=float, default=1.0,
                        help="等待回复秒数 (默认 1)")

    return parser


# ═══════════════════════════════════════════════
# TCP 客户端 (连接后台服务)
# ═══════════════════════════════════════════════

DEFAULT_SERVER = "127.0.0.1:19877"  # GUI 遥控端口


class SerialClient:
    """连接串口后台服务的 TCP 客户端"""

    def __init__(self, host="127.0.0.1", port=19876):
        self.host = host
        self.port = port
        self.sock = None
        self._id_counter = 0

    def connect(self):
        """连接服务器"""
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(5)
        self.sock.connect((self.host, self.port))

    def disconnect(self):
        if self.sock:
            try: self.sock.close()
            except: pass
            self.sock = None

    def _next_id(self):
        rid = str(self._id_counter)
        self._id_counter += 1
        return rid

    def _request(self, cmd_data):
        """发送命令并等待匹配 id 的响应"""
        rid = self._next_id()
        cmd_data["id"] = rid
        self.sock.sendall((json.dumps(cmd_data, ensure_ascii=False) + "\n").encode("utf-8"))
        buf = b""
        self.sock.settimeout(10)
        while True:
            try:
                data = self.sock.recv(65536)
            except socket.timeout:
                return {"status": "error", "message": "服务器响应超时"}
            if not data:
                return {"status": "error", "message": "连接断开"}
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if line.strip():
                    try:
                        msg = json.loads(line)
                        if msg.get("id") == rid:
                            return msg
                    except:
                        pass
            # 防止无限增长
            if len(buf) > 1024 * 1024:
                return {"status": "error", "message": "响应缓冲区溢出"}

    def _recv_events(self, timeout_sec, handler):
        """接收事件流，每收到一行调用 handler(msg)"""
        buf = b""
        deadline = time.time() + timeout_sec
        self.sock.settimeout(0.1)
        while time.time() < deadline:
            try:
                chunk = self.sock.recv(65536)
                if chunk:
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        if line.strip():
                            try:
                                msg = json.loads(line)
                                handler(msg)
                            except:
                                pass
                else:
                    break
            except socket.timeout:
                continue
            except Exception:
                break

    # ── 高层 API ──
    def list_ports(self):
        return self._request({"cmd": "list"})

    def info(self, port):
        return self._request({"cmd": "info", "port": port})

    def open_port(self, port, baudrate=115200, bytesize=8, stopbits=1, parity="N",
                  dtr=False, rts=False):
        return self._request({
            "cmd": "open", "port": port,
            "baudrate": baudrate, "bytesize": bytesize,
            "stopbits": stopbits, "parity": parity,
            "dtr": dtr, "rts": rts,
        })

    def close_port(self):
        return self._request({"cmd": "close"})

    def send(self, data, hex_mode=False, crc=False, encoding="utf-8"):
        req = {"cmd": "send", "data": data, "hex": hex_mode, "crc": crc}
        if not hex_mode:
            req["encoding"] = encoding
        return self._request(req)

    def status(self):
        return self._request({"cmd": "status"})

    def scan(self):
        return self._request({"cmd": "scan"})

    def monitor(self, timeout_sec=30, raw=False):
        """持续监听 - 打印 NDJSON 事件流"""
        # 先获取当前状态
        status = self.status()
        print(json.dumps({"server_status": status}, ensure_ascii=False), flush=True)

        def handler(msg):
            if raw:
                if msg.get("type") == "event" and msg.get("event") == "rx":
                    data = bytes.fromhex(msg["hex"].replace(" ", ""))
                    sys.stdout.buffer.write(data)
                    sys.stdout.buffer.flush()
                return
            print(json.dumps(msg, ensure_ascii=False), flush=True)

        self._recv_events(timeout_sec, handler)
        if not raw:
            print(json.dumps({"status": "done"}, ensure_ascii=False))

    def txrx(self, data, hex_mode=False, wait=1.0, crc=False, encoding="utf-8"):
        """发送并等待回复"""
        send_result = self.send(data, hex_mode=hex_mode, crc=crc, encoding=encoding)

        # 收集 RX 事件
        rx_data = bytearray()

        def handler(msg):
            nonlocal rx_data
            if msg.get("type") == "event" and msg.get("event") == "rx":
                rx_data.extend(bytes.fromhex(msg["hex"].replace(" ", "")))

        self._recv_events(wait, handler)

        recv = bytes(rx_data)
        result = {
            "status": "ok" if recv else "no_reply",
            "tx": {
                "bytes": send_result.get("bytes_sent", 0),
                "hex": send_result.get("data_hex", ""),
                "ascii": send_result.get("data_ascii", ""),
            },
            "rx": {
                "bytes": len(recv),
                "hex": " ".join(f"{b:02X}" for b in recv) if recv else "",
                "ascii": "".join(chr(b) if 32 <= b < 127 else "." for b in recv) if recv else "",
            },
        }
        return result


# ═══════════════════════════════════════════════
# ctrl — 遥控 GUI
# ═══════════════════════════════════════════════

def cmd_ctrl(args):
    """遥控 GUI — 连接 GUI 的 19877 端口执行操作 (CLI↔GUI 双向同步)"""
    client = SerialClient("127.0.0.1", 19877)
    try:
        client.connect()
    except Exception as e:
        die(f"无法连接 GUI (127.0.0.1:19877)，请先启动串口助手 GUI: {e}")

    try:
        action = args.ctrl_action
        if action == "list":
            print(json.dumps(client._request({"cmd": "list"}), ensure_ascii=False))
        elif action == "info":
            print(json.dumps(client._request({"cmd": "info", "port": args.port}), ensure_ascii=False))
        elif action == "open":
            print(json.dumps(client._request({
                "cmd": "open", "port": args.port, "baud": args.baud
            }), ensure_ascii=False))
        elif action == "close":
            print(json.dumps(client._request({"cmd": "close"}), ensure_ascii=False))
        elif action == "send":
            print(json.dumps(client._request({
                "cmd": "send", "data": args.data,
                "hex": getattr(args, "hex", False),
                "crc": getattr(args, "crc", False),
            }), ensure_ascii=False))
        elif action == "status":
            print(json.dumps(client._request({"cmd": "status"}), ensure_ascii=False))
        elif action == "readlog":
            print(json.dumps(client._request({"cmd": "readlog", "lines": 50}), ensure_ascii=False))
    finally:
        client.disconnect()


# ═══════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════

def main():
    parser = build_parser()
    args = parser.parse_args()

    # 如果指定了 --server，使用客户端模式
    if args.server:
        server_spec = args.server
        if ":" in server_spec:
            host, port = server_spec.rsplit(":", 1)
            try: port = int(port)
            except: port = 19877
        else:
            host, port = server_spec, 19877

        client = SerialClient(host, port)
        try:
            client.connect()
        except Exception as e:
            print(json.dumps({"error": f"无法连接后台服务 {host}:{port}: {e}"}, ensure_ascii=False))
            sys.exit(1)

        cmd = args.command
        try:
            if cmd == "list":
                print(json.dumps(client.list_ports(), ensure_ascii=False))
            elif cmd == "info":
                port = getattr(args, "port", "")
                print(json.dumps(client.info(port), ensure_ascii=False))
            elif cmd == "scan":
                print(json.dumps(client.scan(), ensure_ascii=False))
            elif cmd == "status":
                print(json.dumps(client.status(), ensure_ascii=False))
            elif cmd == "open":
                port = getattr(args, "port", "")
                b = getattr(args, "baudrate", 115200)
                z = getattr(args, "bytesize", 8)
                s = getattr(args, "stopbits", 1)
                p = getattr(args, "parity", "N")
                print(json.dumps(client.open_port(port, b, z, s, p), ensure_ascii=False))
            elif cmd == "close":
                print(json.dumps(client.close_port(), ensure_ascii=False))
            elif cmd == "send":
                data = getattr(args, "data", "")
                hx = getattr(args, "hex", False)
                cr = getattr(args, "crc", False)
                print(json.dumps(client.send(data, hex_mode=hx, crc=cr), ensure_ascii=False))
            elif cmd == "monitor":
                raw = getattr(args, "raw", False)
                timeout_sec = getattr(args, "timeout", 30)
                client.monitor(timeout_sec=timeout_sec, raw=raw)
            elif cmd == "txrx":
                data = getattr(args, "data", "")
                hx = getattr(args, "hex", False)
                cr = getattr(args, "crc", False)
                w = getattr(args, "wait", 1.0)
                print(json.dumps(client.txrx(data, hex_mode=hx, wait=w, crc=cr), ensure_ascii=False))
            elif cmd == "read":
                # read in server mode: just monitor once
                timeout_sec = getattr(args, "timeout", 3)
                client.monitor(timeout_sec=timeout_sec)
            elif cmd == "interact":
                print(json.dumps({
                    "error": "interact 模式不支持 --server，请直接用终端连接后台服务，或使用 monitor 命令"
                }, ensure_ascii=False))
                sys.exit(1)
        finally:
            client.disconnect()
        return

    # ── 原有本地模式 ──
    cmd = args.command
    if cmd in ("send", "read", "monitor", "txrx", "interact"):
        args.parity_letter = args.parity
        args.bytesize = BYTESIZE_MAP[args.bytesize]
        args.stopbits = STOPBITS_MAP[args.stopbits]
        args.parity = PARITY_MAP[args.parity]

    commands = {
        "list":      cmd_list,
        "info":      cmd_info,
        "scan":      cmd_scan,
        "send":      cmd_send,
        "read":      cmd_read,
        "monitor":   cmd_monitor,
        "txrx":      cmd_txrx,
        "interact":  cmd_interact,
        "ctrl":      cmd_ctrl,
        "open":      lambda a: die("'open' 命令需要后台服务，请加 -S 或使用 'ctrl open'", 1),
        "close":     lambda a: die("'close' 命令需要后台服务，请加 -S 或使用 'ctrl close'", 1),
        "status":    lambda a: die("'status' 命令需要后台服务，请加 -S 或使用 'ctrl status'", 1),
    }
    commands[cmd](args)


if __name__ == "__main__":
    main()
