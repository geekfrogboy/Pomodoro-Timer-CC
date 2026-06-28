#!/usr/bin/env python3
"""
桌面番茄钟 — Pomodoro Timer
A clean, modern desktop Pomodoro timer built with tkinter.
Features: circular progress ring, work/break cycles, notifications, session tracking, always-on-top.
"""

import tkinter as tk
from tkinter import ttk, messagebox
import math
import time
import threading
import winsound
import json
import os
from pathlib import Path

# ── Constants ──────────────────────────────────────────────────────────────

SETTINGS_FILE = Path(__file__).parent / "pomodoro_settings.json"

# Colors — fresh green nature palette
BG_COLOR = "#f5faf0"
SURFACE_COLOR = "#ffffff"
TEXT_COLOR = "#3a5a2e"
PRIMARY_COLOR = "#7daf66"      # olive green — work
ACCENT_COLOR = "#bbee92"       # light green — short break
LONG_BREAK_COLOR = "#8bd6c1"   # mint — long break
RING_BG = "#e0ecda"
BUTTON_BG = "#e8f0e2"
BUTTON_HOVER = "#d0e8c4"
BUTTON_ACTIVE = "#b8d8a8"
DISABLED_COLOR = "#c0c8b8"

# Fonts
FONT_TITLE = ("Segoe UI", 11, "bold")
FONT_TIMER = ("Segoe UI", 52, "bold")
FONT_SESSION = ("Segoe UI", 13, "bold")
FONT_BUTTON = ("Segoe UI", 10)
FONT_SMALL = ("Segoe UI", 9)

# Timing (seconds)
DEFAULT_WORK = 25 * 60
DEFAULT_SHORT_BREAK = 5 * 60
DEFAULT_LONG_BREAK = 15 * 60
LONG_BREAK_INTERVAL = 4  # every 4 work sessions


# ── Settings ───────────────────────────────────────────────────────────────

def load_settings():
    defaults = {
        "work": DEFAULT_WORK,
        "short_break": DEFAULT_SHORT_BREAK,
        "long_break": DEFAULT_LONG_BREAK,
        "always_on_top": True,
        "sound_enabled": True,
    }
    try:
        if SETTINGS_FILE.exists():
            data = json.loads(SETTINGS_FILE.read_text("utf-8"))
            defaults.update(data)
    except Exception:
        pass
    return defaults


def save_settings(s):
    try:
        SETTINGS_FILE.write_text(json.dumps(s, indent=2, ensure_ascii=False), "utf-8")
    except Exception:
        pass


# ── Main Application ───────────────────────────────────────────────────────

