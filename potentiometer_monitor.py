#!/usr/bin/env python3

from __future__ import annotations

import collections
import math
import random
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

import serial
import serial.tools.list_ports

BAUD           = 9600
MAX_PTS        = 200
TICK_MS        = 50
ADC_MAX        = 1023
DEFAULT_THRESH = 512

BG   = "#1e1e2e";  GRID  = "#2c2c3e";  AXIS  = "#45475a"
TEXT = "#cdd6f4";  LINE  = "#89b4fa";  TLINE = "#f38ba8"
LGON = "#a6e3a1";  LGOFF = "#45475a"

# Отступы графика: лево, право, верх, низ
ML, MR, MT, MB = 52, 16, 14, 28


class SerialWorker(threading.Thread):
    """Читает значения АЦП из Arduino; отправляет ON/OFF для LED."""

    def __init__(self, port: str):
        super().__init__(daemon=True, name="Serial")
        self._ser = serial.serial_for_url(port, BAUD, timeout=1)
        if not port.startswith("socket://"):
            time.sleep(2)
            self._ser.reset_input_buffer()
        self._lock    = threading.Lock()
        self._value   = 0
        self._led: bool | None = None
        self._running = True

    def get_value(self) -> int:
        with self._lock:
            return self._value

    def send_led(self, on: bool) -> None:
        if on == self._led:
            return
        self._led = on
        try:
            self._ser.write(b"ON\n" if on else b"OFF\n")
        except serial.SerialException:
            pass

    def stop(self) -> None:
        self._running = False
        try:
            self._ser.close()
        except serial.SerialException:
            pass

    def run(self) -> None:
        while self._running:
            try:
                raw = self._ser.readline().decode(errors="ignore").strip()
                if raw.isdigit():
                    with self._lock:
                        self._value = int(raw)
            except serial.SerialException:
                break
            except Exception:
                pass


