#!/usr/bin/env python3
"""串口收发工具 v1.0 - Serial Port Communication Tool"""

import serial
import serial.tools.list_ports
import threading
import datetime
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox, filedialog

# ── 常量定义 ──────────────────────────────────────────────────────────

BAUDRATES = [
    "300", "1200", "2400", "4800", "9600", "14400", "19200",
    "38400", "57600", "115200", "230400", "460800", "921600"
]

PARITY_MAP = {
    "None":  serial.PARITY_NONE,
    "Even":  serial.PARITY_EVEN,
    "Odd":   serial.PARITY_ODD,
    "Mark":  serial.PARITY_MARK,
    "Space": serial.PARITY_SPACE,
}

STOPBITS_MAP = {
    "1":   serial.STOPBITS_ONE,
    "1.5": serial.STOPBITS_ONE_POINT_FIVE,
    "2":   serial.STOPBITS_TWO,
}

DATABITS_OPTIONS = ["5", "6", "7", "8"]
PARITY_OPTIONS = list(PARITY_MAP.keys())
STOPBITS_OPTIONS = list(STOPBITS_MAP.keys())


# ── 主窗口类 ──────────────────────────────────────────────────────────

class SerialTool(tk.Tk):
    """串口收发工具主窗口"""

    def __init__(self):
        super().__init__()

        self.title("串口收发工具 v1.0")
        self.geometry("750x650")
        self.minsize(600, 500)

        # ── 串口对象 ──
        self.serial_port = None
        self.is_open = False

        # ── 线程控制 ──
        self._read_thread = None
        self._stop_event = threading.Event()

        # ── 接收缓冲区 (线程安全) ──
        self._rx_buffer = []
        self._rx_lock = threading.Lock()

        # ── 计数器 ──
        self.tx_count = 0
        self.rx_count = 0

        # ── 自动发送 ──
        self._auto_send_id = None

        # ── tkinter 变量 ──
        self.var_port = tk.StringVar()
        self.var_baud = tk.StringVar(value="9600")
        self.var_databits = tk.StringVar(value="8")
        self.var_stopbits = tk.StringVar(value="1")
        self.var_parity = tk.StringVar(value="None")
        self.var_hex_display = tk.BooleanVar(value=False)
        self.var_hex_send = tk.BooleanVar(value=False)
        self.var_timestamp = tk.BooleanVar(value=True)
        self.var_auto_scroll = tk.BooleanVar(value=True)
        self.var_send_newline = tk.BooleanVar(value=True)
        self.var_auto_send = tk.BooleanVar(value=False)
        self.var_interval = tk.StringVar(value="1000")

        # ── 构建界面 ──
        self._build_ui()
        self._scan_ports()

        # ── 窗口关闭事件 ──
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

    # ── GUI 构建 ──────────────────────────────────────────────────────

    def _build_ui(self):
        """构建所有界面区域"""
        self._build_port_frame()
        self._build_receive_frame()
        self._build_send_frame()
        self._build_status_bar()

    def _build_port_frame(self):
        """串口配置区"""
        frame = ttk.LabelFrame(self, text="串口配置", padding=8)
        frame.pack(fill=tk.X, padx=8, pady=(8, 4))

        # 第一行: 串口号 + 刷新 + 波特率
        row1 = ttk.Frame(frame)
        row1.pack(fill=tk.X, pady=2)

        ttk.Label(row1, text="串口:").pack(side=tk.LEFT)
        self.cmb_port = ttk.Combobox(row1, textvariable=self.var_port, width=12, state="readonly")
        self.cmb_port.pack(side=tk.LEFT, padx=(4, 4))

        self.btn_refresh = ttk.Button(row1, text="↻", width=3, command=self._scan_ports)
        self.btn_refresh.pack(side=tk.LEFT, padx=(0, 16))

        ttk.Label(row1, text="波特率:").pack(side=tk.LEFT)
        self.cmb_baud = ttk.Combobox(row1, textvariable=self.var_baud, width=10,
                                      values=BAUDRATES, state="readonly")
        self.cmb_baud.pack(side=tk.LEFT, padx=(4, 0))

        # 第二行: 数据位 + 停止位 + 校验位 + 开关按钮
        row2 = ttk.Frame(frame)
        row2.pack(fill=tk.X, pady=2)

        ttk.Label(row2, text="数据位:").pack(side=tk.LEFT)
        self.cmb_databits = ttk.Combobox(row2, textvariable=self.var_databits, width=5,
                                          values=DATABITS_OPTIONS, state="readonly")
        self.cmb_databits.pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(row2, text="停止位:").pack(side=tk.LEFT)
        self.cmb_stopbits = ttk.Combobox(row2, textvariable=self.var_stopbits, width=5,
                                          values=STOPBITS_OPTIONS, state="readonly")
        self.cmb_stopbits.pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(row2, text="校验位:").pack(side=tk.LEFT)
        self.cmb_parity = ttk.Combobox(row2, textvariable=self.var_parity, width=6,
                                        values=PARITY_OPTIONS, state="readonly")
        self.cmb_parity.pack(side=tk.LEFT, padx=(4, 12))

        self.btn_toggle = ttk.Button(row2, text="打开串口", width=12, command=self.toggle_port)
        self.btn_toggle.pack(side=tk.RIGHT)

    def _build_receive_frame(self):
        """接收区"""
        frame = ttk.LabelFrame(self, text="接收区", padding=6)
        frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        # 选项行
        opt_frame = ttk.Frame(frame)
        opt_frame.pack(fill=tk.X, pady=(0, 4))

        ttk.Checkbutton(opt_frame, text="HEX显示", variable=self.var_hex_display).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Checkbutton(opt_frame, text="时间戳", variable=self.var_timestamp).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Checkbutton(opt_frame, text="自动滚屏", variable=self.var_auto_scroll).pack(side=tk.LEFT, padx=(0, 16))

        btn_clear = ttk.Button(opt_frame, text="清空接收", width=8, command=self.clear_receive)
        btn_clear.pack(side=tk.RIGHT, padx=(4, 0))

        btn_save = ttk.Button(opt_frame, text="保存日志", width=8, command=self.save_log)
        btn_save.pack(side=tk.RIGHT)

        # 接收文本框 (深色终端风格)
        self.receive_text = scrolledtext.ScrolledText(
            frame, wrap=tk.WORD, state=tk.DISABLED,
            bg="#1e1e1e", fg="#00ff00", insertbackground="#00ff00",
            font=("Consolas", 10), relief=tk.SUNKEN, bd=2
        )
        self.receive_text.pack(fill=tk.BOTH, expand=True)

    def _build_send_frame(self):
        """发送区"""
        frame = ttk.LabelFrame(self, text="发送区", padding=6)
        frame.pack(fill=tk.X, padx=8, pady=4)

        # 选项行
        opt_frame = ttk.Frame(frame)
        opt_frame.pack(fill=tk.X, pady=(0, 4))

        ttk.Checkbutton(opt_frame, text="HEX发送", variable=self.var_hex_send).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Checkbutton(opt_frame, text="追加换行 (\\r\\n)", variable=self.var_send_newline).pack(side=tk.LEFT)

        # 输入框 + 按钮
        bottom = ttk.Frame(frame)
        bottom.pack(fill=tk.X)

        self.send_text = tk.Text(bottom, height=3, font=("Consolas", 10), relief=tk.SUNKEN, bd=1)
        self.send_text.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))

        right_btns = ttk.Frame(bottom)
        right_btns.pack(side=tk.RIGHT)

        self.btn_send = ttk.Button(right_btns, text="发 送", width=10, command=self.send_data)
        self.btn_send.pack(pady=(0, 4))

        auto_frame = ttk.Frame(right_btns)
        auto_frame.pack()

        ttk.Checkbutton(auto_frame, text="自动发送", variable=self.var_auto_send,
                        command=self.toggle_auto_send).pack(side=tk.LEFT)

        ttk.Entry(auto_frame, textvariable=self.var_interval, width=6).pack(side=tk.LEFT, padx=2)
        ttk.Label(auto_frame, text="ms").pack(side=tk.LEFT)

    def _build_status_bar(self):
        """底部状态栏"""
        frame = ttk.Frame(self, relief=tk.SUNKEN, padding=(8, 4))
        frame.pack(fill=tk.X, side=tk.BOTTOM, padx=8, pady=(4, 8))

        self.lbl_tx = ttk.Label(frame, text="TX: 0 bytes", width=16)
        self.lbl_tx.pack(side=tk.LEFT)

        ttk.Separator(frame, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)

        self.lbl_rx = ttk.Label(frame, text="RX: 0 bytes", width=16)
        self.lbl_rx.pack(side=tk.LEFT)

        ttk.Separator(frame, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)

        btn_reset = ttk.Button(frame, text="清零", width=6, command=self.clear_counters)
        btn_reset.pack(side=tk.LEFT)

        self.lbl_status = ttk.Label(frame, text="● 已断开", foreground="gray")
        self.lbl_status.pack(side=tk.RIGHT)

    # ── 串口操作 ──────────────────────────────────────────────────────

    def _scan_ports(self):
        """扫描系统可用 COM 口"""
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.cmb_port["values"] = ports
        if ports:
            self.cmb_port.current(0)

    def toggle_port(self):
        """打开/关闭串口"""
        if not self.is_open:
            self._open_port()
        else:
            self._close_port()

    def _open_port(self):
        """打开串口连接"""
        port_name = self.var_port.get()
        if not port_name:
            messagebox.showwarning("警告", "请先选择一个串口")
            return

        try:
            baudrate = int(self.var_baud.get())
            databits = int(self.var_databits.get())
            stopbits = STOPBITS_MAP[self.var_stopbits.get()]
            parity = PARITY_MAP[self.var_parity.get()]

            self.serial_port = serial.Serial(
                port=port_name,
                baudrate=baudrate,
                bytesize=databits,
                stopbits=stopbits,
                parity=parity,
                timeout=0.1
            )
            self.serial_port.open()

        except serial.SerialException as e:
            messagebox.showerror("错误", f"无法打开串口:\n{e}")
            return
        except Exception as e:
            messagebox.showerror("错误", f"参数错误:\n{e}")
            return

        # 更新状态
        self.is_open = True
        self.btn_toggle.config(text="关闭串口")
        self._set_port_config_state(tk.DISABLED)

        # 启动接收线程
        self._stop_event.clear()
        self._read_thread = threading.Thread(target=self._read_thread_func, daemon=True)
        self._read_thread.start()

        # 启动 GUI 轮询
        self._update_receive()

        # 更新状态栏
        self.lbl_status.config(text=f"● 已连接 {port_name}", foreground="green")

    def _close_port(self):
        """关闭串口连接"""
        # 停止自动发送
        if self.var_auto_send.get():
            self.var_auto_send.set(False)
            self.toggle_auto_send()

        # 停止接收线程
        self._stop_event.set()
        if self._read_thread and self._read_thread.is_alive():
            self._read_thread.join(timeout=2)

        # 关闭串口
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()

        # 更新状态
        self.is_open = False
        self.serial_port = None
        self.btn_toggle.config(text="打开串口")
        self._set_port_config_state("readonly")
        self.lbl_status.config(text="● 已断开", foreground="gray")

    def _set_port_config_state(self, state):
        """设置串口配置控件的启用/禁用状态"""
        self.cmb_port.config(state=state)
        self.cmb_baud.config(state=state)
        self.cmb_databits.config(state=state)
        self.cmb_stopbits.config(state=state)
        self.cmb_parity.config(state=state)

    # ── 数据收发 ──────────────────────────────────────────────────────

    def _read_thread_func(self):
        """后台接收线程：循环读取串口数据，写入缓冲区"""
        while not self._stop_event.is_set():
            try:
                if self.serial_port and self.serial_port.is_open and self.serial_port.in_waiting > 0:
                    data = self.serial_port.read(self.serial_port.in_waiting)
                    if data:
                        timestamp = datetime.datetime.now()
                        with self._rx_lock:
                            self._rx_buffer.append((timestamp, data))
                else:
                    self._stop_event.wait(timeout=0.01)
            except Exception:
                break

    def _update_receive(self):
        """主线程轮询：从缓冲区取数据，刷新接收文本框"""
        with self._rx_lock:
            items = self._rx_buffer[:]
            self._rx_buffer.clear()

        for timestamp, data in items:
            self.rx_count += len(data)

            # 格式化数据
            if self.var_hex_display.get():
                display = self._bytes_to_hex(data)
            else:
                display = data.decode("utf-8", errors="replace")

            # 拼接行
            line = ""
            if self.var_timestamp.get():
                ms = timestamp.microsecond // 1000
                line += timestamp.strftime(f"[%Y-%m-%d %H:%M:%S.{ms:03d}] ")
            line += f"RX {len(data)} bytes: {display}\n"

            # 写入文本框
            self.receive_text.config(state=tk.NORMAL)
            self.receive_text.insert(tk.END, line)
            self.receive_text.config(state=tk.DISABLED)

        # 自动滚屏
        if self.var_auto_scroll.get() and items:
            self.receive_text.see(tk.END)

        # 更新 RX 计数
        self.lbl_rx.config(text=f"RX: {self.rx_count} bytes")

        # 继续轮询
        if self.is_open:
            self.after(100, self._update_receive)

    def send_data(self):
        """发送数据"""
        if not self.is_open or not self.serial_port:
            messagebox.showwarning("警告", "请先打开串口")
            return

        text = self.send_text.get("1.0", tk.END).strip()
        if not text:
            return

        try:
            if self.var_hex_send.get():
                data = self._hex_to_bytes(text)
            else:
                data = text.encode("utf-8")

            if self.var_send_newline.get():
                data += b"\r\n"

            self.serial_port.write(data)
            self.tx_count += len(data)
            self.lbl_tx.config(text=f"TX: {self.tx_count} bytes")

        except ValueError as e:
            messagebox.showerror("格式错误", f"HEX 格式不正确:\n{e}\n请输入类似 '48 65 6C 6C 6F' 的十六进制字符串")
        except serial.SerialException as e:
            messagebox.showerror("发送错误", f"串口写入失败:\n{e}")

    # ── 自动发送 ──────────────────────────────────────────────────────

    def toggle_auto_send(self):
        """开关自动发送"""
        if self.var_auto_send.get():
            if not self.is_open:
                self.var_auto_send.set(False)
                messagebox.showwarning("警告", "请先打开串口")
                return
            self._auto_send_tick()
        else:
            if self._auto_send_id:
                self.after_cancel(self._auto_send_id)
                self._auto_send_id = None

    def _auto_send_tick(self):
        """自动发送定时回调"""
        self.send_data()
        if self.var_auto_send.get():
            try:
                interval = int(self.var_interval.get())
                if interval < 10:
                    interval = 10
            except ValueError:
                interval = 1000
            self._auto_send_id = self.after(interval, self._auto_send_tick)

    # ── 辅助功能 ──────────────────────────────────────────────────────

    def clear_receive(self):
        """清空接收区"""
        self.receive_text.config(state=tk.NORMAL)
        self.receive_text.delete("1.0", tk.END)
        self.receive_text.config(state=tk.DISABLED)

    def clear_counters(self):
        """清零收发计数"""
        self.tx_count = 0
        self.rx_count = 0
        self.lbl_tx.config(text="TX: 0 bytes")
        self.lbl_rx.config(text="RX: 0 bytes")

    def save_log(self):
        """保存接收日志到文件"""
        filepath = filedialog.asksaveasfilename(
            title="保存日志",
            defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")]
        )
        if not filepath:
            return

        content = self.receive_text.get("1.0", tk.END).strip()
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(content)
            messagebox.showinfo("成功", f"日志已保存到:\n{filepath}")
        except Exception as e:
            messagebox.showerror("错误", f"保存失败:\n{e}")

    def on_closing(self):
        """窗口关闭事件"""
        if self.is_open:
            self._close_port()
        self.destroy()

    # ── 工具方法 ──────────────────────────────────────────────────────

    @staticmethod
    def _hex_to_bytes(hex_str):
        """将十六进制字符串转为字节: '48 65 6C 6C 6F' → b'Hello'"""
        cleaned = hex_str.replace(" ", "").replace("0x", "").replace("0X", "")
        if len(cleaned) % 2 != 0:
            cleaned = "0" + cleaned
        return bytes.fromhex(cleaned)

    @staticmethod
    def _bytes_to_hex(data):
        """将字节转为十六进制字符串: b'Hello' → '48 65 6C 6C 6F'"""
        return " ".join(f"{b:02X}" for b in data)


# ── 入口 ──────────────────────────────────────────────────────────────

def main():
    app = SerialTool()
    app.mainloop()


if __name__ == "__main__":
    main()
