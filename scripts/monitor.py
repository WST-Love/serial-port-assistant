#!/usr/bin/env python3
"""
Real-time serial monitor - streams GUI events to console
Usage: python monitor.py [--port COM6] [--baud 115200]
"""
import socket, json, time, threading, sys

CTRL = ('127.0.0.1', 19877)

def cmd(data):
    rid = str(int(time.time() * 1000000))
    data['id'] = rid
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(5)
    s.connect(CTRL)
    s.sendall((json.dumps(data, ensure_ascii=False) + '\n').encode())
    buf = b''
    while b'\n' not in buf:
        d = s.recv(4096)
        if not d: break
        buf += d
    s.close()
    return json.loads(buf.split(b'\n')[0])

def main():
    port = "COM6"
    baud = 115200
    if "--port" in sys.argv:
        port = sys.argv[sys.argv.index("--port") + 1]
    if "--baud" in sys.argv:
        baud = int(sys.argv[sys.argv.index("--baud") + 1])

    # Open port
    r = cmd({'cmd': 'status'})
    if not r.get('connected'):
        print(f"Opening {port}...")
        cmd({'cmd': 'open', 'port': port, 'baud': baud})
        time.sleep(0.3)

    # Start monitor stream
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(3)
    s.connect(CTRL)
    s.sendall((json.dumps({'cmd': 'monitor', 'id': 'mon1'}) + '\n').encode())

    # Read init response
    buf = b''
    while b'\n' not in buf:
        buf += s.recv(4096)
    init_resp = json.loads(buf.split(b'\n')[0])
    print(f"Monitor: {init_resp.get('msg', 'started')}")
    print(f"{'Time':12s} {'Tag':6s} {'Data'}")
    print("-" * 60)

    # Streaming loop - receive events pushed by GUI
    buf = b''
    last_ts = ''
    while True:
        try:
            d = s.recv(8192)
            if not d:
                break
            buf += d
            while b'\n' in buf:
                line, buf = buf.split(b'\n', 1)
                if line.strip():
                    try:
                        evt = json.loads(line)
                        tag = evt.get('tag', '?')
                        hex_str = evt.get('hex', '')
                        ts = evt.get('ts', '')
                        # Only show TX/RX data, skip system messages
                        if tag in ('TX', 'RX'):
                            arrow = '>>>' if tag == 'TX' else '<<<'
                            # Truncate long hex
                            display = hex_str[:60] + '..' if len(hex_str) > 60 else hex_str
                            print(f"{ts:12s} {arrow} {tag:<4s} {display}")
                    except:
                        pass
        except socket.timeout:
            continue
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"Error: {e}")
            break

    s.close()

if __name__ == "__main__":
    main()
