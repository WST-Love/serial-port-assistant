#!/usr/bin/env python3
"""
Serial Port Server v1.0 — 串口后台服务
═══════════════════════════════════════
统一管理串口连接，TCP 多客户端支持。
CLI 和 GUI 都作为客户端连接，状态实时同步。

协议: JSON-line over TCP (localhost:19876)
  请求: {"id":"1","cmd":"open","port":"COM6","baudrate":115200}
  响应: {"id":"1","type":"response","status":"ok"}
  事件: {"type":"event","event":"rx","hex":"...","ascii":"..."}

启动: python serial_server.py [--port 19876]
"""

import socket
import threading
import json
import time
import struct
import sys
import os
from datetime import datetime

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    print("pip install pyserial")
    sys.exit(1)

# ═══ 协议常量 ═══
DEFAULT_PORT = 19876
BUFSIZ = 65536

# ═══ 工具函数 ═══
def fmt_hex(data: bytes) -> str:
    return " ".join(f"{b:02X}" for b in data)

def fmt_ascii(data: bytes) -> str:
    return "".join(chr(b) if 32 <= b < 127 else "." for b in data)

def ts() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]

def crc16(data: bytes) -> bytes:
    c = 0xFFFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return struct.pack("<H", c)

PARITY_MAP = {"N": serial.PARITY_NONE, "E": serial.PARITY_EVEN,
              "O": serial.PARITY_ODD, "M": serial.PARITY_MARK, "S": serial.PARITY_SPACE}