class PomodoroApp:
    def __init__(self, root):
        self.root = root
        self.settings = load_settings()

        # State
        self.work_duration = self.settings["work"]
        self.short_break_duration = self.settings["short_break"]
        self.long_break_duration = self.settings["long_break"]
        self.always_on_top = self.settings["always_on_top"]
        self.sound_enabled = self.settings["sound_enabled"]

        self.current_seconds = self.work_duration
        self.total_seconds = self.work_duration
        self.running = False
        self.paused = False
        self.current_session = 0          # completed work sessions
        self.mode = "work"                # "work" | "short_break" | "long_break"
        self.after_id = None

        # Window setup
        self._setup_window()
        self._build_ui()
        self._draw_ring()
        self._update_display()

    # ── Window ──────────────────────────────────────────────────────────

    def _setup_window(self):
        self.root.title("番茄钟 — Pomodoro Timer")
        self.root.geometry("380x520")
        self.root.resizable(False, False)
        self.root.configure(bg=BG_COLOR)
        self.root.attributes("-topmost", self.always_on_top)

        # Center on screen
        self.root.update_idletasks()
        w, h = 380, 520
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.root.geometry(f"{w}x{h}+{x}+{y}")

        # Set app icon (emoji-based fallback)
        try:
            self.root.iconbitmap(default="tomato.ico")
        except Exception:
            pass

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── UI Build ────────────────────────────────────────────────────────

    def _build_ui(self):
        # Main frame
        main = tk.Frame(self.root, bg=BG_COLOR)
        main.pack(fill="both", expand=True, padx=20, pady=20)

        # ── Top bar: mode label + settings gear ──
        top_bar = tk.Frame(main, bg=BG_COLOR)
        top_bar.pack(fill="x", pady=(0, 8))

        self.mode_label = tk.Label(
            top_bar, text="🍅 专注工作",
            font=FONT_TITLE, fg=PRIMARY_COLOR, bg=BG_COLOR
        )
        self.mode_label.pack(side="left")

        settings_btn = tk.Label(
            top_bar, text="⚙", font=("Segoe UI", 14),
            fg=TEXT_COLOR, bg=BG_COLOR, cursor="hand2"
        )
        settings_btn.pack(side="right")
        settings_btn.bind("<Button-1>", self._open_settings)

        always_top_btn = tk.Label(
            top_bar, text="📌" if self.always_on_top else "📍",
            font=("Segoe UI", 13),
            fg=TEXT_COLOR, bg=BG_COLOR, cursor="hand2"
        )
        always_top_btn.pack(side="right", padx=(0, 6))
        always_top_btn.bind("<Button-1>", self._toggle_always_on_top)
        self.always_top_btn = always_top_btn

        # ── Canvas: circular progress ring + timer ──
        canvas_frame = tk.Frame(main, bg=BG_COLOR)
        canvas_frame.pack(pady=(8, 12))

        self.canvas = tk.Canvas(
            canvas_frame, width=280, height=280,
            bg=BG_COLOR, highlightthickness=0
        )
        self.canvas.pack()

        # Timer text (on canvas)
        self.timer_text = self.canvas.create_text(
            140, 132, text="25:00", font=FONT_TIMER, fill=TEXT_COLOR
        )

        # Session indicator text (on canvas)
        self.session_text = self.canvas.create_text(
            140, 176, text="", font=FONT_SESSION, fill=PRIMARY_COLOR
        )

        # ── Controls ──
        btn_frame = tk.Frame(main, bg=BG_COLOR)
        btn_frame.pack(pady=(4, 10))

        self.start_pause_btn = self._make_button(
            btn_frame, "▶  开始", self._toggle_start_pause, width=11
        )
        self.start_pause_btn.pack(side="left", padx=4)

        self.reset_btn = self._make_button(
            btn_frame, "↺  重置", self._reset, width=11
        )
        self.reset_btn.pack(side="left", padx=4)

        # ── Skip button ──
        skip_frame = tk.Frame(main, bg=BG_COLOR)
        skip_frame.pack(fill="x", pady=(0, 8))
        self.skip_btn = self._make_button(
            skip_frame, "⏭  跳过", self._skip_session, width=28
        )
        self.skip_btn.pack()

        # ── Stats bar ──
        stats_frame = tk.Frame(main, bg=SURFACE_COLOR)
        stats_frame.pack(fill="x", pady=(4, 0))
        stats_frame.configure(height=44)

        stats_inner = tk.Frame(stats_frame, bg=SURFACE_COLOR)
        stats_inner.pack(expand=True, fill="both", padx=14, pady=6)

        tk.Label(
            stats_inner, text="🍅", font=("Segoe UI", 14),
            bg=SURFACE_COLOR, fg=PRIMARY_COLOR
        ).pack(side="left")

        self.stats_label = tk.Label(
            stats_inner, text="已完成 0 个番茄",
            font=FONT_SMALL, fg=TEXT_COLOR, bg=SURFACE_COLOR
        )
        self.stats_label.pack(side="left", padx=(6, 0))

        # Progress bar
        self.progress_bar = ttk.Progressbar(
            main, mode="determinate", length=340, style="Pomodoro.Horizontal.TProgressbar"
        )
        self.progress_bar.pack(pady=(10, 0))
        self.progress_bar["maximum"] = self.total_seconds
        self.progress_bar["value"] = self.total_seconds

        # Style the progress bar
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Pomodoro.Horizontal.TProgressbar",
            background=PRIMARY_COLOR, troughcolor=RING_BG,
            borderwidth=0, lightcolor=PRIMARY_COLOR, darkcolor=PRIMARY_COLOR
        )

    def _make_button(self, parent, text, command, width=None):
        """Custom flat button with hover effect."""
        btn = tk.Label(
            parent, text=text, font=FONT_BUTTON,
            bg=BUTTON_BG, fg=TEXT_COLOR,
            padx=16, pady=8, cursor="hand2",
            width=width,
        )
        btn.configure(
            borderwidth=0, highlightthickness=0, relief="flat"
        )
        btn.bind("<Enter>", lambda e: btn.configure(bg=BUTTON_HOVER))
        btn.bind("<Leave>", lambda e: btn.configure(bg=BUTTON_BG))
        btn.bind("<Button-1>", lambda e: (btn.configure(bg=BUTTON_ACTIVE), command()))
        btn.bind("<ButtonRelease-1>", lambda e: btn.configure(bg=BUTTON_HOVER))
        return btn

    # ── Drawing ─────────────────────────────────────────────────────────

    def _draw_ring(self, progress=None):
        """Draw (or update) the circular progress ring."""
        self.canvas.delete("ring")

        cx, cy, r = 140, 140, 110
        width = 8

        if progress is None:
            progress = 1.0

        # Background ring
        self.canvas.create_oval(
            cx - r, cy - r, cx + r, cy + r,
            outline=RING_BG, width=width, tags="ring"
        )

        if progress > 0:
            # Pick color based on mode
            color = {
                "work": PRIMARY_COLOR,
                "short_break": ACCENT_COLOR,
                "long_break": LONG_BREAK_COLOR,
            }[self.mode]

            angle = progress * 360.0
            # tkinter arcs go counter-clockwise from 3 o'clock; we want clockwise from 12 o'clock
            start = 90  # 12 o'clock
            extent = -angle  # negative = clockwise

            self.canvas.create_arc(
                cx - r, cy - r, cx + r, cy + r,
                start=start, extent=extent,
                outline=color, width=width,
                style="arc", tags="ring"
            )


    def _update_display(self):
        """Refresh timer display, progress ring, progress bar, mode label."""
        mins, secs = divmod(self.current_seconds, 60)
        self.canvas.itemconfig(self.timer_text, text=f"{mins:02d}:{secs:02d}")

        progress = self.current_seconds / self.total_seconds if self.total_seconds > 0 else 0
        self._draw_ring(progress)

        self.progress_bar["value"] = self.total_seconds - self.current_seconds
        self.progress_bar["maximum"] = self.total_seconds

        # Mode label
        mode_text = {
            "work": "🍅 专注工作",
            "short_break": "☕ 短休息",
            "long_break": "🌴 长休息",
        }[self.mode]

        mode_color = {
            "work": PRIMARY_COLOR,
            "short_break": ACCENT_COLOR,
            "long_break": LONG_BREAK_COLOR,
        }[self.mode]

        self.mode_label.config(text=mode_text, fg=mode_color)
        self.canvas.itemconfig(self.session_text, fill=mode_color)

        # Session counter
        self.canvas.itemconfig(
            self.session_text,
            text=f"第 {self.current_session + 1} 个番茄" if self.mode == "work" else ""
        )
        self.stats_label.config(text=f"已完成 {self.current_session} 个番茄")

        # Button label
        if self.running and not self.paused:
            self.start_pause_btn.config(text="⏸  暂停")
        elif self.running and self.paused:
            self.start_pause_btn.config(text="▶  继续")
        else:
            self.start_pause_btn.config(text="▶  开始")

        # Progress bar color
        color = mode_color
        style = ttk.Style()
        style.configure(
            "Pomodoro.Horizontal.TProgressbar",
            background=color, troughcolor=RING_BG,
            borderwidth=0, lightcolor=color, darkcolor=color
        )

    # ── Timer Logic ─────────────────────────────────────────────────────

    def _toggle_start_pause(self):
        if not self.running:
            self.running = True
            self.paused = False
            self._tick()
        elif self.running and not self.paused:
            self.paused = True
            if self.after_id:
                self.root.after_cancel(self.after_id)
                self.after_id = None
        elif self.running and self.paused:
            self.paused = False
            self._tick()
        self._update_display()

    def _tick(self):
        if not self.running or self.paused:
            return

        if self.current_seconds > 0:
            self.current_seconds -= 1
            self._update_display()
            self.after_id = self.root.after(1000, self._tick)
        else:
            self._on_timer_end()

    def _on_timer_end(self):
        """Called when the countdown reaches 0."""
        self.running = False
        self.paused = False

        if self.sound_enabled:
            self._play_sound()

        if self.mode == "work":
            self.current_session += 1
            if self.current_session % LONG_BREAK_INTERVAL == 0:
                self._switch_mode("long_break")
            else:
                self._switch_mode("short_break")
            self._flash_notification(f"🍅 番茄完成！已完成 {self.current_session} 个", "休息一下吧 ~")
        else:
            self._switch_mode("work")
            self._flash_notification("休息结束！", "开始新的番茄吧 💪")

        self._update_display()

    def _switch_mode(self, mode):
        self.mode = mode
        if mode == "work":
            self.total_seconds = self.work_duration
        elif mode == "short_break":
            self.total_seconds = self.short_break_duration
        elif mode == "long_break":
            self.total_seconds = self.long_break_duration
        self.current_seconds = self.total_seconds
        self.progress_bar["maximum"] = self.total_seconds
        self.progress_bar["value"] = 0

    def _skip_session(self):
        """Skip current session — go to the next phase."""
        if self.running:
            if self.after_id:
                self.root.after_cancel(self.after_id)
                self.after_id = None
            self.running = False
            self.paused = False

        if self.mode == "work":
            # Skipping work → go to next break but don't count it
            if (self.current_session + 1) % LONG_BREAK_INTERVAL == 0:
                self._switch_mode("long_break")
            else:
                self._switch_mode("short_break")
        else:
            self._switch_mode("work")

        self._update_display()

    def _reset(self):
        """Reset current session to its beginning."""
        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        self.running = False
        self.paused = False
        self.current_seconds = self.total_seconds
        self.progress_bar["value"] = 0
        self._update_display()

    # ── Sound ───────────────────────────────────────────────────────────

    def _play_sound(self):
        """Play a completion sound using winsound (Windows)."""
        threading.Thread(target=self._sound_thread, daemon=True).start()

    def _sound_thread(self):
        try:
            # Play a three-tone chime
            for freq in (880, 1100, 1320):
                winsound.Beep(freq, 180)
                time.sleep(0.06)
        except Exception:
            pass

    # ── Notifications ───────────────────────────────────────────────────

    def _flash_notification(self, title, subtitle):
        """Show a small floating notification window that auto-fades."""
        try:
            noti = tk.Toplevel(self.root)
            noti.title("")
            noti.overrideredirect(True)
            noti.configure(bg=SURFACE_COLOR)
            noti.attributes("-topmost", True)

            # Position near bottom-right of main window
            rx = self.root.winfo_x() + self.root.winfo_width() // 2
            ry = self.root.winfo_y() + self.root.winfo_height() - 80
            noti.geometry(f"260x70+{rx-130}+{ry}")

            # Rounded-rectangle effect via frame with border
            inner = tk.Frame(noti, bg=BUTTON_BG)
            inner.pack(fill="both", expand=True, padx=2, pady=2)
            inner.configure(bg=SURFACE_COLOR)

            tk.Label(
                inner, text=title, font=("Segoe UI", 11, "bold"),
                fg=PRIMARY_COLOR, bg=SURFACE_COLOR
            ).pack(pady=(10, 0))

            tk.Label(
                inner, text=subtitle, font=("Segoe UI", 9),
                fg=TEXT_COLOR, bg=SURFACE_COLOR
            ).pack(pady=(0, 8))

            # Auto-dismiss after 3 seconds
            noti.after(3000, noti.destroy)
        except Exception:
            pass

    # ── Always on Top ───────────────────────────────────────────────────

    def _toggle_always_on_top(self, event=None):
        self.always_on_top = not self.always_on_top
        self.root.attributes("-topmost", self.always_on_top)
        self.always_top_btn.config(text="📌" if self.always_on_top else "📍")
        self.settings["always_on_top"] = self.always_on_top
        save_settings(self.settings)

    # ── Settings Dialog ─────────────────────────────────────────────────

    def _open_settings(self, event=None):
        dialog = tk.Toplevel(self.root)
        dialog.title("设置 — Settings")
        dialog.geometry("320x320")
        dialog.resizable(False, False)
        dialog.configure(bg=BG_COLOR)
        dialog.transient(self.root)
        dialog.grab_set()

        # Center on parent
        dialog.update_idletasks()
        px = self.root.winfo_x() + self.root.winfo_width() // 2 - 160
        py = self.root.winfo_y() + self.root.winfo_height() // 2 - 160
        dialog.geometry(f"+{px}+{py}")

        # ── Build form ──
        content = tk.Frame(dialog, bg=BG_COLOR)
        content.pack(fill="both", expand=True, padx=24, pady=20)

        tk.Label(
            content, text="⚙  番茄钟设置", font=FONT_TITLE, fg=TEXT_COLOR, bg=BG_COLOR
        ).pack(anchor="w", pady=(0, 16))

        # Work duration
        work_var = tk.StringVar(value=str(self.work_duration // 60))
        self._setting_row(content, "🍅 工作时长 (分钟)", work_var)

        # Short break
        short_var = tk.StringVar(value=str(self.short_break_duration // 60))
        self._setting_row(content, "☕ 短休息 (分钟)", short_var)

        # Long break
        long_var = tk.StringVar(value=str(self.long_break_duration // 60))
        self._setting_row(content, "🌴 长休息 (分钟)", long_var)

        # Sound toggle
        sound_var = tk.BooleanVar(value=self.sound_enabled)
        sound_check = tk.Checkbutton(
            content, text="🔔 启用提示音", variable=sound_var,
            font=FONT_SMALL, fg=TEXT_COLOR, bg=BG_COLOR,
            selectcolor=SURFACE_COLOR, activebackground=BG_COLOR,
            activeforeground=TEXT_COLOR,
        )
        sound_check.pack(anchor="w", pady=(6, 0))

        # Save button
        def save():
            try:
                w = int(work_var.get())
                s = int(short_var.get())
                l = int(long_var.get())
                if w < 1 or s < 1 or l < 1:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("无效输入", "请输入大于 0 的整数分钟数。", parent=dialog)
                return

            self.work_duration = w * 60
            self.short_break_duration = s * 60
            self.long_break_duration = l * 60
            self.sound_enabled = sound_var.get()

            self.settings["work"] = self.work_duration
            self.settings["short_break"] = self.short_break_duration
            self.settings["long_break"] = self.long_break_duration
            self.settings["sound_enabled"] = self.sound_enabled
            save_settings(self.settings)

            # Reset to new work duration
            if self.mode == "work":
                self.total_seconds = self.work_duration
            elif self.mode == "short_break":
                self.total_seconds = self.short_break_duration
            elif self.mode == "long_break":
                self.total_seconds = self.long_break_duration

            self._reset()
            dialog.destroy()

        save_btn = self._make_button(content, "💾  保存", save, width=28)
        save_btn.pack(pady=(16, 0))

    def _setting_row(self, parent, label_text, var):
        row = tk.Frame(parent, bg=BG_COLOR)
        row.pack(fill="x", pady=4)

        tk.Label(
            row, text=label_text, font=FONT_SMALL,
            fg=TEXT_COLOR, bg=BG_COLOR, width=18, anchor="w"
        ).pack(side="left")

        entry = tk.Entry(
            row, textvariable=var, font=FONT_SMALL,
            bg=SURFACE_COLOR, fg=TEXT_COLOR, insertbackground=TEXT_COLOR,
            width=8, justify="center", relief="flat",
            highlightthickness=1, highlightbackground=RING_BG,
            highlightcolor=PRIMARY_COLOR,
        )
        entry.pack(side="left", padx=(8, 0))

    # ── Close ───────────────────────────────────────────────────────────

    def _on_close(self):
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.root.destroy()


# ── Entry Point ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    root = tk.Tk()
    app = PomodoroApp(root)
    root.mainloop()
