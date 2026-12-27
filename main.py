"""Auto Clicker gọn nhẹ cho Windows với Random Delay và Global Hotkey."""

from __future__ import annotations

import json
import random
import sys
import threading
import tkinter as tk
from dataclasses import asdict, dataclass
from pathlib import Path
from tkinter import messagebox
from typing import Optional

from pynput import keyboard, mouse

# Bảng màu Dark Mode tối giản (phong cách Discord)
BG_DEEP = "#1e1f22"
BG_CARD = "#2b2d31"
BG_SURFACE = "#313338"
BORDER = "#3f4147"
TEXT_PRIMARY = "#f2f3f5"
TEXT_MUTED = "#949ba4"
ACCENT = "#5865f2"
ACCENT_ACTIVE = "#4752c4"
SUCCESS = "#23a55a"
DANGER = "#da373c"
WARNING = "#f0b232"

CONFIG_FILENAME = "config.json"


def get_app_dir() -> Path:
    """Trả về thư mục chứa file .exe (khi đã đóng gói) hoặc main.py."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


@dataclass
class AppConfig:
    delay_min_ms: int = 80
    delay_max_ms: int = 180
    button: str = "left"  # left | right | middle
    click_type: str = "single"  # single | double
    position_mode: str = "current"  # current | fixed
    pos_x: int = 0
    pos_y: int = 0
    repeat_mode: str = "infinite"  # infinite | count
    repeat_count: int = 10
    hotkey: str = "f6"

    @classmethod
    def from_dict(cls, data: dict) -> "AppConfig":
        valid_buttons = {"left", "right", "middle"}
        valid_click_types = {"single", "double"}
        valid_pos_modes = {"current", "fixed"}
        valid_repeat_modes = {"infinite", "count"}

        def safe_int(val, default: int, minimum: int = 0) -> int:
            try:
                parsed = int(val)
                return max(minimum, parsed)
            except (TypeError, ValueError):
                return default

        delay_min = safe_int(data.get("delay_min_ms"), 80, 0)
        delay_max = safe_int(data.get("delay_max_ms"), 180, delay_min)
        button = str(data.get("button", "left")).lower()
        click_type = str(data.get("click_type", "single")).lower()
        pos_mode = str(data.get("position_mode", "current")).lower()
        repeat_mode = str(data.get("repeat_mode", "infinite")).lower()
        hotkey = str(data.get("hotkey", "f6")).strip().lower() or "f6"

        return cls(
            delay_min_ms=delay_min,
            delay_max_ms=delay_max,
            button=button if button in valid_buttons else "left",
            click_type=click_type if click_type in valid_click_types else "single",
            position_mode=pos_mode if pos_mode in valid_pos_modes else "current",
            pos_x=safe_int(data.get("pos_x"), 0, 0),
            pos_y=safe_int(data.get("pos_y"), 0, 0),
            repeat_mode=repeat_mode if repeat_mode in valid_repeat_modes else "infinite",
            repeat_count=safe_int(data.get("repeat_count"), 10, 1),
            hotkey=hotkey,
        )


def load_config(config_path: Optional[Path] = None) -> AppConfig:
    path = config_path or (get_app_dir() / CONFIG_FILENAME)
    if not path.exists():
        return AppConfig()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return AppConfig.from_dict(raw)
    except (OSError, json.JSONDecodeError):
        pass
    return AppConfig()


def save_config(cfg: AppConfig, config_path: Optional[Path] = None) -> None:
    path = config_path or (get_app_dir() / CONFIG_FILENAME)
    try:
        path.write_text(
            json.dumps(asdict(cfg), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass


def parse_delay_bounds(min_text: str, max_text: str) -> tuple[int, int]:
    """Kiểm tra và trả về (min_ms, max_ms) hợp lệ."""
    try:
        min_ms = int(min_text.strip())
        max_ms = int(max_text.strip())
    except ValueError as exc:
        raise ValueError("Delay Min và Delay Max phải là số nguyên (ms).") from exc

    if min_ms < 0 or max_ms < 0:
        raise ValueError("Delay không được nhỏ hơn 0 ms.")
    if min_ms > max_ms:
        raise ValueError("Delay Min không được lớn hơn Delay Max.")
    return min_ms, max_ms


def format_key_name(key: keyboard.Key | keyboard.KeyCode) -> Optional[str]:
    """Chuẩn hóa phím từ pynput về tên ngắn chữ thường (ví dụ: 'f6', 'a', 'space')."""
    if isinstance(key, keyboard.Key):
        return key.name.lower() if key.name else None
    if isinstance(key, keyboard.KeyCode):
        if key.char:
            return key.char.lower()
        if key.vk is not None:
            return f"vk_{key.vk}"
    return None


def display_key_name(hotkey: str) -> str:
    return hotkey.upper()


class AutoClickerApp:
    """Ứng dụng GUI Auto Clicker chạy đa luồng."""

    BUTTON_MAP = {
        "left": mouse.Button.left,
        "right": mouse.Button.right,
        "middle": mouse.Button.middle,
    }

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Auto Clicker")
        self.root.geometry("420x525")
        self.root.resizable(False, False)
        self.root.configure(bg=BG_DEEP)

        self.config = load_config()
        self.mouse_ctrl = mouse.Controller()

        self._running = False
        self._stop_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None
        self._click_count = 0
        self._listener_mode = "hotkey"  # hotkey | set_hotkey | pick_pos
        self._key_listener: Optional[keyboard.Listener] = None

        self._init_vars()
        self._build_ui()
        self._sync_field_states()
        self._start_key_listener()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _init_vars(self) -> None:
        self.var_delay_min = tk.StringVar(value=str(self.config.delay_min_ms))
        self.var_delay_max = tk.StringVar(value=str(self.config.delay_max_ms))
        self.var_button = tk.StringVar(value=self.config.button)
        self.var_click_type = tk.StringVar(value=self.config.click_type)
        self.var_pos_mode = tk.StringVar(value=self.config.position_mode)
        self.var_pos_x = tk.StringVar(value=str(self.config.pos_x))
        self.var_pos_y = tk.StringVar(value=str(self.config.pos_y))
        self.var_repeat_mode = tk.StringVar(value=self.config.repeat_mode)
        self.var_repeat_count = tk.StringVar(value=str(self.config.repeat_count))
        self.var_hotkey = tk.StringVar(value=self.config.hotkey)
        self.var_status = tk.StringVar(value="ĐÃ DỪNG")
        self.var_count = tk.StringVar(value="0")
        self.var_hint = tk.StringVar(
            value=f"Nhấn {display_key_name(self.config.hotkey)} để Bật / Tắt ở bất kỳ đâu."
        )

    def _make_card(self, parent: tk.Widget, title: str) -> tk.Frame:
        outer = tk.Frame(parent, bg=BG_CARD, highlightbackground=BORDER, highlightthickness=1)
        outer.pack(fill="x", padx=14, pady=(0, 10))
        tk.Label(
            outer,
            text=title,
            bg=BG_CARD,
            fg=TEXT_MUTED,
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        ).pack(fill="x", padx=12, pady=(8, 4))
        body = tk.Frame(outer, bg=BG_CARD)
        body.pack(fill="x", padx=12, pady=(0, 10))
        return body

    def _make_entry(self, parent: tk.Widget, var: tk.StringVar, width: int = 8) -> tk.Entry:
        return tk.Entry(
            parent,
            textvariable=var,
            width=width,
            bg=BG_DEEP,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            relief="flat",
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            highlightthickness=1,
            font=("Segoe UI", 9),
            justify="center",
        )

    def _make_radio(
        self,
        parent: tk.Widget,
        text: str,
        var: tk.StringVar,
        value: str,
        command=None,
    ) -> tk.Radiobutton:
        return tk.Radiobutton(
            parent,
            text=text,
            variable=var,
            value=value,
            command=command,
            bg=BG_CARD,
            fg=TEXT_PRIMARY,
            activebackground=BG_CARD,
            activeforeground=TEXT_PRIMARY,
            selectcolor=BG_DEEP,
            font=("Segoe UI", 9),
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        )

    def _build_ui(self) -> None:
        # Thanh tiêu đề & trạng thái
        header = tk.Frame(self.root, bg=BG_DEEP)
        header.pack(fill="x", padx=14, pady=(12, 10))

        title_col = tk.Frame(header, bg=BG_DEEP)
        title_col.pack(side="left", fill="x", expand=True)
        tk.Label(
            title_col,
            text="Auto Clicker",
            bg=BG_DEEP,
            fg=TEXT_PRIMARY,
            font=("Segoe UI", 14, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            title_col,
            text="Random Delay • Global Hotkey",
            bg=BG_DEEP,
            fg=TEXT_MUTED,
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(fill="x")

        self.status_badge = tk.Label(
            header,
            textvariable=self.var_status,
            bg=DANGER,
            fg=TEXT_PRIMARY,
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=4,
        )
        self.status_badge.pack(side="right", pady=2)

        # Card 1: Random Delay
        c_delay = self._make_card(self.root, "RANDOM DELAY (MS)")
        tk.Label(c_delay, text="Min:", bg=BG_CARD, fg=TEXT_PRIMARY, font=("Segoe UI", 9)).pack(
            side="left"
        )
        self._make_entry(c_delay, self.var_delay_min, width=8).pack(side="left", padx=(6, 18), ipady=3)
        tk.Label(c_delay, text="Max:", bg=BG_CARD, fg=TEXT_PRIMARY, font=("Segoe UI", 9)).pack(
            side="left"
        )
        self._make_entry(c_delay, self.var_delay_max, width=8).pack(side="left", padx=(6, 8), ipady=3)
        tk.Label(c_delay, text="ms", bg=BG_CARD, fg=TEXT_MUTED, font=("Segoe UI", 9)).pack(side="left")

        # Card 2: Tùy chọn Click
        c_click = self._make_card(self.root, "TÙY CHỌN CLICK")
        row_btn = tk.Frame(c_click, bg=BG_CARD)
        row_btn.pack(fill="x", pady=(0, 4))
        tk.Label(row_btn, text="Nút:", width=6, anchor="w", bg=BG_CARD, fg=TEXT_MUTED, font=("Segoe UI", 9)).pack(
            side="left"
        )
        self._make_radio(row_btn, "Trái", self.var_button, "left").pack(side="left", padx=(0, 12))
        self._make_radio(row_btn, "Phải", self.var_button, "right").pack(side="left", padx=(0, 12))
        self._make_radio(row_btn, "Giữa", self.var_button, "middle").pack(side="left")

        row_type = tk.Frame(c_click, bg=BG_CARD)
        row_type.pack(fill="x")
        tk.Label(row_type, text="Kiểu:", width=6, anchor="w", bg=BG_CARD, fg=TEXT_MUTED, font=("Segoe UI", 9)).pack(
            side="left"
        )
        self._make_radio(row_type, "Đơn (Single)", self.var_click_type, "single").pack(
            side="left", padx=(0, 12)
        )
        self._make_radio(row_type, "Đúp (Double)", self.var_click_type, "double").pack(side="left")

        # Card 3: Vị trí Click
        c_pos = self._make_card(self.root, "VỊ TRÍ CLICK")
        self._make_radio(
            c_pos,
            "Vị trí chuột hiện tại",
            self.var_pos_mode,
            "current",
            command=self._sync_field_states,
        ).pack(anchor="w")

        row_fixed = tk.Frame(c_pos, bg=BG_CARD)
        row_fixed.pack(fill="x", pady=(4, 0))
        self._make_radio(
            row_fixed,
            "Cố định",
            self.var_pos_mode,
            "fixed",
            command=self._sync_field_states,
        ).pack(side="left")
        tk.Label(row_fixed, text="X:", bg=BG_CARD, fg=TEXT_MUTED, font=("Segoe UI", 9)).pack(
            side="left", padx=(10, 3)
        )
        self.entry_x = self._make_entry(row_fixed, self.var_pos_x, width=6)
        self.entry_x.pack(side="left", ipady=2)
        tk.Label(row_fixed, text="Y:", bg=BG_CARD, fg=TEXT_MUTED, font=("Segoe UI", 9)).pack(
            side="left", padx=(8, 3)
        )
        self.entry_y = self._make_entry(row_fixed, self.var_pos_y, width=6)
        self.entry_y.pack(side="left", ipady=2)

        self.btn_pick_pos = tk.Button(
            row_fixed,
            text="Lấy tọa độ",
            command=self._begin_pick_position,
            bg=BG_SURFACE,
            fg=TEXT_PRIMARY,
            activebackground=BORDER,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=3,
            cursor="hand2",
        )
        self.btn_pick_pos.pack(side="right")

        # Card 4: Chế độ lặp
        c_rep = self._make_card(self.root, "CHẾ ĐỘ LẶP")
        row_rep = tk.Frame(c_rep, bg=BG_CARD)
        row_rep.pack(fill="x")
        self._make_radio(
            row_rep,
            "Vô hạn",
            self.var_repeat_mode,
            "infinite",
            command=self._sync_field_states,
        ).pack(side="left", padx=(0, 14))
        self._make_radio(
            row_rep,
            "Số lần:",
            self.var_repeat_mode,
            "count",
            command=self._sync_field_states,
        ).pack(side="left")
        self.entry_repeat = self._make_entry(row_rep, self.var_repeat_count, width=7)
        self.entry_repeat.pack(side="left", padx=(6, 0), ipady=2)

        # Card 5: Phím tắt & bộ đếm
        c_hk = self._make_card(self.root, "PHÍM TẮT & THỐNG KÊ")
        row_hk = tk.Frame(c_hk, bg=BG_CARD)
        row_hk.pack(fill="x")
        tk.Label(row_hk, text="Start / Stop:", bg=BG_CARD, fg=TEXT_PRIMARY, font=("Segoe UI", 9)).pack(
            side="left"
        )
        self.btn_hotkey = tk.Button(
            row_hk,
            text=display_key_name(self.config.hotkey),
            command=self._begin_change_hotkey,
            bg=BG_DEEP,
            fg=TEXT_PRIMARY,
            activebackground=BORDER,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            highlightbackground=BORDER,
            highlightthickness=1,
            font=("Segoe UI", 9, "bold"),
            width=10,
            pady=2,
            cursor="hand2",
        )
        self.btn_hotkey.pack(side="left", padx=(8, 0))

        count_frame = tk.Frame(row_hk, bg=BG_CARD)
        count_frame.pack(side="right")
        tk.Label(count_frame, text="Đã click:", bg=BG_CARD, fg=TEXT_MUTED, font=("Segoe UI", 9)).pack(
            side="left"
        )
        tk.Label(
            count_frame,
            textvariable=self.var_count,
            bg=BG_CARD,
            fg=TEXT_PRIMARY,
            font=("Segoe UI", 10, "bold"),
            width=6,
            anchor="e",
        ).pack(side="left")

        # Nút điều khiển chính
        btn_row = tk.Frame(self.root, bg=BG_DEEP)
        btn_row.pack(fill="x", padx=14, pady=(2, 6))

        self.btn_start = tk.Button(
            btn_row,
            text=f"BẮT ĐẦU ({display_key_name(self.config.hotkey)})",
            command=self.start_clicking,
            bg=ACCENT,
            fg=TEXT_PRIMARY,
            activebackground=ACCENT_ACTIVE,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            pady=8,
            cursor="hand2",
        )
        self.btn_start.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.btn_stop = tk.Button(
            btn_row,
            text=f"DỪNG ({display_key_name(self.config.hotkey)})",
            command=self.stop_clicking,
            bg=BG_CARD,
            fg=TEXT_MUTED,
            activebackground=DANGER,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            pady=8,
            state="disabled",
            cursor="hand2",
        )
        self.btn_stop.pack(side="left", fill="x", expand=True, padx=(6, 0))

        # Ghi chú trạng thái dưới cùng
        tk.Label(
            self.root,
            textvariable=self.var_hint,
            bg=BG_DEEP,
            fg=TEXT_MUTED,
            font=("Segoe UI", 8),
            anchor="center",
        ).pack(fill="x", padx=14, pady=(0, 8))

    def _sync_field_states(self) -> None:
        fixed_state = "normal" if self.var_pos_mode.get() == "fixed" else "disabled"
        self.entry_x.configure(state=fixed_state)
        self.entry_y.configure(state=fixed_state)

        rep_state = "normal" if self.var_repeat_mode.get() == "count" else "disabled"
        self.entry_repeat.configure(state=rep_state)

    def _collect_config(self) -> AppConfig:
        min_ms, max_ms = parse_delay_bounds(self.var_delay_min.get(), self.var_delay_max.get())

        pos_mode = self.var_pos_mode.get()
        pos_x, pos_y = 0, 0
        if pos_mode == "fixed":
            try:
                pos_x = int(self.var_pos_x.get().strip())
                pos_y = int(self.var_pos_y.get().strip())
            except ValueError as exc:
                raise ValueError("Tọa độ X và Y phải là số nguyên.") from exc
            if pos_x < 0 or pos_y < 0:
                raise ValueError("Tọa độ X và Y không được nhỏ hơn 0.")
        else:
            try:
                pos_x = max(0, int(self.var_pos_x.get().strip() or 0))
                pos_y = max(0, int(self.var_pos_y.get().strip() or 0))
            except ValueError:
                pos_x, pos_y = 0, 0

        repeat_mode = self.var_repeat_mode.get()
        repeat_count = 10
        if repeat_mode == "count":
            try:
                repeat_count = int(self.var_repeat_count.get().strip())
            except ValueError as exc:
                raise ValueError("Số lần lặp phải là số nguyên.") from exc
            if repeat_count < 1:
                raise ValueError("Số lần lặp phải lớn hơn hoặc bằng 1.")
        else:
            try:
                repeat_count = max(1, int(self.var_repeat_count.get().strip() or 10))
            except ValueError:
                repeat_count = 10

        return AppConfig(
            delay_min_ms=min_ms,
            delay_max_ms=max_ms,
            button=self.var_button.get(),
            click_type=self.var_click_type.get(),
            position_mode=pos_mode,
            pos_x=pos_x,
            pos_y=pos_y,
            repeat_mode=repeat_mode,
            repeat_count=repeat_count,
            hotkey=self.var_hotkey.get().strip().lower() or "f6",
        )

    def _update_hotkey_labels(self) -> None:
        hk = display_key_name(self.var_hotkey.get())
        self.btn_hotkey.configure(text=hk, fg=TEXT_PRIMARY)
        self.btn_start.configure(text=f"BẮT ĐẦU ({hk})")
        self.btn_stop.configure(text=f"DỪNG ({hk})")
        self.var_hint.set(f"Nhấn {hk} để Bật / Tắt ở bất kỳ đâu.")

    def _begin_change_hotkey(self) -> None:
        if self._running:
            return
        self._listener_mode = "set_hotkey"
        self.btn_hotkey.configure(text="Nhấn phím...", fg=WARNING)
        self.var_hint.set("Nhấn phím mới để đặt Hotkey (Esc để hủy).")

    def _begin_pick_position(self) -> None:
        if self._running:
            return
        self.var_pos_mode.set("fixed")
        self._sync_field_states()
        self._listener_mode = "pick_pos"
        self.btn_pick_pos.configure(text="Chờ phím...", fg=WARNING)
        self.var_hint.set("Di chuột tới điểm cần click rồi nhấn Enter/Space (Esc để hủy).")

    def _start_key_listener(self) -> None:
        def on_press(key: keyboard.Key | keyboard.KeyCode) -> None:
            key_name = format_key_name(key)
            if not key_name:
                return

            if self._listener_mode == "set_hotkey":
                self._listener_mode = "hotkey"
                if key_name == "esc":
                    self.root.after(0, self._update_hotkey_labels)
                    return

                def apply_hotkey() -> None:
                    self.var_hotkey.set(key_name)
                    self.config.hotkey = key_name
                    save_config(self.config)
                    self._update_hotkey_labels()

                self.root.after(0, apply_hotkey)
                return

            if self._listener_mode == "pick_pos":
                if key_name in {"enter", "space"}:
                    cx, cy = self.mouse_ctrl.position
                    self._listener_mode = "hotkey"

                    def apply_pos() -> None:
                        self.var_pos_x.set(str(int(cx)))
                        self.var_pos_y.set(str(int(cy)))
                        self.btn_pick_pos.configure(text="Lấy tọa độ", fg=TEXT_PRIMARY)
                        self.var_hint.set(f"Đã lấy tọa độ ({int(cx)}, {int(cy)}).")

                    self.root.after(0, apply_pos)
                elif key_name == "esc":
                    self._listener_mode = "hotkey"

                    def cancel_pick() -> None:
                        self.btn_pick_pos.configure(text="Lấy tọa độ", fg=TEXT_PRIMARY)
                        self._update_hotkey_labels()

                    self.root.after(0, cancel_pick)
                return

            # Chế độ hotkey bình thường
            if key_name == self.var_hotkey.get().strip().lower():
                self.root.after(0, self.toggle_clicking)

        self._key_listener = keyboard.Listener(on_press=on_press)
        self._key_listener.daemon = True
        self._key_listener.start()

    def toggle_clicking(self) -> None:
        if self._running:
            self.stop_clicking()
        else:
            self.start_clicking()

    def start_clicking(self) -> None:
        if self._running:
            return
        try:
            cfg = self._collect_config()
        except ValueError as err:
            messagebox.showerror("Cấu hình không hợp lệ", str(err), parent=self.root)
            return

        self.config = cfg
        save_config(self.config)

        self._running = True
        self._stop_event.clear()
        self._click_count = 0
        self.var_count.set("0")
        self.var_status.set("ĐANG CHẠY")
        self.status_badge.configure(bg=SUCCESS)
        self.btn_start.configure(state="disabled", bg=BG_CARD, fg=TEXT_MUTED)
        self.btn_stop.configure(state="normal", bg=DANGER, fg=TEXT_PRIMARY)
        self.btn_hotkey.configure(state="disabled")
        self.btn_pick_pos.configure(state="disabled")

        self._worker_thread = threading.Thread(target=self._click_loop, args=(cfg,), daemon=True)
        self._worker_thread.start()

    def stop_clicking(self) -> None:
        if not self._running:
            return
        self._stop_event.set()
        self._running = False
        self.var_status.set("ĐÃ DỪNG")
        self.status_badge.configure(bg=DANGER)
        self.btn_start.configure(state="normal", bg=ACCENT, fg=TEXT_PRIMARY)
        self.btn_stop.configure(state="disabled", bg=BG_CARD, fg=TEXT_MUTED)
        self.btn_hotkey.configure(state="normal")
        self.btn_pick_pos.configure(state="normal")

    def _click_loop(self, cfg: AppConfig) -> None:
        btn = self.BUTTON_MAP.get(cfg.button, mouse.Button.left)
        clicks = 2 if cfg.click_type == "double" else 1
        max_repeats = cfg.repeat_count if cfg.repeat_mode == "count" else None

        done = 0
        while not self._stop_event.is_set():
            if cfg.position_mode == "fixed":
                self.mouse_ctrl.position = (cfg.pos_x, cfg.pos_y)

            self.mouse_ctrl.click(btn, clicks)
            done += 1
            self.root.after(0, self.var_count.set, str(done))

            if max_repeats is not None and done >= max_repeats:
                self.root.after(0, self.stop_clicking)
                break

            delay_ms = random.uniform(cfg.delay_min_ms, cfg.delay_max_ms)
            if self._stop_event.wait(delay_ms / 1000.0):
                break

    def _on_close(self) -> None:
        self._stop_event.set()
        self._running = False
        try:
            self.config = self._collect_config()
        except ValueError:
            pass
        save_config(self.config)
        if self._key_listener is not None:
            self._key_listener.stop()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    AutoClickerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
