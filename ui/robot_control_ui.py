import cv2
import csv
import time
import math
import threading
import os
from collections import deque
from datetime import datetime
from PIL import Image
import customtkinter as ctk

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

# --- ธีมสี Dark Ocean Marine Robotics ---
C_BG = "#0b1220"          # พื้นหลังหลัก
C_CARD = "#111a2b"        # พื้นหลังการ์ด
C_CARD_ALT = "#162238"    # การ์ดชั้นใน
C_BORDER = "#1f2d45"      # สีขอบการ์ด
C_HEADER = "#0d1b2e"      # แถบด้านบน
C_ACCENT = "#0ea5e9"      # สีฟ้าหลัก (Primary)
C_ACCENT_HOV = "#0284c7"
C_TEAL = "#2dd4bf"        # สีเขียวน้ำทะเล
C_DANGER = "#ef4444"      # สีแดงเตือนภัย
C_DANGER_HOV = "#dc2626"
C_SUCCESS = "#10b981"     # สีเขียวสำเร็จ
C_WARN = "#f59e0b"        # สีส้มเตือน
C_TEXT = "#f1f5f9"        # ข้อความหลัก
C_MUTED = "#94a3b8"       # ข้อความรอง

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

os.makedirs("logs", exist_ok=True)
os.makedirs("videos", exist_ok=True)