class DemoWorker(threading.Thread):
    """Синтетический сигнал — для теста без железа (кнопка Демо)."""

    def __init__(self):
        super().__init__(daemon=True, name="Demo")
        self._lock    = threading.Lock()
        self._value   = 0
        self._running = True
        self._t0      = time.monotonic()

    def get_value(self) -> int:
        with self._lock:
            return self._value

    def send_led(self, on: bool) -> None:
        pass

    def stop(self) -> None:
        self._running = False

    def run(self) -> None:
        while self._running:
            t = time.monotonic() - self._t0
            v = int(511.5 + 490 * (
                math.sin(2 * math.pi * t / 8.0)
                + 0.12 * math.sin(2 * math.pi * t / 1.5)
                + random.uniform(-0.03, 0.03)))
            with self._lock:
                self._value = max(0, min(ADC_MAX, v))
            time.sleep(0.05)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Potentiometer Monitor")
        self.minsize(780, 520)
        self.protocol("WM_DELETE_WINDOW", self._close)

        self._worker: SerialWorker | DemoWorker | None = None
        self._led_on = False
        self._job    = None
        self._data   = collections.deque([0] * MAX_PTS, maxlen=MAX_PTS)
        self._build()

    def _build(self):
        top = ttk.LabelFrame(self, text="Подключение к Arduino", padding=6)
        top.pack(fill="x", padx=10, pady=(10, 0))

        ttk.Label(top, text="Порт:").grid(row=0, column=0, sticky="w")
        self._port_var = tk.StringVar()
        self._port_cb  = ttk.Combobox(top, textvariable=self._port_var,
                                       width=22, state="normal")
        self._port_cb.grid(row=0, column=1, padx=4)
        self._refresh_btn = ttk.Button(top, text="Обновить",
                                        command=self._refresh_ports)
        self._refresh_btn.grid(row=0, column=2, padx=4)
        self._connect_btn = ttk.Button(top, text="Подключить",
                                        command=self._toggle_connect)
        self._connect_btn.grid(row=0, column=3, padx=4)

        ttk.Separator(top, orient="vertical").grid(
            row=0, column=4, sticky="ns", padx=10)

        self._demo_btn = ttk.Button(top, text="▶  Демо",
                                     command=self._toggle_demo, width=10)
        self._demo_btn.grid(row=0, column=5)
        self._refresh_ports()

        self._canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        self._canvas.pack(fill="both", expand=True, padx=10, pady=6)

        ctrl = ttk.LabelFrame(self, text="Порог", padding=6)
        ctrl.pack(fill="x", padx=10, pady=(0, 4))

        ttk.Label(ctrl, text="Значение (0 – 1023):").grid(
            row=0, column=0, sticky="w", padx=(0, 8))
        self._thresh = tk.IntVar(value=DEFAULT_THRESH)
        ttk.Scale(ctrl, from_=0, to=ADC_MAX, orient="horizontal",
                  length=420, variable=self._thresh).grid(
            row=0, column=1, sticky="ew", padx=4)
        self._thresh_lbl = ttk.Label(ctrl, text=str(DEFAULT_THRESH), width=5)
        self._thresh_lbl.grid(row=0, column=2, padx=4)
        spin = ttk.Spinbox(ctrl, from_=0, to=ADC_MAX, width=6,
                           textvariable=self._thresh)
        spin.grid(row=0, column=3, padx=4)
        self._thresh.trace_add("write", self._on_thresh)
        ctrl.columnconfigure(1, weight=1)

        ttk.Separator(ctrl, orient="vertical").grid(
            row=0, column=4, sticky="ns", padx=10)
        ttk.Label(ctrl, text="Светодиод:").grid(row=0, column=5)
        self._led_cv  = tk.Canvas(ctrl, width=22, height=22,
                                   highlightthickness=0, bg=self.cget("bg"))
        self._led_cv.grid(row=0, column=6, padx=4)
        self._led_dot = self._led_cv.create_oval(2, 2, 20, 20,
                                                  fill=LGOFF, outline="#313244")
        self._led_lbl = ttk.Label(ctrl, text="ВЫКЛ", width=5)
        self._led_lbl.grid(row=0, column=7)

        self._status = tk.StringVar(value="Не подключено")
        ttk.Label(self, textvariable=self._status,
                  relief="sunken", anchor="w").pack(fill="x", side="bottom")

    def _refresh_ports(self):
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self._port_cb["values"] = ports
        if ports and not self._port_var.get():
            self._port_var.set(ports[0])

    def _toggle_connect(self):
        if self._worker is None:
            port = self._port_var.get().strip()
            if not port:
                messagebox.showwarning("Ошибка", "Выберите порт!")
                return
            try:
                self._worker = SerialWorker(port)
                self._worker.start()
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))
                self._worker = None
                return
            self._connect_btn.config(text="Отключить")
            self._set_serial_controls("disabled")
            self._connect_btn.config(state="normal")
            self._status.set(f"Подключено: {port}  |  {BAUD} baud")
            self._start()
        else:
            self._stop()
            self._connect_btn.config(text="Подключить")

    def _toggle_demo(self):
        if self._worker is None:
            self._worker = DemoWorker()
            self._worker.start()
            self._demo_btn.config(text="■  Стоп")
            self._set_serial_controls("disabled")
            self._demo_btn.config(state="normal")
            self._status.set("Режим демо  │  виртуальный Arduino")
            self._start()
        else:
            self._stop()
            self._demo_btn.config(text="▶  Демо")

    def _set_serial_controls(self, state: str):
        for w in (self._port_cb, self._refresh_btn):
            w.config(state=state)
        self._demo_btn.config(state=state)
        self._connect_btn.config(state=state if state == "disabled" else "normal")

    def _start(self):
        self._tick()

    def _stop(self):
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        if self._worker:
            self._worker.stop()
            self._worker = None
        self._data = collections.deque([0] * MAX_PTS, maxlen=MAX_PTS)
        self._canvas.delete("all")
        self._set_led(False)
        self._led_on = False
        self._set_serial_controls("normal")
        self._status.set("Не подключено")

    def _tick(self):
        if not self._worker:
            return
        value     = self._worker.get_value()
        threshold = self._safe_thresh()
        above     = value > threshold

        self._data.append(value)
        if above != self._led_on:
            self._led_on = above
            self._set_led(above)
        self._worker.send_led(above)

        mode = "Демо" if isinstance(self._worker, DemoWorker) else "Подключено"
        self._status.set(
            f"{mode}  │  Значение: {value:>4}  │  "
            f"Порог: {threshold:>4}  │  "
            f"Светодиод: {'ВКЛ' if above else 'ВЫКЛ'}"
        )
        self._draw(value, threshold)
        self._job = self.after(TICK_MS, self._tick)

    def _draw(self, value: int, threshold: int):
        c = self._canvas
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        if W < 20 or H < 20:
            return

        pw, ph = W - ML - MR, H - MT - MB

        def tx(i):
            return ML + i * pw / (MAX_PTS - 1)

        def ty(v):
            return MT + ph - max(0.0, min(1.0, v / ADC_MAX)) * ph

        for gv in range(0, ADC_MAX + 1, 256):
            gy = ty(gv)
            c.create_line(ML, gy, W - MR, gy, fill=GRID)
            c.create_text(ML - 4, gy, anchor="e", text=str(gv),
                          fill=AXIS, font=("Courier", 8))

        c.create_line(ML, MT, ML, H - MB, fill=AXIS)
        c.create_line(ML, H - MB, W - MR, H - MB, fill=AXIS)

        ty_t = ty(threshold)
        c.create_line(ML, ty_t, W - MR, ty_t,
                      fill=TLINE, width=2, dash=(10, 4))
        c.create_text(W - MR - 2, ty_t - 7, anchor="e",
                      text=f"порог {threshold}",
                      fill=TLINE, font=("Courier", 9))

        data = list(self._data)
        pts  = [c for i, v in enumerate(data) for c in (tx(i), ty(v))]
        if len(pts) >= 4:
            c.create_line(*pts, fill=LINE, width=2, smooth=True)

        if data:
            lx, ly = tx(len(data) - 1), ty(data[-1])
            c.create_oval(lx - 4, ly - 4, lx + 4, ly + 4,
                          fill=LINE, outline="")

        c.create_text(ML + 6, MT + 4, anchor="nw",
                      text=f"АЦП: {value}",
                      fill=TLINE if value > threshold else LINE,
                      font=("Courier", 10, "bold"))

    def _on_thresh(self, *_):
        try:
            self._thresh_lbl.config(text=str(self._thresh.get()))
        except tk.TclError:
            pass

    def _safe_thresh(self) -> int:
        try:
            return max(0, min(ADC_MAX, self._thresh.get()))
        except tk.TclError:
            return DEFAULT_THRESH

    def _set_led(self, on: bool):
        self._led_cv.itemconfig(self._led_dot, fill=LGON if on else LGOFF)
        self._led_lbl.config(text="ВКЛ " if on else "ВЫКЛ")

    def _close(self):
        self._stop()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
