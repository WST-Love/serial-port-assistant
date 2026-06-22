#!/usr/bin/env python3
"""
GUI Remote Control Test - Drive GUI via local control port
All operations display synchronously in GUI window
Usage: python ctrl_test.py [--port COM6] [--baud 115200]
"""
import socket, json, time, sys

CTRL_HOST = "127.0.0.1"
CTRL_PORT = 19877

def send_cmd(cmd_data, timeout=10):
    try:
        rid = str(int(time.time() * 1000))
        cmd_data["id"] = rid
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect((CTRL_HOST, CTRL_PORT))
        s.sendall((json.dumps(cmd_data, ensure_ascii=False) + "\n").encode("utf-8"))
        buf = b""
        while b"\n" not in buf:
            d = s.recv(4096)
            if not d: break
            buf += d
        resp = json.loads(buf.split(b"\n")[0])
        s.close()
        return resp
    except Exception as e:
        return {"status": "error", "msg": str(e)}

def main():
    port = "COM6"
    baud = 115200
    if "--port" in sys.argv:
        port = sys.argv[sys.argv.index("--port") + 1]
    if "--baud" in sys.argv:
        baud = int(sys.argv[sys.argv.index("--baud") + 1])

    print(f"=== GUI Remote Control Test ===")
    print(f"Target: {port} @ {baud}bps")
    print()

    # 1. Ping
    r = send_cmd({"cmd": "ping"})
    if r.get("status") != "ok":
        print(f"[FAIL] GUI not running ({r.get('msg', 'connection failed')})")
        print("Start GUI first: pythonw serial_gui.py")
        sys.exit(1)
    print("[ OK ] GUI online")

    # 2. Open port
    print(f"\n[>>>] Opening {port}...")
    r = send_cmd({"cmd": "open", "port": port, "baud": baud})
    if r.get("status") == "ok":
        print(f"[ OK ] {port} opened")
    else:
        print(f"[FAIL] Open failed: {r.get('msg', '')}")
        sys.exit(1)

    time.sleep(0.3)

    # 3. ASCII send
    print("\n[>>>] ASCII send: 'Hello_World_123\\r\\n'")
    r = send_cmd({"cmd": "send", "data": "Hello_World_123\r\n", "hex": False})
    if r.get("status") == "ok":
        print(f"[ OK ] ASCII sent")
    else:
        print(f"[FAIL] {r.get('msg', '')}")

    time.sleep(0.5)

    # 4. HEX send
    print("\n[>>>] HEX send: 48 65 6C 6C 6F (Hello)")
    r = send_cmd({"cmd": "send", "data": "48 65 6C 6C 6F", "hex": True})
    if r.get("status") == "ok":
        print(f"[ OK ] HEX sent")
    else:
        print(f"[FAIL] {r.get('msg', '')}")

    time.sleep(0.5)

    # 5. Query status
    print("\n[>>>] Query status...")
    r = send_cmd({"cmd": "status"})
    if r.get("status") == "ok":
        print(f"[ OK ] Connected: {r.get('connected')}")
        print(f"       TX: {r.get('tx_total', 0)} bytes")
        print(f"       RX: {r.get('rx_total', 0)} bytes")
        print(f"       ERR: {r.get('err_total', 0)}")

        if r.get('connected') and r.get('tx_total', 0) > 0:
            print(f"\n=== TEST PASS ===")
        else:
            print(f"\n=== TEST FAIL ===")
    else:
        print(f"[FAIL] {r.get('msg', '')}")

    print("\n>> All operations displayed in GUI window synchronously <<")

if __name__ == "__main__":
    main()