class UnderwaterRobotDashboard(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Flagellum-Inspired Underwater Robot — Control Station (F7)")
        self.geometry("1400x840")
        self.minsize(1200, 740)
        self.configure(fg_color=C_BG)

        # --- ตัวแปรสถานะ ---
        self.stream_url = "http://192.168.4.2:81/stream"
        self.is_streaming = False
        self.is_recording = False
        self.is_logging_csv = False
        self.cap = None
        self.video_writer = None
        self.csv_file = None
        self.csv_writer = None

        # --- ตัวแปรข้อมูลสำหรับกราฟ Real-Time ---
        self.t = 0.0
        self.hist_len = 60
        self.t_hist = deque(maxlen=self.hist_len)
        self.wave_hist = deque(maxlen=self.hist_len)
        self.target_depth_hist = deque(maxlen=self.hist_len)

        # --- ค่าเซนเซอร์จริง (None = ยังไม่ได้ต่อเซนเซอร์ ไม่จำลองค่า) ---
        self.actual_depth_hist = deque(maxlen=self.hist_len)
        self.pitch_hist = deque(maxlen=self.hist_len)
        self.actual_depth = None
        self.imu_pitch = None
        self.imu_roll = None
        self.battery_pct = None
        self.leak_detected = None

        self.build_layout()
        self.bind_keyboard()
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.log_event("System ready. Waiting for camera connection (ROBOT_BUOY).")

        # อัปเดตกราฟทุก 150 ms
        self.after(150, self.update_plots)

    def build_layout(self):
        self.grid_columnconfigure(0, weight=13)  # ฝั่งซ้าย: วิดีโอ + แผงล่าง
        self.grid_columnconfigure(1, weight=10)  # ฝั่งขวา: กราฟ + ควบคุม + Log
        self.grid_rowconfigure(1, weight=1)

        # ==========================================
        # 1. แถบหัวข้อด้านบน (Top Navigation Bar)
        # ==========================================
        header = ctk.CTkFrame(self, height=60, corner_radius=0, fg_color=C_HEADER, border_width=1, border_color=C_BORDER)
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        header.grid_columnconfigure(1, weight=1)

        title_wrap = ctk.CTkFrame(header, fg_color="transparent")
        title_wrap.grid(row=0, column=0, padx=20, pady=10, sticky="w")
        ctk.CTkLabel(
            title_wrap,
            text="FLAGELLUM-INSPIRED UNDERWATER ROBOT",
            font=ctk.CTkFont(family="Segoe UI", size=17, weight="bold"),
            text_color=C_TEXT,
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_wrap,
            text="Control & Monitoring Ground Station  •  Module F7 / F10",
            font=ctk.CTkFont(size=11),
            text_color=C_MUTED,
        ).pack(anchor="w")

        # Badges ด้านขวาบน
        badge_frame = ctk.CTkFrame(header, fg_color="transparent")
        badge_frame.grid(row=0, column=1, padx=20, pady=10, sticky="e")

        self.wifi_badge = ctk.CTkLabel(
            badge_frame, text="  Wi-Fi: ROBOT_BUOY  ", fg_color=C_CARD_ALT, corner_radius=12,
            font=ctk.CTkFont(size=11, weight="bold"), text_color=C_TEAL, height=28
        )
        self.wifi_badge.pack(side="left", padx=(0, 8))

        self.status_badge = ctk.CTkLabel(
            badge_frame, text="  ● CAM DISCONNECTED  ", fg_color="#2a1d12", corner_radius=12,
            font=ctk.CTkFont(size=11, weight="bold"), text_color=C_WARN, height=28
        )
        self.status_badge.pack(side="left")

        # ==========================================
        # 2. ฝั่งซ้าย: วิดีโอสด + แผงล่าง 3 การ์ด
        # ==========================================
        left_col = ctk.CTkFrame(self, fg_color="transparent")
        left_col.grid(row=1, column=0, padx=(16, 8), pady=14, sticky="nsew")
        left_col.grid_rowconfigure(1, weight=1)
        left_col.grid_columnconfigure(0, weight=1)

        # การ์ดแถบเชื่อมต่อกล้อง
        cam_bar = ctk.CTkFrame(left_col, fg_color=C_CARD, border_width=1, border_color=C_BORDER, corner_radius=12)
        cam_bar.grid(row=0, column=0, pady=(0, 10), sticky="ew")
        cam_bar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(cam_bar, text="STREAM URL", font=ctk.CTkFont(size=11, weight="bold"), text_color=C_MUTED).grid(
            row=0, column=0, padx=(14, 8), pady=10
        )
        self.url_entry = ctk.CTkEntry(
            cam_bar, fg_color=C_BG, border_color=C_BORDER, corner_radius=8, height=34, text_color=C_TEXT
        )
        self.url_entry.insert(0, self.stream_url)
        self.url_entry.grid(row=0, column=1, padx=4, pady=10, sticky="ew")

        self.btn_connect = ctk.CTkButton(
            cam_bar, text="Connect Camera", width=136, height=34, corner_radius=8,
            fg_color=C_ACCENT, hover_color=C_ACCENT_HOV, font=ctk.CTkFont(weight="bold"),
            command=self.toggle_stream
        )
        self.btn_connect.grid(row=0, column=2, padx=(8, 6), pady=10)

        self.btn_record = ctk.CTkButton(
            cam_bar, text="● Record", width=98, height=34, corner_radius=8,
            fg_color=C_CARD_ALT, hover_color="#991b1b", border_width=1, border_color=C_BORDER,
            font=ctk.CTkFont(weight="bold"), command=self.toggle_record
        )
        self.btn_record.grid(row=0, column=3, padx=(0, 12), pady=10)

        # การ์ดหน้าจอวิดีโอ
        video_card = ctk.CTkFrame(left_col, fg_color="#070d18", border_width=1, border_color=C_BORDER, corner_radius=12)
        video_card.grid(row=1, column=0, sticky="nsew")
        video_card.grid_rowconfigure(0, weight=1)
        video_card.grid_columnconfigure(0, weight=1)

        self.video_label = ctk.CTkLabel(
            video_card,
            text="NO VIDEO SIGNAL\n\nกด Connect Camera เพื่อเชื่อมต่อภาพสดจาก ESP32-CAM",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#475569",
        )
        self.video_label.grid(row=0, column=0, padx=8, pady=8, sticky="nsew")

        # แผงการ์ดด้านล่าง 3 คอลัมน์
        bottom_cards = ctk.CTkFrame(left_col, fg_color="transparent")
        bottom_cards.grid(row=2, column=0, pady=(10, 0), sticky="ew")
        bottom_cards.grid_columnconfigure((0, 1, 2), weight=1)

        # การ์ด 1: เข็มทิศ Steering Command
        compass_card = ctk.CTkFrame(bottom_cards, fg_color=C_CARD, border_width=1, border_color=C_BORDER, corner_radius=12)
        compass_card.grid(row=0, column=0, padx=(0, 6), sticky="nsew")
        ctk.CTkLabel(compass_card, text="STEERING COMMAND", font=ctk.CTkFont(size=11, weight="bold"), text_color=C_MUTED).pack(pady=(10, 2))
        self.compass_canvas = ctk.CTkCanvas(compass_card, width=116, height=116, bg=C_CARD, highlightthickness=0)
        self.compass_canvas.pack(pady=2)
        self.draw_compass(0)
        self.lbl_steer_deg = ctk.CTkLabel(compass_card, text="0°  •  Center", font=ctk.CTkFont(size=12, weight="bold"), text_color=C_TEAL)
        self.lbl_steer_deg.pack(pady=(0, 10))

        # การ์ด 2: ปุ่ม W A S D + Space
        wasd_card = ctk.CTkFrame(bottom_cards, fg_color=C_CARD, border_width=1, border_color=C_BORDER, corner_radius=12)
        wasd_card.grid(row=0, column=1, padx=6, sticky="nsew")
        ctk.CTkLabel(wasd_card, text="MANUAL CONTROL (W/A/S/D)", font=ctk.CTkFont(size=11, weight="bold"), text_color=C_MUTED).pack(pady=(10, 6))

        key_frame = ctk.CTkFrame(wasd_card, fg_color="transparent")
        key_frame.pack()
        btn_style = dict(width=48, height=36, corner_radius=8, fg_color=C_CARD_ALT, hover_color=C_ACCENT,
                         border_width=1, border_color=C_BORDER, font=ctk.CTkFont(size=13, weight="bold"))
        ctk.CTkButton(key_frame, text="W", command=lambda: self.on_key_cmd("W"), **btn_style).grid(row=0, column=1, padx=3, pady=3)
        ctk.CTkButton(key_frame, text="A", command=lambda: self.on_key_cmd("A"), **btn_style).grid(row=1, column=0, padx=3, pady=3)
        ctk.CTkButton(key_frame, text="S", command=lambda: self.on_key_cmd("S"), **btn_style).grid(row=1, column=1, padx=3, pady=3)
        ctk.CTkButton(key_frame, text="D", command=lambda: self.on_key_cmd("D"), **btn_style).grid(row=1, column=2, padx=3, pady=3)

        ctk.CTkButton(
            wasd_card, text="SPACE  •  EMERGENCY STOP", width=162, height=32, corner_radius=8,
            fg_color=C_DANGER, hover_color=C_DANGER_HOV, font=ctk.CTkFont(size=11, weight="bold"),
            command=self.emergency_surface
        ).pack(pady=(8, 10))

        # การ์ด 3: สถานะเซนเซอร์จริง (ไม่จำลอง)
        sys_card = ctk.CTkFrame(bottom_cards, fg_color=C_CARD, border_width=1, border_color=C_BORDER, corner_radius=12)
        sys_card.grid(row=0, column=2, padx=(6, 0), sticky="nsew")
        ctk.CTkLabel(sys_card, text="SENSOR TELEMETRY", font=ctk.CTkFont(size=11, weight="bold"), text_color=C_MUTED).pack(pady=(10, 6))

        metric_box = ctk.CTkFrame(sys_card, fg_color=C_CARD_ALT, corner_radius=8)
        metric_box.pack(fill="x", padx=12, pady=2)
        ctk.CTkLabel(metric_box, text="ACTUAL DEPTH", font=ctk.CTkFont(size=9, weight="bold"), text_color=C_MUTED).pack(pady=(4, 0))
        self.lbl_depth_big = ctk.CTkLabel(metric_box, text="-- m", font=ctk.CTkFont(size=18, weight="bold"), text_color=C_MUTED)
        self.lbl_depth_big.pack(pady=(0, 4))

        self.lbl_batt = ctk.CTkLabel(sys_card, text="Battery: -- %", font=ctk.CTkFont(size=11, weight="bold"), text_color=C_MUTED)
        self.lbl_batt.pack(pady=(6, 2))
        self.batt_bar = ctk.CTkProgressBar(sys_card, width=140, height=10, corner_radius=5, progress_color="#334155", fg_color=C_BG)
        self.batt_bar.set(0.0)
        self.batt_bar.pack(pady=(0, 6))

        self.lbl_leak = ctk.CTkLabel(
            sys_card, text="  LEAK: --  ", fg_color=C_CARD_ALT, corner_radius=10,
            text_color=C_MUTED, font=ctk.CTkFont(size=11, weight="bold"), height=24
        )
        self.lbl_leak.pack(pady=(2, 10))

        # ==========================================
        # 3. ฝั่งขวา: 3 กราฟ + Sliders + Console Log
        # ==========================================
        right_col = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=C_BORDER)
        right_col.grid(row=1, column=1, padx=(8, 16), pady=14, sticky="nsew")

        # การ์ดกราฟ Real-Time
        graph_card = ctk.CTkFrame(right_col, fg_color=C_CARD, border_width=1, border_color=C_BORDER, corner_radius=12)
        graph_card.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(
            graph_card, text="REAL-TIME TELEMETRY PLOTS",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=C_MUTED
        ).pack(anchor="w", padx=14, pady=(10, 2))

        self.fig = Figure(figsize=(5.3, 4.1), dpi=96, facecolor=C_CARD)
        self.ax_wave = self.fig.add_subplot(311)
        self.ax_depth = self.fig.add_subplot(312)
        self.ax_pitch = self.fig.add_subplot(313)

        for ax, title, ylabel in [
            (self.ax_wave, "Flagellum Wave Command (deg)", "Angle"),
            (self.ax_depth, "Depth Tracking: Target vs Actual (m)", "Depth"),
            (self.ax_pitch, "IMU Pitch (deg) — Waiting for Sensor", "Pitch"),
        ]:
            ax.set_facecolor(C_BG)
            ax.set_title(title, color=C_TEXT, fontsize=8.5, fontweight="bold", pad=3)
            ax.set_ylabel(ylabel, color=C_MUTED, fontsize=7.5)
            ax.tick_params(colors=C_MUTED, labelsize=7)
            for spine in ax.spines.values():
                spine.set_color(C_BORDER)
            ax.grid(True, linestyle="--", alpha=0.25, color="#475569")

        self.line_wave, = self.ax_wave.plot([], [], color=C_ACCENT, linewidth=2.0)
        self.line_target, = self.ax_depth.plot([], [], color=C_WARN, linestyle="--", linewidth=1.6, label="Target")
        self.line_actual, = self.ax_depth.plot([], [], color=C_SUCCESS, linewidth=1.8, label="Actual (--)")
        self.ax_depth.legend(loc="upper right", fontsize=7, facecolor=C_CARD, edgecolor=C_BORDER, labelcolor=C_TEXT)
        self.line_pitch, = self.ax_pitch.plot([], [], color="#a78bfa", linewidth=1.8)

        self.fig.tight_layout(pad=1.0)
        self.canvas_plot = FigureCanvasTkAgg(self.fig, master=graph_card)
        self.canvas_plot.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=(0, 8))

        # การ์ด Slider ปรับค่าพารามิเตอร์
        ctrl_card = ctk.CTkFrame(right_col, fg_color=C_CARD, border_width=1, border_color=C_BORDER, corner_radius=12)
        ctrl_card.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(
            ctrl_card, text="WAVE & DEPTH PARAMETERS",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=C_MUTED
        ).pack(anchor="w", padx=14, pady=(10, 4))

        self.freq_slider, self.freq_val = self.add_slider(ctrl_card, "Frequency (Hz)", 0.2, 3.0, 1.0, "{:.2f}")
        self.amp_slider, self.amp_val = self.add_slider(ctrl_card, "Amplitude (deg)", 5, 45, 22, "{:.0f}°")
        self.phase_slider, self.phase_val = self.add_slider(ctrl_card, "Phase Offset (deg)", 0, 180, 90, "{:.0f}°")
        self.steer_slider, self.steer_val = self.add_slider(
            ctrl_card, "Steering (L- / R+)", -30, 30, 0, "{:.0f}°", extra_cb=self.on_steer_change
        )
        self.depth_slider, self.depth_val = self.add_slider(ctrl_card, "Target Depth (m)", 0.0, 1.0, 0.5, "{:.2f} m")

        btn_row = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=14, pady=(10, 12))
        btn_row.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            btn_row, text="Send Parameters", height=36, corner_radius=8,
            fg_color=C_ACCENT, hover_color=C_ACCENT_HOV, font=ctk.CTkFont(weight="bold"),
            command=self.send_parameters
        ).grid(row=0, column=0, padx=(0, 5), sticky="ew")

        self.btn_csv = ctk.CTkButton(
            btn_row, text="Start CSV Log", height=36, corner_radius=8,
            fg_color="#059669", hover_color="#047857", font=ctk.CTkFont(weight="bold"),
            command=self.toggle_csv_logging
        ).grid(row=0, column=1, padx=(5, 0), sticky="ew")

        # การ์ด Console Log
        log_card = ctk.CTkFrame(right_col, fg_color=C_CARD, border_width=1, border_color=C_BORDER, corner_radius=12)
        log_card.pack(fill="x")
        ctk.CTkLabel(
            log_card, text="COMMAND & EVENT LOG",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=C_MUTED
        ).pack(anchor="w", padx=14, pady=(8, 2))
        self.log_box = ctk.CTkTextbox(
            log_card, height=92, fg_color=C_BG, border_width=1, border_color=C_BORDER,
            text_color=C_TEAL, font=ctk.CTkFont(family="Consolas", size=11), corner_radius=8
        )
        self.log_box.pack(fill="x", padx=12, pady=(0, 10))
        self.log_box.configure(state="disabled")

    def log_event(self, message):
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{ts}] {message}\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def add_slider(self, parent, label_text, from_, to, default, fmt, extra_cb=None):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(4, 0))
        ctk.CTkLabel(row, text=label_text, font=ctk.CTkFont(size=12), text_color=C_TEXT).pack(side="left")
        val_label = ctk.CTkLabel(row, text=fmt.format(default), font=ctk.CTkFont(size=12, weight="bold"), text_color=C_TEAL)
        val_label.pack(side="right")

        def on_change(v):
            val_label.configure(text=fmt.format(v))
            if extra_cb:
                extra_cb(v)

        slider = ctk.CTkSlider(
            parent, from_=from_, to=to, command=on_change, height=16,
            button_color=C_ACCENT, button_hover_color=C_TEAL, progress_color=C_ACCENT, fg_color=C_BG
        )
        slider.set(default)
        slider.pack(fill="x", padx=14, pady=(2, 4))
        return slider, val_label

    def draw_compass(self, steer_deg):
        c = self.compass_canvas
        c.delete("all")
        cx, cy, r = 58, 58, 48
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=C_BG, outline=C_BORDER, width=2)
        c.create_oval(cx - r + 7, cy - r + 7, cx + r - 7, cy + r - 7, outline="#1e293b", width=1)
        c.create_line(cx, cy - r, cx, cy + r, fill="#1e293b", dash=(2, 2))
        c.create_line(cx - r, cy, cx + r, cy, fill="#1e293b", dash=(2, 2))
        c.create_text(cx, cy - r + 10, text="N", fill=C_MUTED, font=("Segoe UI", 8, "bold"))
        ang = math.radians(steer_deg - 90)
        x_tip = cx + (r - 13) * math.cos(ang)
        y_tip = cy + (r - 13) * math.sin(ang)
        x_tail = cx - 12 * math.cos(ang)
        y_tail = cy - 12 * math.sin(ang)
        c.create_line(x_tail, y_tail, x_tip, y_tip, fill=C_ACCENT, width=4, arrow="last")
        c.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill=C_TEAL, outline="")

    def on_steer_change(self, v):
        deg = int(v)
        self.draw_compass(deg)
        direction = "Center" if deg == 0 else ("Right" if deg > 0 else "Left")
        self.lbl_steer_deg.configure(text=f"{deg}°  •  {direction}")

    def update_sensor_ui(self):
        if self.actual_depth is not None:
            self.lbl_depth_big.configure(text=f"{self.actual_depth:.2f} m", text_color=C_TEAL)
        else:
            self.lbl_depth_big.configure(text="-- m", text_color=C_MUTED)

        if self.battery_pct is not None:
            self.lbl_batt.configure(text=f"Battery: {self.battery_pct}%", text_color=C_TEXT)
            self.batt_bar.set(max(0.0, min(1.0, self.battery_pct / 100.0)))
            self.batt_bar.configure(progress_color=C_SUCCESS if self.battery_pct > 25 else C_DANGER)
        else:
            self.lbl_batt.configure(text="Battery: -- %", text_color=C_MUTED)
            self.batt_bar.set(0.0)
            self.batt_bar.configure(progress_color="#334155")

        if self.leak_detected is not None:
            if self.leak_detected:
                self.lbl_leak.configure(text="  LEAK: DETECTED!  ", text_color=C_DANGER, fg_color="#3b1219")
            else:
                self.lbl_leak.configure(text="  LEAK: OK (DRY)  ", text_color=C_SUCCESS, fg_color="#0e2a22")
        else:
            self.lbl_leak.configure(text="  LEAK: --  ", text_color=C_MUTED, fg_color=C_CARD_ALT)

    def update_plots(self):
        self.t += 0.15
        freq = self.freq_slider.get()
        amp = self.amp_slider.get()
        phase_rad = math.radians(self.phase_slider.get())
        target_d = self.depth_slider.get()

        wave_val = amp * math.sin(2 * math.pi * freq * self.t + phase_rad)

        self.t_hist.append(self.t)
        self.wave_hist.append(wave_val)
        self.target_depth_hist.append(target_d)
        self.actual_depth_hist.append(self.actual_depth if self.actual_depth is not None else float("nan"))
        self.pitch_hist.append(self.imu_pitch if self.imu_pitch is not None else float("nan"))

        self.update_sensor_ui()

        t_list = list(self.t_hist)
        self.line_wave.set_data(t_list, list(self.wave_hist))
        self.ax_wave.set_xlim(max(0, self.t - 9), max(9, self.t + 0.5))
        self.ax_wave.set_ylim(-50, 50)

        self.line_target.set_data(t_list, list(self.target_depth_hist))
        self.line_actual.set_data(t_list, list(self.actual_depth_hist))
        self.ax_depth.set_xlim(max(0, self.t - 9), max(9, self.t + 0.5))
        self.ax_depth.set_ylim(-0.05, 1.1)

        self.line_pitch.set_data(t_list, list(self.pitch_hist))
        self.ax_pitch.set_xlim(max(0, self.t - 9), max(9, self.t + 0.5))
        self.ax_pitch.set_ylim(-10, 10)

        self.canvas_plot.draw_idle()
        self.after(150, self.update_plots)

    def bind_keyboard(self):
        self.bind("<KeyPress-w>", lambda e: self.on_key_cmd("W"))
        self.bind("<KeyPress-s>", lambda e: self.on_key_cmd("S"))
        self.bind("<KeyPress-a>", lambda e: self.on_key_cmd("A"))
        self.bind("<KeyPress-d>", lambda e: self.on_key_cmd("D"))
        self.bind("<space>", lambda e: self.emergency_surface())

    def on_key_cmd(self, key):
        if key == "W":
            self.freq_slider.set(min(3.0, self.freq_slider.get() + 0.2))
            self.freq_val.configure(text=f"{self.freq_slider.get():.2f}")
        elif key == "S":
            self.freq_slider.set(max(0.2, self.freq_slider.get() - 0.2))
            self.freq_val.configure(text=f"{self.freq_slider.get():.2f}")
        elif key == "A":
            new_s = max(-30, self.steer_slider.get() - 5)
            self.steer_slider.set(new_s)
            self.steer_val.configure(text=f"{new_s:.0f}°")
            self.on_steer_change(new_s)
        elif key == "D":
            new_s = min(30, self.steer_slider.get() + 5)
            self.steer_slider.set(new_s)
            self.steer_val.configure(text=f"{new_s:.0f}°")
            self.on_steer_change(new_s)
        self.send_parameters()

    def toggle_stream(self):
        if not self.is_streaming:
            self.stream_url = self.url_entry.get().strip()
            self.is_streaming = True
            self.btn_connect.configure(text="Disconnect", fg_color=C_DANGER, hover_color=C_DANGER_HOV)
            self.status_badge.configure(text="  ● CONNECTING...  ", text_color=C_WARN, fg_color="#2a1d12")
            self.log_event(f"Connecting to {self.stream_url}")
            threading.Thread(target=self.video_loop, daemon=True).start()
        else:
            self.stop_stream()

    def stop_stream(self):
        self.is_streaming = False
        if self.is_recording:
            self.toggle_record()
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        self.btn_connect.configure(text="Connect Camera", fg_color=C_ACCENT, hover_color=C_ACCENT_HOV)
        self.status_badge.configure(text="  ● CAM DISCONNECTED  ", text_color=C_WARN, fg_color="#2a1d12")
        self.video_label.configure(image="", text="NO VIDEO SIGNAL\n\nกด Connect Camera เพื่อเชื่อมต่อภาพสดจาก ESP32-CAM")
        self.log_event("Camera disconnected.")

    def video_loop(self):
        self.cap = cv2.VideoCapture(self.stream_url)
        if not self.cap.isOpened():
            self.after(0, lambda: self.log_event("ERROR: Cannot open camera stream."))
            self.after(0, self.stop_stream)
            return

        self.after(0, lambda: self.status_badge.configure(text="  ● LIVE STREAM  ", text_color=C_SUCCESS, fg_color="#0e2a22"))
        self.after(0, lambda: self.log_event("Camera stream connected."))

        while self.is_streaming:
            ret, frame = self.cap.read()
            if not ret:
                time.sleep(0.04)
                continue
            if self.is_recording and self.video_writer is not None:
                self.video_writer.write(frame)
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(frame_rgb)
            ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(680, 440))
            self.after(0, lambda i=ctk_img: self.video_label.configure(image=i, text=""))

    def toggle_record(self):
        if not self.is_recording:
            if not self.is_streaming:
                self.log_event("Connect camera before recording.")
                return
            filename = os.path.join("videos", f"robot_video_{datetime.now().strftime('%Y%m%d_%H%M%S')}.avi")
            fourcc = cv2.VideoWriter_fourcc(*"XVID")
            self.video_writer = cv2.VideoWriter(filename, fourcc, 15.0, (640, 480))
            self.is_recording = True
            self.btn_record.configure(text="■ Stop Rec", fg_color=C_DANGER, hover_color=C_DANGER_HOV)
            self.log_event(f"Recording started -> {filename}")
        else:
            self.is_recording = False
            if self.video_writer is not None:
                self.video_writer.release()
                self.video_writer = None
            self.btn_record.configure(text="● Record", fg_color=C_CARD_ALT, hover_color="#991b1b")
            self.log_event("Video saved.")

    def send_parameters(self):
        freq = round(self.freq_slider.get(), 2)
        amp = int(self.amp_slider.get())
        phase = int(self.phase_slider.get())
        steer = int(self.steer_slider.get())
        target_depth = round(self.depth_slider.get(), 2)
        cmd = f"CMD,{freq},{amp},{phase},{steer},{target_depth}"
        self.log_event(f"SEND -> {cmd}")

        if self.is_logging_csv and self.csv_writer is not None:
            self.csv_writer.writerow([
                datetime.now().isoformat(),
                freq, amp, phase, steer, target_depth,
                "" if self.actual_depth is None else round(self.actual_depth, 3),
                "" if self.imu_pitch is None else round(self.imu_pitch, 2),
                "" if self.imu_roll is None else round(self.imu_roll, 2),
                "" if self.battery_pct is None else self.battery_pct,
                "" if self.leak_detected is None else int(self.leak_detected),
            ])
            self.csv_file.flush()

    def toggle_csv_logging(self):
        if not self.is_logging_csv:
            filename = os.path.join("logs", f"telemetry_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
            self.csv_file = open(filename, mode="w", newline="", encoding="utf-8")
            self.csv_writer = csv.writer(self.csv_file)
            self.csv_writer.writerow([
                "timestamp", "freq_hz", "amp_deg", "phase_deg", "steer_deg", "target_depth_m",
                "actual_depth_m", "imu_pitch", "imu_roll", "battery_pct", "leak_flag"
            ])
            self.is_logging_csv = True
            self.btn_csv.configure(text="Stop CSV Log", fg_color=C_DANGER, hover_color=C_DANGER_HOV)
            self.log_event(f"CSV logging -> {filename}")
        else:
            self.is_logging_csv = False
            if self.csv_file is not None:
                self.csv_file.close()
                self.csv_file = None
            self.btn_csv.configure(text="Start CSV Log", fg_color="#059669", hover_color="#047857")
            self.log_event("CSV logging stopped.")

    def emergency_surface(self):
        self.freq_slider.set(0.2)
        self.depth_slider.set(0.0)
        self.steer_slider.set(0)
        self.freq_val.configure(text="0.20")
        self.depth_val.configure(text="0.00 m")
        self.steer_val.configure(text="0°")
        self.on_steer_change(0)
        self.status_badge.configure(text="  ● EMERGENCY STOP  ", text_color=C_DANGER, fg_color="#3b1219")
        self.log_event("EMERGENCY SURFACE triggered!")

    def on_closing(self):
        self.is_streaming = False
        if self.video_writer is not None:
            self.video_writer.release()
        if self.cap is not None:
            self.cap.release()
        if self.csv_file is not None:
            self.csv_file.close()
        self.destroy()


if __name__ == "__main__":
    app = UnderwaterRobotDashboard()
    app.mainloop()
