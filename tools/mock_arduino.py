#!/usr/bin/env python3

import argparse
import math
import sys
import time
import threading

_COLOUR = sys.platform != "win32"
G = "\033[92m" if _COLOUR else ""
R = "\033[91m" if _COLOUR else ""
Y = "\033[93m" if _COLOUR else ""
C = "\033[96m" if _COLOUR else ""
B = "\033[1m"  if _COLOUR else ""
X = "\033[0m"  if _COLOUR else ""

SEND_HZ     = 20
WAVE_PERIOD = 5.0


def _bar(v: int, w: int = 36) -> str:
    n = round(v / 1023 * w)
    return f"[{'█' * n}{'░' * (w - n)}]"


def _print_value(v: int, led: bool):
    ind = f"{G}●{X}" if led else f"{R}○{X}"
    print(f"\r  {ind}  {Y}{v:>4}{X}  {_bar(v)}", end="", flush=True)


# ── PTY mode (macOS / Linux) ──────────────────────────────────────────────────

def _run_pty():
    import os
    import pty
    import select

    master_fd, slave_fd = pty.openpty()
    slave_name = os.ttyname(slave_fd)

    print(f"\n{B}{C}╔══ Virtual Arduino  [pty mode] ══╗{X}")
    print(f"{C}║{X}  Slave port  →  {B}{slave_name}{X}")
    print(f"{C}║{X}  Paste this path into the app's port field")
    print(f"{C}╚{'═' * 34}╝{X}\n")
    print(f"  Press {B}Ctrl+C{X} to stop.\n")

    led = {"on": False}

    def _reader():
        buf = b""
        while True:
            try:
                r, _, _ = select.select([master_fd], [], [], 0.1)
                if r:
                    buf += os.read(master_fd, 64)
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        cmd = line.strip().decode(errors="ignore")
                        if cmd == "ON":
                            led["on"] = True
                            print(f"\r  {G}● LED  ON {X}         ")
                        elif cmd == "OFF":
                            led["on"] = False
                            print(f"\r  {R}○ LED OFF {X}         ")
            except OSError:
                break

    threading.Thread(target=_reader, daemon=True).start()
    t0 = time.monotonic()
    try:
        while True:
            t = time.monotonic() - t0
            v = int(511.5 + 511.5 * math.sin(2 * math.pi * t / WAVE_PERIOD))
            v = max(0, min(1023, v))
            try:
                os.write(master_fd, f"{v}\n".encode())
            except OSError:
                break
            _print_value(v, led["on"])
            time.sleep(1 / SEND_HZ)
    except KeyboardInterrupt:
        print(f"\n\n{C}Simulator stopped.{X}")
    finally:
        os.close(master_fd)
        os.close(slave_fd)


# ── Socket mode (cross-platform) ─────────────────────────────────────────────

def _run_socket(host: str = "localhost", port: int = 7777):
    import socket as _socket

    srv = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
    srv.setsockopt(_socket.SOL_SOCKET, _socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(1)

    print(f"\n{B}{C}╔══ Virtual Arduino  [socket mode] ══╗{X}")
    print(f"{C}║{X}  Connect URL  →  {B}socket://{host}:{port}{X}")
    print(f"{C}║{X}  Type this into the app's port field")
    print(f"{C}╚{'═' * 36}╝{X}\n")
    print(f"  Waiting for connection…  Press {B}Ctrl+C{X} to stop.\n")

    try:
        conn, addr = srv.accept()
    except KeyboardInterrupt:
        srv.close()
        return

    print(f"  {G}Client connected:{X} {addr}\n")

    led = {"on": False}

    def _reader():
        buf = b""
        while True:
            try:
                chunk = conn.recv(64)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    cmd = line.strip().decode(errors="ignore")
                    if cmd == "ON":
                        led["on"] = True
                        print(f"\r  {G}● LED  ON {X}         ")
                    elif cmd == "OFF":
                        led["on"] = False
                        print(f"\r  {R}○ LED OFF {X}         ")
            except OSError:
                break

    threading.Thread(target=_reader, daemon=True).start()
    t0 = time.monotonic()
    try:
        while True:
            t = time.monotonic() - t0
            v = int(511.5 + 511.5 * math.sin(2 * math.pi * t / WAVE_PERIOD))
            v = max(0, min(1023, v))
            try:
                conn.sendall(f"{v}\n".encode())
            except OSError:
                break
            _print_value(v, led["on"])
            time.sleep(1 / SEND_HZ)
    except KeyboardInterrupt:
        print(f"\n\n{C}Simulator stopped.{X}")
    finally:
        conn.close()
        srv.close()


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(description="Virtual Arduino simulator")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--pty",    action="store_true", help="pseudo-terminal (Unix only)")
    mode.add_argument("--socket", action="store_true", help="TCP socket (cross-platform)")
    p.add_argument("--host", default="localhost")
    p.add_argument("--port", type=int, default=7777)
    args = p.parse_args()

    use_socket = args.socket or (not args.pty and sys.platform == "win32")

    if use_socket:
        _run_socket(args.host, args.port)
    else:
        if sys.platform == "win32":
            print("pty mode is not available on Windows. Use --socket instead.")
            sys.exit(1)
        _run_pty()


if __name__ == "__main__":
    main()