# ═══ 串口服务 ═══
class SerialServer:
    def __init__(self, host="127.0.0.1", port=DEFAULT_PORT):
        self.host = host
        self.port = port
        self.ser = None          # pyserial 实例
        self.clients = []        # 已连接的 TCP socket
        self.clients_lock = threading.Lock()
        self.running = False
        self.server_socket = None
        self.reader_active = False
        self._reader_lock = threading.Lock()

        # 统计
        self.rx_total = 0
        self.tx_total = 0
        self.err_total = 0
        self.conn_time = None

    # ── 启动 / 停止 ──
    def start(self):
        self.running = True
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(10)
        self.server_socket.settimeout(1.0)
        threading.Thread(target=self._accept_loop, daemon=True).start()
        print(f"[服务] 串口服务已启动 → {self.host}:{self.port}")

    def stop(self):
        self.running = False
        self._close_serial()
        # 断开所有客户端
        with self.clients_lock:
            for c in self.clients:
                try: c.close()
                except: pass
            self.clients.clear()
        if self.server_socket:
            try: self.server_socket.close()
            except: pass
        print("[服务] 已停止")

    # ── 连接管理 ──
    def _accept_loop(self):
        while self.running:
            try:
                client, addr = self.server_socket.accept()
                print(f"[服务] 客户端连接: {addr}")
                threading.Thread(target=self._handle_client, args=(client, addr), daemon=True).start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"[服务] accept 错误: {e}")
                break

    def _handle_client(self, client, addr):
        with self.clients_lock:
            self.clients.append(client)
        try:
            # 发送当前状态 (作为事件, 让 GUI 等客户端更新 UI)
            self._send_status_event(client)
            buf = b""
            while self.running:
                try:
                    data = client.recv(BUFSIZ)
                except:
                    break
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if line.strip():
                        self._process_command(client, line.decode("utf-8", errors="replace"))
        except Exception as e:
            pass
        finally:
            with self.clients_lock:
                if client in self.clients:
                    self.clients.remove(client)
            try: client.close()
            except: pass
            print(f"[服务] 客户端断开: {addr}")

    def _process_command(self, client, line):
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            self._send(client, {"type": "error", "message": "无效 JSON"})
            return

        cmd = req.get("cmd", "")
        rid = req.get("id", "")

        try:
            if cmd == "ping":
                self._send(client, {"id": rid, "type": "response", "status": "ok", "pong": True})

            elif cmd == "list":
                self._cmd_list(client, rid)

            elif cmd == "info":
                self._cmd_info(client, rid, req)

            elif cmd == "open":
                self._cmd_open(client, rid, req)

            elif cmd == "close":
                self._cmd_close(client, rid)

            elif cmd == "send":
                self._cmd_send(client, rid, req)

            elif cmd == "status":
                self._send_status(client, rid)

            elif cmd == "set_dtr":
                if self.ser and self.ser.is_open:
                    self.ser.dtr = req.get("value", False)
                self._send(client, {"id": rid, "type": "response", "status": "ok"})

            elif cmd == "set_rts":
                if self.ser and self.ser.is_open:
                    self.ser.rts = req.get("value", False)
                self._send(client, {"id": rid, "type": "response", "status": "ok"})

            elif cmd == "scan":
                self._cmd_scan(client, rid)

            else:
                self._send(client, {"id": rid, "type": "response", "status": "error",
                                    "message": f"未知命令: {cmd}"})
        except Exception as e:
            self._send(client, {"id": rid, "type": "response", "status": "error",
                                "message": str(e)})

    # ── 命令实现 ──
    def _cmd_list(self, client, rid):
        ports = []
        for p in serial.tools.list_ports.comports():
            ports.append({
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
        self._send(client, {"id": rid, "type": "response", "status": "ok",
                            "ports": ports, "count": len(ports)})

    def _cmd_info(self, client, rid, req):
        port_name = req.get("port", "")
        info = None
        for p in serial.tools.list_ports.comports():
            if p.device.upper() == port_name.upper():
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
            self._send(client, {"id": rid, "type": "response", "status": "error",
                                "message": f"未找到串口 {port_name}"})
            return
        # 测试打开
        try:
            s = serial.Serial(port_name, timeout=0.5)
            info["can_open"] = True
            info["is_open"] = s.is_open
            s.close()
        except Exception as e:
            info["can_open"] = False
            info["open_error"] = str(e)
        self._send(client, {"id": rid, "type": "response", "status": "ok", **info})

    def _cmd_open(self, client, rid, req):
        port = req.get("port", "")
        if not port:
            self._send(client, {"id": rid, "type": "response", "status": "error",
                                "message": "未指定串口"})
            return

        # 如果已打开其他串口，先关闭
        if self.ser and self.ser.is_open:
            self._close_serial()

        try:
            self.ser = serial.Serial(
                port=port,
                baudrate=req.get("baudrate", 115200),
                bytesize=req.get("bytesize", 8),
                stopbits=req.get("stopbits", 1),
                parity=PARITY_MAP.get(req.get("parity", "N"), serial.PARITY_NONE),
                timeout=0.1,
            )
            self.ser.dtr = req.get("dtr", False)
            self.ser.rts = req.get("rts", False)
            self.conn_time = datetime.now()
            self.rx_total = 0
            self.tx_total = 0
            self.err_total = 0

            # 启动读取线程
            self.reader_active = True
            threading.Thread(target=self._reader_loop, daemon=True).start()

            # ⚠️ 先发响应再广播 — 防止广播阻塞导致客户端超时
            self._send(client, {"id": rid, "type": "response", "status": "ok",
                                "port": port, "baudrate": self.ser.baudrate})
            self._broadcast_event("status", {
                "connected": True,
                "port": port,
                "baudrate": self.ser.baudrate,
                "bytesize": self.ser.bytesize,
                "stopbits": self.ser.stopbits,
                "parity": req.get("parity", "N"),
            })
            print(f"[服务] 串口已打开: {port} @ {self.ser.baudrate}bps")
        except Exception as e:
            self.ser = None
            self._send(client, {"id": rid, "type": "response", "status": "error",
                                "message": str(e)})

    def _cmd_close(self, client, rid):
        self._close_serial()
        self._broadcast_event("status", {"connected": False})
        self._send(client, {"id": rid, "type": "response", "status": "ok"})

    def _cmd_send(self, client, rid, req):
        if not self.ser or not self.ser.is_open:
            self._send(client, {"id": rid, "type": "response", "status": "error",
                                "message": "串口未打开"})
            return

        try:
            if req.get("hex"):
                data = bytes.fromhex(req["data"].replace(" ", ""))
            else:
                encoding = req.get("encoding", "utf-8")
                data = req["data"].encode(encoding, errors="replace")

            if req.get("crc"):
                data += crc16(data)

            n = self.ser.write(data)
            self.ser.flush()
            self.tx_total += n

            self._broadcast_event("tx", {
                "timestamp": ts(),
                "bytes": n,
                "hex": fmt_hex(data),
                "ascii": fmt_ascii(data),
            })

            self._send(client, {
                "id": rid, "type": "response", "status": "ok",
                "bytes_sent": n,
                "data_hex": fmt_hex(data),
                "data_ascii": fmt_ascii(data),
            })
        except Exception as e:
            self._send(client, {"id": rid, "type": "response", "status": "error",
                                "message": str(e)})

    def _cmd_scan(self, client, rid):
        """扫描所有串口，检测响应"""
        results = []
        for p in serial.tools.list_ports.comports():
            entry = {"device": p.device, "description": p.description or "", "responsive": False}
            for br in [9600, 115200]:
                try:
                    s = serial.Serial(p.device, baudrate=br, timeout=0.3)
                    s.write(b"\r\n")
                    time.sleep(0.3)
                    if s.in_waiting:
                        data = s.read(s.in_waiting)
                        entry["responsive"] = True
                        entry["baudrate"] = br
                        entry["response_hex"] = fmt_hex(data)
                        entry["response_ascii"] = fmt_ascii(data)
                        s.close()
                        break
                    s.close()
                except:
                    pass
            results.append(entry)
        self._send(client, {"id": rid, "type": "response", "status": "ok",
                            "scan_results": results, "count": len(results)})

    # ── 串口读取线程 ──
    def _reader_loop(self):
        """持续从串口读取数据，广播给所有客户端"""
        while self.running and self.reader_active and self.ser and self.ser.is_open:
            try:
                if self.ser.in_waiting:
                    data = self.ser.read(self.ser.in_waiting)
                    self.rx_total += len(data)
                    self._broadcast_event("rx", {
                        "timestamp": ts(),
                        "bytes": len(data),
                        "hex": fmt_hex(data),
                        "ascii": fmt_ascii(data),
                    })
            except (serial.SerialException, OSError):
                # 串口异常断开
                self._broadcast_event("error", {
                    "message": "串口连接中断",
                })
                break
            except Exception:
                break
            time.sleep(0.03)

        # 串口断开
        was_connected = self.ser and self.ser.is_open
        self._close_serial()
        if was_connected:
            self._broadcast_event("status", {"connected": False})
            print("[服务] 串口已断开")

    def _close_serial(self):
        self.reader_active = False
        if self.ser:
            try: self.ser.close()
            except: pass
            self.ser = None
        self.conn_time = None

    # ── 网络发送 ──
    def _send(self, client, data):
        """发送 JSON 响应到单个客户端"""
        try:
            msg = json.dumps(data, ensure_ascii=False) + "\n"
            client.sendall(msg.encode("utf-8"))
        except:
            pass

    def _send_status(self, client, rid=""):
        """发送当前串口状态"""
        if self.ser and self.ser.is_open:
            self._send(client, {
                "id": rid, "type": "response", "status": "ok",
                "connected": True,
                "port": self.ser.port,
                "baudrate": self.ser.baudrate,
                "bytesize": self.ser.bytesize,
                "stopbits": self.ser.stopbits,
                "parity": self.ser.parity,
                "dtr": self.ser.dtr,
                "rts": self.ser.rts,
                "rx_total": self.rx_total,
                "tx_total": self.tx_total,
                "err_total": self.err_total,
            })
        else:
            self._send(client, {
                "id": rid, "type": "response", "status": "ok",
                "connected": False,
            })

    def _send_status_event(self, client):
        """向单个客户端发送初始状态事件 (GUI 用来初始化 UI)"""
        if self.ser and self.ser.is_open:
            self._send(client, {
                "type": "event", "event": "status",
                "connected": True,
                "port": self.ser.port,
                "baudrate": self.ser.baudrate,
                "bytesize": self.ser.bytesize,
                "stopbits": self.ser.stopbits,
                "parity": self.ser.parity,
                "dtr": self.ser.dtr,
                "rts": self.ser.rts,
            })
        else:
            self._send(client, {
                "type": "event", "event": "status",
                "connected": False,
            })

    def _broadcast_event(self, event_type, data):
        """向所有客户端广播事件 (非阻塞, 1秒超时)"""
        msg = json.dumps({
            "type": "event",
            "event": event_type,
            **data
        }, ensure_ascii=False) + "\n"
        msg_bytes = msg.encode("utf-8")

        with self.clients_lock:
            dead = []
            for c in self.clients:
                try:
                    c.settimeout(1.0)
                    c.sendall(msg_bytes)
                except:
                    dead.append(c)
            for c in dead:
                self.clients.remove(c)

    # ── 状态查询 ──
    @property
    def is_connected(self):
        return self.ser is not None and self.ser.is_open


# ═══ CLI 入口 (独立运行) ═══
def main():
    import argparse
    parser = argparse.ArgumentParser(description="Serial Port Server — 串口后台服务")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址 (默认 127.0.0.1)")
    parser.add_argument("-p", "--port", type=int, default=DEFAULT_PORT, help=f"监听端口 (默认 {DEFAULT_PORT})")
    args = parser.parse_args()

    server = SerialServer(host=args.host, port=args.port)
    server.start()

    print(f"\n{'='*50}")
    print(f"  串口后台服务运行中")
    print(f"  地址: {args.host}:{args.port}")
    print(f"  按 Ctrl+C 停止")
    print(f"{'='*50}\n")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n正在停止...")
    finally:
        server.stop()


if __name__ == "__main__":
    main()
