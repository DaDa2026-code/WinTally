# -*- coding: utf-8 -*-
"""
WinTally —— 带卡通头像 / 图标 / 背景纹理 / 庆祝贴纸
运行前请确保已安装：customtkinter、Pillow
    pip install customtkinter pillow
数据自动保存到同目录 student_data.json，关闭再打开自动续分。
"""
import os
import sys
import json
import random
import csv
import time
import atexit
import threading
import traceback
from functools import wraps
import webbrowser
import tkinter
from tkinter import messagebox, filedialog

try:
    import winsound          # Windows 自带，用于提示音
    _HAS_WINSOUND = True
except Exception:
    _HAS_WINSOUND = False

import customtkinter as ctk
from PIL import Image

# 高分屏 DPI 感知：进程启动时声明一次，主窗与迷你小窗的文字/图标都清晰不模糊
try:
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)      # Per-Monitor V2
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()            # 旧系统回退
except Exception:
    pass

# ===================== 资源路径（兼容打包 exe） =====================
def base_dir():
    """只读资源目录：开发时是脚本目录，打包后是 PyInstaller 临时解压目录。"""
    if getattr(sys, "_MEIPASS", None):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))

def app_dir():
    """可写数据目录：开发时是脚本目录，打包后是 exe 所在目录（持久保存数据）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))

RES = os.path.join(base_dir(), "assets_proc")

def asset(*parts):
    return os.path.join(RES, *parts)

# ===================== 窗口圆角与图标（Windows） =====================
# Tk 默认窗口是直角矩形，这里用 Windows 的 DWM 圆角属性把窗口轮廓改成圆角，
# 让所有窗口统一呈现柔和的圆角轮廓，而不是四四方方。
#
# 为什么用 DWM 而不用 SetWindowRgn 区域裁剪：
# 1. SetWindowRgn 会持续触发 <Configure>，若再监听 <Configure> 重设圆角，
#    会形成无限反馈循环把界面卡死；
# 2. DWM 只改窗口外观，不影响几何尺寸，也不会引发事件风暴。
#    实测确认对无边框窗口同样能显示圆角。
try:
    import ctypes
    _dwmapi = ctypes.windll.dwmapi
    _dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
    _dwmapi.DwmSetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                              ctypes.c_void_p, ctypes.c_uint]
except Exception:
    _dwmapi = None

# DWMWCP_ROUNDED：窗口圆角偏好
DWMWCP_ROUNDED = 33
# 圆角档位：0=不圆角 1=默认 2=小圆角 3=中等圆角 4=大圆角
DWM_CORNER_PREF = {"直角": 0, "小": 2, "中": 3, "大": 4}


def apply_round_corners(win, radius=16):
    """给窗口套上圆角（DWM 圆角偏好）。

    只改窗口外观，不改变几何尺寸，因此不会触发 Configure 事件风暴。
    """
    if _dwmapi is None or not sys.platform.startswith("win"):
        return
    try:
        hwnd = int(win.wm_frame(), 16)
    except Exception:
        return
    if not hwnd:
        return
    try:
        label = {0: "直角", 10: "小", 16: "中", 24: "大"}.get(radius)
        pref = DWM_CORNER_PREF.get(label)
        if pref is None:
            pref = 3 if radius >= 16 else 2
        value = ctypes.c_int(pref)
        _dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), ctypes.c_int(DWMWCP_ROUNDED),
            ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


def set_window_icon(win, png_path=None):
    """把窗口在任务栏/标题栏的图标设为乘号、减号这两枚小图标。"""
    if not sys.platform.startswith("win"):
        return
    try:
        from PIL import ImageTk
    except Exception:
        return
    # 优先使用指定的图标，其次退回 assets_proc/icons 下的正式图标
    candidates = [png_path] if png_path else []
    candidates += [asset("icons", "icon-close.png"), asset("icons", "icon-minus.png")]
    for path in candidates:
        if not path or not os.path.exists(path):
            continue
        try:
            img = Image.open(path).convert("RGBA")
            photo = ImageTk.PhotoImage(img)
            win.iconphoto(True, photo)
            # 保持引用，避免被垃圾回收后图标消失
            win._icon_photo_ref = photo
            # customtkinter 会在 200ms 后用 iconbitmap 覆盖图标，
            # 这里标记它已处理过，并在稍后再设一次，确保最终显示的是本项目图标
            try:
                win._iconbitmap_method_called = True
            except Exception:
                pass
            try:
                win.after(300, lambda w=win, p=photo: w.iconphoto(True, p))
            except Exception:
                pass
            return
        except Exception:
            continue

# ===================== 双主题配色 =====================
THEME = {
    "light": {
        "bg_canvas": "#EDF1F7",
        "side_panel": "#EEF2F8",
        "card_bg": "#FFFFFF",
        "card_hover": "#F0F6FF",
        "card_border": "#E4EAF2",
        "text_main": "#1F2937",
        "text_gray": "#6B7280",
        "header_a": "#3B82F6",
        "header_b": "#60A5FA",
        "btn_add": "#F59E0B",
        "btn_add_hover": "#D97706",
        "btn_sub": "#FEE2E2",
        "btn_sub_hover": "#FECACA",
        "btn_sub_text": "#DC2626",
        "btn_clear": "#E5E7EB",
        "btn_clear_hover": "#D1D5DB",
        "btn_clear_text": "#4B5563",
        "side_btn": "#FFFFFF",
        "side_btn_hover": "#EFF6FF",
        "side_btn_text": "#1F2937",
        "section_title": "#1E40AF",
        "score_color": "#2563EB",
        "status_text": "#8A97A8",
        "log_bg": "#FFFFFF",
        "log_border": "#E5E7EB",
        "bg_img": "bg/bg-light.png",
    },
    "dark": {
        "bg_canvas": "#101A2E",
        "side_panel": "#1B2740",
        "card_bg": "#1E293B",
        "card_hover": "#2A3A55",
        "card_border": "#334155",
        "text_main": "#F1F5F9",
        "text_gray": "#94A3B8",
        "header_a": "#173A8F",
        "header_b": "#2563EB",
        "btn_add": "#F59E0B",
        "btn_add_hover": "#D97706",
        "btn_sub": "#3B2530",
        "btn_sub_hover": "#4E3040",
        "btn_sub_text": "#F87171",
        "btn_clear": "#2E3B52",
        "btn_clear_hover": "#3A4A66",
        "btn_clear_text": "#CBD5E1",
        "side_btn": "#263449",
        "side_btn_hover": "#30435F",
        "side_btn_text": "#E2E8F0",
        "section_title": "#93C5FD",
        "score_color": "#60A5FA",
        "status_text": "#7B8BA3",
        "log_bg": "#141F33",
        "log_border": "#334155",
        "bg_img": "bg/bg-dark.png",
    },
}

DATA_FILE = os.path.join(app_dir(), "student_data.json")

APP_NAME = "WinTally"
APP_VERSION = "1.1.1"
WEBSITE_URL = "https://dada2026-code.github.io/WinTally/"
GITHUB_URL = "https://github.com/DaDa2026-code/WinTally"
GITEE_URL = "https://gitee.com/dada_2026/WinTally"

DEFAULT_DATA = {
    "theme": "light",
    "panel_theme": "dark",
    "always_on_top": False,
    "point_value": 1,
    # 外观与动效偏好，设置面板里可改
    "corner_radius": 16,
    "ui_scale": 1.0,
    "score_anim": True,
    "celebration": True,
    "hover_effect": True,
    "allow_negative": False,
    "milestone_step": 10,
    "roll_animation": True,
    "roll_speed": "normal",
    "start_topmost": False,
    "mini_topmost": True,
    # 课堂效率相关
    "roll_no_repeat": True,      # 一轮内不重复抽签
    "shortcuts": True,           # 键盘快捷键
    "sound": True,               # 操作提示音
    "quick_rules": [
        {"label": "课堂发言", "short": "发言", "delta": 2},
        {"label": "作业优秀", "short": "优秀", "delta": 5},
        {"label": "违纪", "short": "违纪", "delta": -3},
    ],
    # 数据与课堂管理
    "history": {},               # {"2026-12-05": {"学生1": 3, ...}}
    "groups": {},                # {"第一组": {"members": [...], "score": 0}}
    "classes": {},               # {"一班": {"学生1": 0, ...}}
    "current_class": "默认班级",
    "timer_minutes": 5,
    "students": {
        "学生1": 0, "学生2": 0, "学生3": 0,
        "学生4": 0, "学生5": 0, "学生6": 0,
    },
}

# ===================== 数据读写 =====================
# 日志文件是在 ScoreApp 初始化时才建立的，而读取存档发生在此之前。
# 这里先暂存早期错误，等日志就绪后再补写进去，避免启动阶段的问题丢失。
_EARLY_ERRORS = []


def _os_is_dark():
    """读取 Windows 当前的「应用模式」是否为深色。

    不用 customtkinter 的 get_appearance_mode()——它返回的是本程序设置过
    的模式，刚切换时会滞后，导致「跟随系统」解析到错误的配色。
    """
    try:
        import winreg
        key = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return int(val) == 0
    except Exception:
        return False


def resolve_theme(name):
    """把 light / dark / system 解析成 THEME 里真实存在的键。"""
    if name == "system":
        return "dark" if _os_is_dark() else "light"
    return name if name in THEME else "light"


def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("存档根节点不是对象")
            for k, v in DEFAULT_DATA.items():
                data.setdefault(k, v if not isinstance(v, dict) else v.copy())
            if data["theme"] not in ("light", "dark", "system"):
                data["theme"] = DEFAULT_DATA["theme"]
            if data.get("panel_theme") not in ("dark", "light", "system"):
                data["panel_theme"] = "dark"
            if data["point_value"] not in (1, 2, 5):
                data["point_value"] = DEFAULT_DATA["point_value"]
            if data.get("corner_radius") not in (0, 10, 14, 16, 20, 24):
                data["corner_radius"] = DEFAULT_DATA["corner_radius"]
            if data.get("ui_scale") not in (0.9, 1.0, 1.1):
                data["ui_scale"] = DEFAULT_DATA["ui_scale"]
            data["score_anim"] = bool(data.get("score_anim", True))
            data["celebration"] = bool(data.get("celebration", True))
            data["hover_effect"] = bool(data.get("hover_effect", True))
            data["allow_negative"] = bool(data.get("allow_negative", False))
            data["roll_animation"] = bool(data.get("roll_animation", True))
            data["start_topmost"] = bool(data.get("start_topmost", False))
            data["mini_topmost"] = bool(data.get("mini_topmost", True))
            if data.get("milestone_step") not in (5, 10, 20):
                data["milestone_step"] = DEFAULT_DATA["milestone_step"]
            if data.get("roll_speed") not in ("slow", "normal", "fast"):
                data["roll_speed"] = DEFAULT_DATA["roll_speed"]
            data["roll_no_repeat"] = bool(data.get("roll_no_repeat", True))
            data["shortcuts"] = bool(data.get("shortcuts", True))
            data["sound"] = bool(data.get("sound", True))
            if not isinstance(data.get("quick_rules"), list) or not data["quick_rules"]:
                data["quick_rules"] = [dict(r) for r in DEFAULT_DATA["quick_rules"]]
            if not isinstance(data.get("history"), dict):
                data["history"] = {}
            if not isinstance(data.get("groups"), dict):
                data["groups"] = {}
            if not isinstance(data.get("classes"), dict):
                data["classes"] = {}
            if not isinstance(data.get("current_class"), str) or not data["current_class"]:
                data["current_class"] = "默认班级"
            try:
                data["timer_minutes"] = max(1, int(data.get("timer_minutes", 5)))
            except Exception:
                data["timer_minutes"] = 5
            if isinstance(data["students"], dict):
                data["students"] = {str(k): v for k, v in data["students"].items()
                                    if isinstance(v, (int, float))}
            else:
                data["students"] = {}
            if not data["students"]:
                data["students"] = DEFAULT_DATA["students"].copy()
            return data
        except Exception:
            # 存档损坏时回退到默认数据，但要把原因记录下来，
            # 不能静默吞掉——否则用户会以为数据莫名重置了
            try:
                _EARLY_ERRORS.append(
                    f"读取存档失败，已回退默认数据：{traceback.format_exc()}")
            except Exception:
                pass
    return json.loads(json.dumps(DEFAULT_DATA))

def validate_data(data):
    """把一份数据（例如从备份读入）规整成合法结构。

    与 load_data 的校验保持一致，供「从备份恢复」复用。
    """
    if not isinstance(data, dict):
        raise ValueError("备份内容不是有效对象")
    for k, v in DEFAULT_DATA.items():
        data.setdefault(k, v if not isinstance(v, dict) else v.copy())
    if data.get("theme") not in ("light", "dark", "system"):
        data["theme"] = "light"
    if data.get("panel_theme") not in ("dark", "light", "system"):
        data["panel_theme"] = "dark"
    try:
        data["point_value"] = max(1, int(data.get("point_value", 1)))
    except Exception:
        data["point_value"] = 1
    data["always_on_top"] = bool(data.get("always_on_top", False))
    for flag in ("score_anim", "celebration", "hover_effect",
                 "roll_animation", "start_topmost", "mini_topmost",
                 "roll_no_repeat", "shortcuts", "sound"):
        data[flag] = bool(data.get(flag, DEFAULT_DATA[flag]))
    data["allow_negative"] = bool(data.get("allow_negative", False))
    if data.get("corner_radius") not in (0, 10, 14, 16, 20, 24):
        data["corner_radius"] = 16
    if data.get("ui_scale") not in (0.9, 1.0, 1.1):
        data["ui_scale"] = 1.0
    if data.get("milestone_step") not in (5, 10, 20):
        data["milestone_step"] = 10
    if data.get("roll_speed") not in ("slow", "normal", "fast"):
        data["roll_speed"] = "normal"
    if not isinstance(data.get("quick_rules"), list) or not data["quick_rules"]:
        data["quick_rules"] = [dict(r) for r in DEFAULT_DATA["quick_rules"]]
    for key in ("history", "groups", "classes"):
        if not isinstance(data.get(key), dict):
            data[key] = {}
    if not isinstance(data.get("current_class"), str) or not data["current_class"]:
        data["current_class"] = "默认班级"
    try:
        data["timer_minutes"] = max(1, int(data.get("timer_minutes", 5)))
    except Exception:
        data["timer_minutes"] = 5
    students = data.get("students")
    if isinstance(students, dict):
        data["students"] = {str(k): int(v) for k, v in students.items()
                            if isinstance(v, (int, float))}
    else:
        data["students"] = {}
    if not data["students"]:
        data["students"] = DEFAULT_DATA["students"].copy()
    return data


def save_data(data):
    """先写临时文件再原子替换，避免写入中断导致存档 JSON 损坏。"""
    tmp = DATA_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, DATA_FILE)
    except Exception as e:
        report_error("保存存档", e)
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass


# 全局报错通道：由 ScoreApp 启动时接管，把内层错误送进日志。
# 这样即使底层函数（存档、导出等）出错，也不会被静默吞掉。
_ERROR_SINK = None


def report_error(where, exc):
    """把错误转交给当前的日志收集器。"""
    sink = _ERROR_SINK
    if sink is None:
        return
    try:
        sink(where, exc)
    except Exception:
        pass


# ===================== 统一窗口样式（无边框 + 圆角） =====================
class PanelWindow(ctk.CTkToplevel):
    """项目内所有子窗口的统一外观。

    特点：
    - 隐藏系统原生白色标题栏，改用自绘标题栏；
    - 标题栏右侧是乘号（关闭）与减号（最小化）两枚小图标按钮；
    - 窗口整体套圆角裁剪，四角不再是直角。
    """

    def __init__(self, app, title, width, height, icon_name=None):
        # 注意：master 必须是 Tk 根窗口类实例。若把 CTk 主窗直接当 master，
        # customtkinter 在绑定 <Configure> 时会因窗口层级处理而报错，
        # 因此这里统一以主窗所在的 Tk 根窗口作为 master。
        super().__init__(app.winfo_toplevel())
        self.app = app
        self.icon_name = icon_name
        self.overrideredirect(True)
        self.resizable(False, False)
        self.geometry(f"{width}x{height}")
        self.configure(fg_color=app.c["card_bg"])
        # 注意：Windows 上无边框窗口（overrideredirect）与 transient 叠加会导致
        # 窗口无法正常显示，因此这里不设 transient，改用 topmost 保证层级。
        self.attributes("-topmost", True)
        # 任务栏图标沿用乘号、减号小图
        set_window_icon(self, asset("icons", "icon-close.png"))
        # 记录拖动起点
        self._drag_xy = (0, 0)

    def close(self):
        """延迟关闭窗口。

        customtkinter 的按钮点击有动画，若在 command 里立刻 destroy，
        动画的 after 回调会落到已销毁的控件上，抛出 TclError。
        延迟一小会再关，动画走完，界面干净退出。
        """
        try:
            self.after(140, self._do_destroy)
        except Exception:
            self._do_destroy()

    def _do_destroy(self):
        try:
            if self.winfo_exists():
                self.destroy()
        except Exception:
            pass

    def show_panel(self):
        """把面板显示出来并置于最前。"""
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except Exception:
            pass
        self.after(80, self.sync_round)

    # ---------- 拖动 ----------
    def start_drag(self, event):
        self._drag_xy = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def do_drag(self, event):
        x = event.x_root - self._drag_xy[0]
        y = event.y_root - self._drag_xy[1]
        self.geometry(f"+{x}+{y}")

    # ---------- 圆角 ----------
    def sync_round(self):
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        apply_round_corners(self, self.app.corner_radius)


# ===================== 主程序 =====================
class ScoreApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("WinTally")
        # 打开时按当前屏幕分辨率一次性适配（不实时跟随）：限制在安全区间并居中
        sw0, sh0 = self.winfo_screenwidth(), self.winfo_screenheight()
        win_w = max(1260, min(1340, int(sw0 * 0.90)))
        win_h = max(720, min(900, int(sh0 * 0.92)))
        wx = max(0, (sw0 - win_w) // 2)
        wy = max(0, (sh0 - win_h) // 2 - 20)
        self.geometry(f"{win_w}x{win_h}+{wx}+{wy}")
        self.resizable(False, False)
        # 隐藏系统原生标题栏（顶部白色栏），改用自绘最小化/关闭按钮 + 自定义拖动
        self.overrideredirect(True)
        self.protocol("WM_DELETE_WINDOW", self.close_window)
        # 任务栏 / 窗口图标统一用乘号、减号两枚小图
        set_window_icon(self, asset("icons", "icon-close.png"))

        self.all_data = load_data()
        self.current_theme = self.all_data["theme"]
        self.scores = self.all_data["students"]
        self.point_value = self.all_data["point_value"]
        self.corner_radius = self.all_data["corner_radius"]
        self.score_anim = self.all_data["score_anim"]
        self.celebration_on = self.all_data["celebration"]
        self.hover_effect = self.all_data["hover_effect"]
        self.allow_negative = self.all_data["allow_negative"]
        self.milestone_step = self.all_data["milestone_step"]
        self.roll_animation = self.all_data["roll_animation"]
        self.start_topmost = self.all_data["start_topmost"]
        self.mini_topmost = self.all_data["mini_topmost"]
        self.roll_no_repeat = self.all_data["roll_no_repeat"]
        self.shortcuts_on = self.all_data["shortcuts"]
        self.sound_on = self.all_data["sound"]
        # 抽签池：开启"不重复"时记录本轮还没被抽到的人
        self.roll_pool = []
        # 当前选中的学生（快捷积分规则的作用目标）
        self.selected_student = None
        # 数据/分组/班级/计时器窗口
        self.data_win = None
        self.group_win = None
        self.class_win = None
        self.timer_win = None
        self.timer_job = None
        self.timer_left = 0
        self.timer_running = False
        # 记录今天的积分快照，供趋势图与周报使用
        self._update_history()

        # 控件引用
        self.score_labels = {}
        self.card_frames = {}
        self.name_labels = {}
        self.unit_labels = {}
        self.add_btns = {}
        self.sub_btns = {}
        self.clear_btns = {}
        self.icon_imgs = {}
        self.avatar_imgs = {}
        # 姓名槽：回调捕获这个可变引用而非姓名字符串，改名时只需更新槽内容，
        # 已绑定到控件上的 lambda 便能自动拿到新姓名，避免闭包持有旧名崩溃。
        self.name_refs = {}

        # 撤销 / 重做 双栈
        self.undo_stack = []
        self.redo_stack = []

        self.is_rolling = False
        self.celebration_win = None
        self.milestone_fired = set()

        # 本次运行的完整操作日志：界面里的日志框只显示最近若干条，
        # 这里另存一份完整记录，退出时写入 .log 文件
        self.session_logs = []
        self.session_start = time.strftime("%Y-%m-%d %H:%M:%S")
        self._log_saved = False
        # 启动即建日志文件，之后每条记录实时落盘
        self._init_log_file()
        self._install_exception_hooks()
        # 接管全局报错通道，让底层函数（存档、导出等）的错误也写进日志
        global _ERROR_SINK
        _ERROR_SINK = self.log_error
        # 补写启动阶段（日志尚未建立时）产生的错误
        for msg in _EARLY_ERRORS:
            self.session_logs.append(f"[启动] ❌ {msg.splitlines()[0]}")
            self._write_log(f"[启动] ❌ {msg.splitlines()[0]}")
            for ln in msg.splitlines()[1:]:
                self._write_log("    " + ln)
        _EARLY_ERRORS.clear()

        # 迷你悬浮窗
        self.mini_win = None
        self.mini_score_labels = {}
        # 最小化（收起）后的置顶恢复小按钮
        self.restore_float = None
        self._prev_topmost = False
        self._prev_geom = "1200x740"

        ctk.set_appearance_mode(self.current_theme)
        self.c = THEME[resolve_theme(self.current_theme)]
        # 启动即置顶：与「窗口置顶」任一开启即置顶
        self.attributes("-topmost",
                        bool(self.all_data["always_on_top"] or self.start_topmost))
        # 应用存档里保存的界面缩放
        scale = self.all_data.get("ui_scale", 1.0)
        if scale != 1.0:
            try:
                ctk.set_widget_scaling(scale)
                ctk.set_window_scaling(scale)
            except Exception:
                pass

        self.build_ui()
        self.apply_theme()
        self.add_log("系统启动，历史数据已加载")

        # 主窗圆角：窗口显示后裁剪一次。
        # 注意：SetWindowRgn 会持续触发 <Configure>，若在此监听并重设圆角，
        # 会形成无限循环把界面卡死，因此这里不做 Configure 监听，
        # 改为仅在窗口真正需要时（首次显示、圆角档位变更）手动重算一次。
        self.after(80, self._sync_round_corners)

    # ---------- 窗口圆角 ----------
    def _sync_round_corners(self):
        # 窗口可能已被销毁，此时 winfo_exists 会抛异常，统一吞掉
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        apply_round_corners(self, self.corner_radius)

    def _sync_round_corners_of(self, win):
        """给任意子窗口套圆角，窗口已销毁时静默跳过。"""
        try:
            if not win.winfo_exists():
                return
        except Exception:
            return
        apply_round_corners(win, self.corner_radius)

    # ---------- 图片加载 ----------
    def _load_image(self, *parts, size):
        """读取 PNG 并转 RGBA；素材缺失时回退为同尺寸透明图，避免整体崩溃。"""
        try:
            return Image.open(asset(*parts)).convert("RGBA")
        except Exception:
            return Image.new("RGBA", size, (0, 0, 0, 0))

    def ctk_icon(self, name, size=(26, 26)):
        key = (name, tuple(size))
        if key not in self.icon_imgs:
            im = self._load_image("icons", f"{name}.png", size=size)
            self.icon_imgs[key] = ctk.CTkImage(light_image=im, dark_image=im, size=size)
        return self.icon_imgs[key]

    def ctk_avatar(self, idx, size=(64, 64)):
        key = (idx, tuple(size))
        if key not in self.avatar_imgs:
            safe_idx = ((idx - 1) % 6) + 1  # 学生超过 6 人时循环复用头像
            im = self._load_image("avatars", f"student-{safe_idx:02d}.png", size=size)
            self.avatar_imgs[key] = ctk.CTkImage(light_image=im, dark_image=im, size=size)
        return self.avatar_imgs[key]

    # ---------- 面板配色 ----------
    def _panel_palette(self):
        """弹出面板使用的配色：默认深色，可在设置里改为浅色或跟随系统。"""
        mode = self.all_data.get("panel_theme", "dark")
        if mode == "light":
            return THEME["light"]
        if mode == "system":
            return THEME["dark"] if resolve_theme("system") == "dark" else THEME["light"]
        return THEME["dark"]

    def _panel_theme_scope(func):
        """构建面板期间临时切换到面板配色，构建结束立即还原主窗配色。

        面板是独立窗口，控件颜色在创建时即固定；这样面板可以有独立的
        深浅配色，而不必跟着主窗一起变。用 finally 保证异常时也能还原。
        """
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            prev = self.c
            self.c = self._panel_palette()
            try:
                return func(self, *args, **kwargs)
            finally:
                self.c = prev
        return wrapper

    def set_panel_theme(self, label):
        """面板配色：深色 / 浅色 / 跟随系统。"""
        mode = {"深色": "dark", "浅色": "light", "跟随系统": "system"}.get(label, "dark")
        self.all_data["panel_theme"] = mode
        save_data(self.all_data)
        # 重建设置面板，让已打开的面板立即换色
        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.destroy()
            self.settings_win = None
            self.open_settings()
        else:
            self.add_log(f"面板配色：{label}")

    # ---------- 界面搭建 ----------
    def build_ui(self):
        # 顶部标题栏（主窗口使用主题纯色背景，避免 tkinter 无法透明透出图片的问题）
        self.header = ctk.CTkFrame(self, height=82, corner_radius=0)
        self.header.pack(fill="x", side="top")
        self.header.pack_propagate(False)

        self.title_label = ctk.CTkLabel(
            self.header, text="WinTally",
            font=("微软雅黑", 22, "bold"), text_color="white"
        )
        self.title_label.pack(side="left", padx=(30, 0))
        self.title_label.bind("<Button-1>", self._main_drag_start)
        self.title_label.bind("<B1-Motion>", self._main_drag_motion)

        # 右侧操作区：按钮自动排布，避免硬编码坐标在不同窗口宽度下错位
        header_right = ctk.CTkFrame(self.header, fg_color="transparent")
        header_right.pack(side="right", fill="y", padx=(0, 12))
        header_right.bind("<Button-1>", self._main_drag_start)
        header_right.bind("<B1-Motion>", self._main_drag_motion)

        self.theme_btn = ctk.CTkButton(
            header_right, text="主题", image=self.ctk_icon("theme", (32, 32)),
            compound="left", width=120, height=40, corner_radius=20,
            font=("微软雅黑", 13, "bold"), command=self.toggle_theme
        )
        self.theme_btn.pack(side="left", padx=4, pady=21)

        self.topmost_btn = ctk.CTkButton(
            header_right, text="置顶", image=self.ctk_icon("pin", (32, 32)),
            compound="left", width=112, height=40, corner_radius=20,
            font=("微软雅黑", 13, "bold"), command=self.toggle_topmost
        )
        self.topmost_btn.pack(side="left", padx=4, pady=21)

        self.reset_all_btn = ctk.CTkButton(
            header_right, text="全清", image=self.ctk_icon("reset", (32, 32)),
            compound="left", width=108, height=40, corner_radius=20,
            font=("微软雅黑", 13, "bold"), command=self.reset_all
        )
        self.reset_all_btn.pack(side="left", padx=4, pady=21)

        self.mini_btn = ctk.CTkButton(
            header_right, text="迷你", width=82, height=40, corner_radius=20,
            font=("微软雅黑", 13, "bold"), command=self.enter_mini
        )
        self.mini_btn.pack(side="left", padx=4, pady=21)

        # 菜单：承载「设置」与「关于」两个选项
        self.menu_btn = ctk.CTkButton(
            header_right, text="菜单", width=88, height=40, corner_radius=20,
            font=("微软雅黑", 13, "bold"), command=self.toggle_menu
        )
        self.menu_btn.pack(side="left", padx=4, pady=21)

        # 窗口控制：减号（最小化）与叉号（关闭），使用极简白色图标
        self.min_win_btn = ctk.CTkButton(
            header_right, text="", image=self.ctk_icon("icon-minus", (22, 22)),
            width=34, height=40, corner_radius=8, command=self.minimize_window
        )
        self.min_win_btn.pack(side="left", padx=(10, 0), pady=21)
        self.close_win_btn = ctk.CTkButton(
            header_right, text="", image=self.ctk_icon("icon-close", (22, 22)),
            width=34, height=40, corner_radius=8, command=self.close_window
        )
        self.close_win_btn.pack(side="left", padx=(2, 0), pady=21)

        # 无边框模式下按住标题栏拖动主窗口
        self.header.bind("<Button-1>", self._main_drag_start)
        self.header.bind("<B1-Motion>", self._main_drag_motion)

        # 主体：左卡片 + 右侧栏
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=26, pady=(16, 8))

        # 卡片区做成可滚动容器：人数多到一屏放不下时可以上下滑动
        self.card_area = ctk.CTkScrollableFrame(
            self.body, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=self.c["card_border"],
            scrollbar_button_hover_color=self.c["text_gray"])
        self.card_area.pack(side="left", fill="both", expand=True, padx=(0, 14))

        self.build_cards()

        self.build_sidebar()

        # 底部状态栏
        self.status_bar = ctk.CTkLabel(
            self, text="", font=("微软雅黑", 12)
        )
        self.status_bar.pack(side="bottom", pady=(0, 10))

        # 下拉菜单面板（设置 / 关于）
        self.menu_popup = None
        self.settings_win = None
        self.about_win = None

    # ================= 菜单（设置 / 关于） =================
    def toggle_menu(self):
        """点击「菜单」按钮弹出下拉面板，内含设置与关于两个选项。"""
        if self.menu_popup and self.menu_popup.winfo_exists():
            self.menu_popup.destroy()
            self.menu_popup = None
            return
        pop = ctk.CTkToplevel(self)
        self.menu_popup = pop
        pop.overrideredirect(True)
        pop.configure(fg_color=self.c["card_bg"])
        pop.attributes("-topmost", True)

        # 面板宽度与圆角跟主题走
        panel = ctk.CTkFrame(pop, fg_color=self.c["card_bg"], corner_radius=16,
                             border_width=1, border_color=self.c["card_border"])
        panel.pack(fill="both", expand=True, padx=6, pady=6)

        def add_item(text, command, icon=None):
            b = ctk.CTkButton(
                panel, text=text, anchor="w", height=42, corner_radius=12,
                font=("微软雅黑", 14),
                fg_color=self.c["side_btn"], hover_color=self.c["side_btn_hover"],
                text_color=self.c["side_btn_text"], command=command
            )
            b.pack(fill="x", padx=10, pady=6)
            return b

        add_item("📜  操作记录", self.open_log_viewer)
        add_item("⚡  快捷规则", self.open_rule_editor)
        add_item("📊  数据中心", self.open_data)
        add_item("🏅  光荣榜", self.open_honor)
        add_item("👥  分组 PK", self.open_group)
        add_item("🏫  班级管理", self.open_class_mgr)
        add_item("⏱  课堂计时", self.open_timer)
        add_item("🎓  学生管理", self.open_students)
        add_item("⚙  设置", self.open_settings)
        add_item("ⓘ  关于", self.open_about)

        # 定位到菜单按钮下方，并加圆角
        pop.update_idletasks()
        bx = self.menu_btn.winfo_rootx()
        by = self.menu_btn.winfo_rooty() + self.menu_btn.winfo_height() + 6
        w = max(pop.winfo_reqwidth(), 180)
        h = pop.winfo_reqheight()
        pop.geometry(f"{w}x{h}+{bx - 40}+{by}")
        apply_round_corners(pop, self.corner_radius)

        # 点击别处或按 Esc 关闭菜单
        pop.bind("<Escape>", lambda e: self.close_menu())
        self.bind_all("<Button-1>", self._menu_outside_click, add="+")
        self.after(200, self.close_menu_focus)

    def close_menu_focus(self):
        """窗口失去焦点时自动收起菜单。"""
        if self.menu_popup and self.menu_popup.winfo_exists():
            try:
                self.menu_popup.focus_force()
            except Exception:
                pass

    def close_menu(self):
        if self.menu_popup and self.menu_popup.winfo_exists():
            try:
                self.menu_popup.destroy()
            except Exception:
                pass
        self.menu_popup = None

    def _menu_outside_click(self, event):
        """点击菜单面板之外时关闭菜单。"""
        pop = self.menu_popup
        if not pop or not pop.winfo_exists():
            return
        try:
            w = event.widget
            # 事件落在菜单内部（含子控件）则不关闭
            node = w
            while node is not None:
                if str(node) == str(pop):
                    return
                node = getattr(node, "master", None)
        except Exception:
            pass
        # 落在「菜单」按钮上则交给按钮自己处理（切换关闭）
        if event.widget is self.menu_btn:
            return
        self.close_menu()

    # ================= 设置窗口 =================
    @_panel_theme_scope
    def open_settings(self):
        """打开设置面板：左侧分类导航 + 右侧分组卡片，可滚动查看全部选项。"""
        self.close_menu()
        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.show_panel()
            return

        win = PanelWindow(self, "设置", 800, 640)
        self.settings_win = win

        # ---------- 自绘标题栏（隐藏系统白色栏） ----------
        bar = ctk.CTkFrame(win, height=52, corner_radius=0,
                            fg_color=self.c["header_a"])
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        ttl = ctk.CTkLabel(bar, text="设置", font=("微软雅黑", 16, "bold"),
                           text_color="white")
        ttl.pack(side="left", padx=20)
        for w in (bar, ttl):
            w.bind("<Button-1>", win.start_drag)
            w.bind("<B1-Motion>", win.do_drag)
        # 先 pack 的靠最右：叉号在右、减号在其左侧（与 Windows 习惯一致）
        ctk.CTkButton(bar, text="", image=self.ctk_icon("icon-close", (20, 20)),
                      width=32, height=32, corner_radius=8,
                      fg_color=self.c["header_a"], hover_color="#E5484D",
                      command=win.close).pack(side="right", padx=(0, 12), pady=10)
        ctk.CTkButton(bar, text="", image=self.ctk_icon("icon-minus", (20, 20)),
                      width=32, height=32, corner_radius=8,
                      fg_color=self.c["header_a"], hover_color=self.c["header_b"],
                      command=win.withdraw).pack(side="right", padx=(0, 6), pady=10)

        # ---------- 左侧分类导航 ----------
        nav = ctk.CTkFrame(win, width=178, corner_radius=0,
                            fg_color=self.c["side_panel"])
        nav.pack(side="left", fill="y")
        nav.pack_propagate(False)

        ctk.CTkLabel(nav, text="WinTally", font=("微软雅黑", 15, "bold"),
                     text_color=self.c["text_main"],
                     anchor="w").pack(fill="x", padx=18, pady=(18, 2))
        ctk.CTkLabel(nav, text="课堂积分板 · V" + APP_VERSION,
                     font=("微软雅黑", 11), text_color=self.c["text_gray"],
                     anchor="w").pack(fill="x", padx=18, pady=(0, 16))

        # 右侧内容容器
        self._settings_body_holder = ctk.CTkFrame(win, fg_color="transparent",
                                                   corner_radius=0)
        self._settings_body_holder.pack(side="left", fill="both", expand=True)

        self._settings_page = "appearance"
        self._settings_nav_buttons = {}

        def switch_page(key):
            self._settings_page = key
            for k, btn in self._settings_nav_buttons.items():
                active = (k == key)
                btn.configure(
                    fg_color=self.c["score_color"] if active else "transparent",
                    text_color="white" if active else self.c["side_btn_text"])
            self._render_settings_page()

        for key, (icon, label) in self._settings_pages().items():
            b = ctk.CTkButton(
                nav, text=f"  {icon}  {label}", anchor="w", height=40,
                corner_radius=10, font=("微软雅黑", 13),
                fg_color="transparent", hover_color=self.c["side_btn_hover"],
                text_color=self.c["side_btn_text"],
                command=lambda k=key: switch_page(k))
            b.pack(fill="x", padx=12, pady=2)
            self._settings_nav_buttons[key] = b

        # 底部：恢复默认设置
        ctk.CTkButton(nav, text="恢复默认设置", anchor="w", height=36,
                      corner_radius=10, font=("微软雅黑", 12, "bold"),
                      fg_color="transparent", hover_color=self.c["side_btn_hover"],
                      text_color="#E5484D",
                      command=self.reset_settings).pack(side="bottom", fill="x",
                                                        padx=12, pady=14)

        win.protocol("WM_DELETE_WINDOW", lambda: self._close_settings(win))
        switch_page("appearance")
        win.show_panel()

    # ---------- 设置分类 ----------
    def _settings_pages(self):
        """各分类页的图标与名称。"""
        return {
            "appearance": ("🎨", "外观"),
            "scoring": ("📝", "计分"),
            "animation": ("✨", "动效"),
            "classroom": ("🎯", "课堂"),
            "window": ("🪟", "窗口"),
            "data": ("💾", "数据"),
        }

    def _render_settings_page(self):
        """按当前分类渲染右侧内容区。"""
        holder = self._settings_body_holder
        for child in holder.winfo_children():
            child.destroy()

        c = self.c

        # 可滚动内容区：设置项较多，需要能上下滚动查看
        scroll = ctk.CTkScrollableFrame(
            holder, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=c["card_border"],
            scrollbar_button_hover_color=c["text_gray"])
        scroll.pack(fill="both", expand=True, padx=(20, 10), pady=(16, 10))

        def group(title):
            """一个分组标题 + 承载条目的圆角卡片。"""
            ctk.CTkLabel(scroll, text=title, font=("微软雅黑", 13, "bold"),
                         text_color=c["section_title"], anchor="w"
                         ).pack(fill="x", pady=(16, 8))
            card = ctk.CTkFrame(scroll, fg_color=c["card_bg"], corner_radius=14,
                                 border_width=1, border_color=c["card_border"])
            card.pack(fill="x", pady=(0, 4))
            # 记录卡片内各行的分隔线，主题切换时统一刷新颜色
            card._sep_lines = []
            return card

        def add_sep(parent):
            """行与行之间的细分隔线。"""
            line = ctk.CTkFrame(parent, height=1, fg_color=c["card_border"],
                                corner_radius=0)
            line.pack(fill="x", padx=14)
            parent.master._sep_lines.append(line)
            return line

        def _texts(parent):
            """左侧标题 + 说明文字区域。"""
            box = ctk.CTkFrame(parent, fg_color="transparent")
            box.pack(side="left", fill="y")
            return box

        # 分隔线：在同一分组卡片的相邻两行之间画一条细线
        _sep_state = {"card": None, "count": 0}

        def _mark_row(parent):
            """标记这一行属于哪个卡片，用于决定是否画分隔线。"""
            card = parent
            if _sep_state["card"] is not card:
                _sep_state["card"] = card
                _sep_state["count"] = 0
            _sep_state["count"] += 1
            return card

        def _draw_sep(parent):
            """在刚标记的行之后画分隔线。"""
            card = parent
            line = ctk.CTkFrame(card, height=1, fg_color=c["card_border"],
                                corner_radius=0)
            line.pack(fill="x", padx=16, pady=(0, 4))

        def switch_row(parent, title, subtitle, getter, setter):
            """开关行。CTkSwitch 回调不传参，故用适配器读取当前状态。"""
            _mark_row(parent)
            r = ctk.CTkFrame(parent, fg_color="transparent")
            r.pack(fill="x", padx=16, pady=7)
            box = _texts(r)
            ctk.CTkLabel(box, text=title, font=("微软雅黑", 13),
                         text_color=c["text_main"], anchor="w").pack(anchor="w")
            if subtitle:
                ctk.CTkLabel(box, text=subtitle, font=("微软雅黑", 11),
                             text_color=c["status_text"], anchor="w").pack(anchor="w")
            # 滑块（白圆点）在浅底上易与背景融为一体，这里给明确的
            # 轨道底色与描边，关闭 / 开启两种状态都能看出圆形
            _bg = c["card_bg"].lstrip("#")
            light = sum(int(_bg[i:i + 2], 16) for i in (0, 2, 4)) > 384
            knob = "#F1F5F9" if light else "#FFFFFF"
            sw = ctk.CTkSwitch(r, text="", width=46, height=26,
                                switch_width=40, switch_height=22,
                                fg_color="#94A3B8" if light else "#475569",
                                progress_color=c["score_color"],
                                button_color=knob,
                                button_hover_color="#E2E8F0" if light else "#F1F5F9",
                                border_width=2,
                                border_color="#64748B" if light else "#94A3B8",
                                command=lambda: setter(not getter()))
            if getter():
                sw.select()
            sw.pack(side="right", padx=(12, 0))
            _draw_sep(parent)
            return r

        def seg_row(parent, title, subtitle, values, current, on_change, width=170):
            """分段选择行。"""
            _mark_row(parent)
            r = ctk.CTkFrame(parent, fg_color="transparent")
            r.pack(fill="x", padx=16, pady=7)
            box = _texts(r)
            ctk.CTkLabel(box, text=title, font=("微软雅黑", 13),
                         text_color=c["text_main"], anchor="w").pack(anchor="w")
            if subtitle:
                ctk.CTkLabel(box, text=subtitle, font=("微软雅黑", 11),
                             text_color=c["status_text"], anchor="w").pack(anchor="w")
            seg = ctk.CTkSegmentedButton(
                r, values=values, width=width, height=32, corner_radius=16,
                font=("微软雅黑", 12), command=on_change)
            seg.set(current)
            seg.pack(side="right", padx=(12, 0))
            _draw_sep(parent)
            return r

        def option_row(parent, title, subtitle, values, current, on_change):
            """下拉选择行。"""
            _mark_row(parent)
            r = ctk.CTkFrame(parent, fg_color="transparent")
            r.pack(fill="x", padx=16, pady=7)
            box = _texts(r)
            ctk.CTkLabel(box, text=title, font=("微软雅黑", 13),
                         text_color=c["text_main"], anchor="w").pack(anchor="w")
            if subtitle:
                ctk.CTkLabel(box, text=subtitle, font=("微软雅黑", 11),
                             text_color=c["status_text"], anchor="w").pack(anchor="w")
            om = ctk.CTkOptionMenu(
                r, values=values, width=140, height=32, corner_radius=16,
                font=("微软雅黑", 12), dropdown_font=("微软雅黑", 12),
                fg_color=c["side_btn"], button_color=c["card_hover"],
                text_color=c["text_main"], dropdown_fg_color=c["card_bg"],
                dropdown_text_color=c["text_main"], command=on_change)
            om.set(current)
            om.pack(side="right", padx=(12, 0))
            _draw_sep(parent)
            return r

        def action_row(parent, title, subtitle, text, command, danger=False):
            """操作按钮行。"""
            _mark_row(parent)
            r = ctk.CTkFrame(parent, fg_color="transparent")
            r.pack(fill="x", padx=16, pady=7)
            box = _texts(r)
            ctk.CTkLabel(box, text=title, font=("微软雅黑", 13),
                         text_color=c["text_main"], anchor="w").pack(anchor="w")
            if subtitle:
                ctk.CTkLabel(box, text=subtitle, font=("微软雅黑", 11),
                             text_color=c["status_text"], anchor="w").pack(anchor="w")
            ctk.CTkButton(r, text=text, width=118, height=32, corner_radius=16,
                          font=("微软雅黑", 12, "bold"),
                          fg_color="#E5484D" if danger else c["side_btn"],
                          hover_color="#C93A3F" if danger else c["side_btn_hover"],
                          text_color="white" if danger else c["text_main"],
                          command=command).pack(side="right", padx=(12, 0))
            _draw_sep(parent)
            return r

        page = self._settings_page

        # ================= 外观 =================
        if page == "appearance":
            g = group("主题")
            _theme_label = {"light": "浅色", "dark": "深色", "system": "跟随系统"}
            seg_row(g, "配色模式", "主窗口配色；跟随系统会随 Windows 深浅色自动切换",
                    ["浅色", "深色", "跟随系统"],
                    _theme_label.get(self.current_theme, "浅色"),
                    lambda v: self.set_theme({"浅色": "light", "深色": "dark",
                                              "跟随系统": "system"}.get(v, "light")),
                    width=240)

            _panel_label = {"dark": "深色", "light": "浅色", "system": "跟随系统"}
            seg_row(g, "面板配色", "设置、数据、详情等弹出窗口的默认配色",
                    ["深色", "浅色", "跟随系统"],
                    _panel_label.get(self.all_data.get("panel_theme", "dark"), "深色"),
                    self.set_panel_theme, width=240)
            seg_row(g, "界面缩放", "同时缩放文字与控件",
                    ["90%", "100%", "110%"],
                    f"{int(self.all_data['ui_scale'] * 100)}%",
                    self.set_ui_scale, width=200)

            g = group("窗口与卡片")
            seg_row(g, "窗口圆角", "窗口四个角的圆润程度",
                    ["直角", "小", "中", "大"],
                    self._radius_label(self.corner_radius),
                    self.set_corner_radius, width=240)
            switch_row(g, "卡片悬浮高亮", "鼠标移入时卡片描边变色",
                       lambda: self.hover_effect, self.set_hover_effect)

        # ================= 计分 =================
        elif page == "scoring":
            g = group("加分")
            seg_row(g, "加分步长", "点击加分按钮时增加的分数",
                    ["+1", "+2", "+5"], f"+{self.point_value}",
                    lambda v: self.set_point_value(int(v[1:])), width=170)
            switch_row(g, "允许负分", "关闭后积分不会减到 0 以下",
                       lambda: self.allow_negative, self.set_allow_negative)

            g = group("里程碑")
            switch_row(g, "里程碑庆祝", "达到整数倍时弹出庆祝窗口",
                       lambda: self.celebration_on, self.set_celebration)
            seg_row(g, "庆祝阈值", "每隔多少分触发一次里程碑",
                    ["5 分", "10 分", "20 分"], f"{self.milestone_step} 分",
                    self.set_milestone_step, width=200)

        # ================= 动效 =================
        elif page == "animation":
            g = group("反馈动效")
            switch_row(g, "分数浮动动画", "加分时数字上浮并变色",
                       lambda: self.score_anim, self.set_score_anim)
            switch_row(g, "操作提示音", "加分、减分、抽中时播放轻提示音",
                       lambda: self.sound_on, self.set_sound)
            switch_row(g, "随机点名滚动", "抽选时姓名快速滚动",
                       lambda: self.roll_animation, self.set_roll_animation)
            option_row(g, "点名速度", "速度越快滚动越急促",
                       ["慢", "标准", "快"], self.roll_speed_label,
                       self.set_roll_speed)

        # ================= 课堂 =================
        elif page == "classroom":
            g = group("提问与互动")
            switch_row(g, "抽签不重复", "一轮内不会重复抽到同一个学生",
                       lambda: self.roll_no_repeat, self.set_roll_no_repeat)
            switch_row(g, "键盘快捷键", "1~6 加分、Shift+1~6 减分、空格点名、Ctrl+Z 撤销",
                       lambda: self.shortcuts_on, self.set_shortcuts)
            action_row(g, "光荣榜", "查看今日之星与全班排名",
                       "打开", self.open_honor)

            g = group("快捷积分规则")
            action_row(g, "编辑快捷规则", "自定义侧栏三个快捷按钮的名称与分值",
                       "编辑", self.open_rule_editor)
            for rule in self.all_data["quick_rules"]:
                delta = int(rule.get("delta", 0))
                sign = "+" if delta > 0 else ""
                ctk.CTkLabel(
                    scroll,
                    text=f"{rule.get('label')}：{sign}{delta} 分（先点选学生再点侧栏按钮）",
                    font=("微软雅黑", 11), text_color=c["status_text"], anchor="w"
                ).pack(fill="x", padx=18, pady=(0, 4))

        # ================= 窗口 =================
        elif page == "window":
            g = group("窗口行为")
            switch_row(g, "窗口置顶", "始终显示在所有窗口上层",
                       lambda: self.all_data["always_on_top"], self.set_topmost)
            switch_row(g, "启动即置顶", "打开程序后自动置顶",
                       lambda: self.start_topmost, self.set_start_topmost)
            switch_row(g, "迷你窗置顶", "悬浮小窗始终显示在最前",
                       lambda: self.mini_topmost, self.set_mini_topmost)

        # ================= 数据 =================
        elif page == "data":
            g = group("备份与恢复")
            action_row(g, "导出数据备份", "把学生、积分、设置、历史打包成 JSON 文件",
                       "导出备份", self.export_backup)
            action_row(g, "从备份恢复", "选择备份文件还原数据（会先自动备份当前数据）",
                       "恢复数据", self.import_backup)

            g = group("存档")
            action_row(g, "导出积分表", "把当前积分导出为 CSV 文件",
                       "导出 CSV", self.export_csv)
            action_row(g, "清空全部积分", "把所有学生的分数归零（可撤销）",
                       "全部清零", self.reset_all, danger=True)

            g = group("维护")
            action_row(g, "重置所有设置", "把外观、动效等偏好恢复默认",
                       "恢复默认", self.reset_settings)
            ctk.CTkLabel(scroll, text="所有设置修改后立即生效，并自动保存到 student_data.json",
                         font=("微软雅黑", 11), text_color=c["status_text"],
                         anchor="w").pack(fill="x", pady=(16, 8))

    def _close_settings(self, win):
        try:
            win.close()
        except Exception:
            pass
        self.settings_win = None

    def _radius_label(self, radius):
        return {0: "直角", 10: "小", 16: "中", 24: "大"}.get(radius, "中")

    def set_theme(self, theme):
        """切换配色模式：light / dark / system（跟随 Windows）。"""
        if theme not in ("light", "dark", "system") or theme == self.current_theme:
            return
        self.current_theme = theme
        self.c = THEME[resolve_theme(theme)]
        ctk.set_appearance_mode(theme)
        self.all_data["theme"] = theme
        save_data(self.all_data)
        self.apply_theme()
        label = {"light": "浅色", "dark": "深色", "system": "跟随系统"}.get(theme, theme)
        self.add_log(f"配色模式：{label}")

    def set_corner_radius(self, label):
        radius = {"直角": 0, "小": 10, "中": 16, "大": 24}.get(label, 16)
        self.corner_radius = radius
        self.all_data["corner_radius"] = radius
        save_data(self.all_data)
        # 主窗与已打开的面板都要立即生效
        self._sync_round_corners()
        for win in (self.settings_win, self.about_win):
            if win is not None and win.winfo_exists():
                win.sync_round()
        # 设置面板里的分段控件需要跟着更新选中项，直接重建最稳妥
        if self.menu_popup and self.menu_popup.winfo_exists():
            self.menu_popup.destroy()
            self.menu_popup = None
        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.destroy()
            self.settings_win = None
            self.open_settings()
        self.add_log(f"窗口圆角：{label}")

    def set_ui_scale(self, label):
        try:
            scale = float(label.rstrip("%")) / 100
        except Exception:
            return
        self.all_data["ui_scale"] = scale
        save_data(self.all_data)
        ctk.set_widget_scaling(scale)
        ctk.set_window_scaling(scale)
        self.add_log(f"界面缩放：{label}")

    def set_score_anim(self, value=None):
        # 无参调用时按当前值取反；CTkSwitch 的回调正是无参调用
        if value is None:
            value = not self.score_anim
        self.score_anim = bool(value)
        self.all_data["score_anim"] = self.score_anim
        save_data(self.all_data)
        self.add_log(f"分数动画：{'开启' if self.score_anim else '关闭'}")

    def set_celebration(self, value=None):
        # 无参调用时按当前值取反；CTkSwitch 的回调正是无参调用
        if value is None:
            value = not self.celebration_on
        self.celebration_on = bool(value)
        self.all_data["celebration"] = self.celebration_on
        save_data(self.all_data)
        self.add_log(f"里程碑庆祝：{'开启' if self.celebration_on else '关闭'}")

    def set_topmost(self, value=None):
        """设置窗口置顶。

        CTkSwitch 的回调是无参调用，此时按当前值取反；
        标题栏的「置顶」按钮走 toggle_topmost，同样是切换语义。
        """
        if value is None:
            value = not self.all_data["always_on_top"]
        state = bool(value)
        self.all_data["always_on_top"] = state
        self.attributes("-topmost", state)
        save_data(self.all_data)
        self.topmost_btn.configure(text="已置顶" if state else "置顶")
        self.add_log(f"📌 窗口置顶：{'开启' if state else '关闭'}")

    def set_hover_effect(self, value=None):
        # 无参调用时按当前值取反；CTkSwitch 的回调正是无参调用
        if value is None:
            value = not self.hover_effect
        """卡片悬浮高亮开关。"""
        self.hover_effect = bool(value)
        self.all_data["hover_effect"] = self.hover_effect
        save_data(self.all_data)
        self.add_log(f"卡片悬浮高亮：{'开启' if self.hover_effect else '关闭'}")

    def set_allow_negative(self, value=None):
        # 无参调用时按当前值取反；CTkSwitch 的回调正是无参调用
        if value is None:
            value = not self.allow_negative
        """是否允许负分。"""
        self.allow_negative = bool(value)
        self.all_data["allow_negative"] = self.allow_negative
        save_data(self.all_data)
        self.add_log(f"允许负分：{'开启' if self.allow_negative else '关闭'}")

    def set_milestone_step(self, label):
        """里程碑触发间隔。"""
        try:
            step = int(str(label).replace("分", "").strip())
        except Exception:
            return
        if step <= 0:
            return
        self.milestone_step = step
        self.all_data["milestone_step"] = step
        save_data(self.all_data)
        self.add_log(f"里程碑阈值：每 {step} 分")

    def set_roll_animation(self, value=None):
        # 无参调用时按当前值取反；CTkSwitch 的回调正是无参调用
        if value is None:
            value = not self.roll_animation
        """随机点名滚动开关。"""
        self.roll_animation = bool(value)
        self.all_data["roll_animation"] = self.roll_animation
        save_data(self.all_data)
        self.add_log(f"点名滚动：{'开启' if self.roll_animation else '关闭'}")

    @property
    def roll_speed_label(self):
        return {"slow": "慢", "normal": "标准", "fast": "快"}.get(
            self.all_data.get("roll_speed", "normal"), "标准")

    def set_roll_speed(self, label):
        """点名滚动速度。"""
        mapping = {"慢": "slow", "标准": "normal", "快": "fast"}
        value = mapping.get(label)
        if not value:
            return
        self.all_data["roll_speed"] = value
        save_data(self.all_data)
        self.add_log(f"点名速度：{label}")

    def set_start_topmost(self, value=None):
        # 无参调用时按当前值取反；CTkSwitch 的回调正是无参调用
        if value is None:
            value = not self.start_topmost
        """启动时是否自动置顶。"""
        self.start_topmost = bool(value)
        self.all_data["start_topmost"] = self.start_topmost
        save_data(self.all_data)
        self.add_log(f"启动即置顶：{'开启' if self.start_topmost else '关闭'}")

    def set_mini_topmost(self, value=None):
        """迷你悬浮窗是否置顶。"""
        # 无参调用时按当前值取反；CTkSwitch 的回调正是无参调用
        if value is None:
            value = not self.mini_topmost
        self.mini_topmost = bool(value)
        self.all_data["mini_topmost"] = self.mini_topmost
        save_data(self.all_data)
        self.add_log(f"迷你窗置顶：{'开启' if self.mini_topmost else '关闭'}")

    def set_roll_no_repeat(self, value=None):
        """抽签是否一轮内不重复。"""
        if value is None:
            value = not self.roll_no_repeat
        self.roll_no_repeat = bool(value)
        self.all_data["roll_no_repeat"] = self.roll_no_repeat
        self.roll_pool = []
        save_data(self.all_data)
        try:
            if self.roll_no_repeat:
                self.repeat_sw.select()
            else:
                self.repeat_sw.deselect()
        except Exception:
            pass
        self._refresh_roll_remain()
        self.add_log(f"抽签不重复：{'开启' if self.roll_no_repeat else '关闭'}")

    def set_shortcuts(self, value=None):
        """键盘快捷键开关。"""
        if value is None:
            value = not self.shortcuts_on
        self.shortcuts_on = bool(value)
        self.all_data["shortcuts"] = self.shortcuts_on
        save_data(self.all_data)
        self.add_log(f"键盘快捷键：{'开启' if self.shortcuts_on else '关闭'}")

    def set_sound(self, value=None):
        """操作提示音开关。"""
        if value is None:
            value = not self.sound_on
        self.sound_on = bool(value)
        self.all_data["sound"] = self.sound_on
        save_data(self.all_data)
        self.add_log(f"操作提示音：{'开启' if self.sound_on else '关闭'}")
        if self.sound_on:
            self._play_sound("add")

    def reset_settings(self):
        """把所有偏好设置恢复为默认值。"""
        if not messagebox.askyesno("恢复默认设置",
                                    "确定把所有设置恢复为默认值吗？\n（学生积分不受影响）"):
            return
        keep_students = self.all_data.get("students", {}).copy()
        defaults = json.loads(json.dumps(DEFAULT_DATA))
        defaults["students"] = keep_students
        # 主题保留当前选择，避免用户觉得界面突然变了
        defaults["theme"] = self.current_theme
        self.all_data = defaults
        save_data(self.all_data)
        # 重新加载各项
        self.current_theme = self.all_data["theme"]
        self.c = THEME[resolve_theme(self.current_theme)]
        ctk.set_appearance_mode(self.current_theme)
        self.corner_radius = self.all_data["corner_radius"]
        self.score_anim = self.all_data["score_anim"]
        self.celebration_on = self.all_data["celebration"]
        self.hover_effect = self.all_data["hover_effect"]
        self.allow_negative = self.all_data["allow_negative"]
        self.milestone_step = self.all_data["milestone_step"]
        self.roll_animation = self.all_data["roll_animation"]
        self.start_topmost = self.all_data["start_topmost"]
        self.mini_topmost = self.all_data["mini_topmost"]
        self.roll_no_repeat = self.all_data["roll_no_repeat"]
        self.shortcuts_on = self.all_data["shortcuts"]
        self.sound_on = self.all_data["sound"]
        self.roll_pool = []
        self.selected_student = None
        self.point_value = self.all_data["point_value"]
        self.attributes("-topmost", self.all_data["always_on_top"])
        self.topmost_btn.configure(
            text="已置顶" if self.all_data["always_on_top"] else "置顶")
        scale = self.all_data.get("ui_scale", 1.0)
        try:
            ctk.set_widget_scaling(scale)
            ctk.set_window_scaling(scale)
        except Exception:
            pass
        self.apply_theme()
        self._sync_round_corners()
        self.add_log("已恢复默认设置")
        # 重建设置面板，让所有控件显示为默认值
        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.destroy()
            self.settings_win = None
            self.open_settings()

    # ================= 课堂效率：快捷键 / 快捷积分 / 提示音 =================
    def _play_sound(self, kind):
        """播放轻量提示音（可在设置里关闭）。"""
        if not self.sound_on or not _HAS_WINSOUND:
            return
        tones = {
            "add": [(880, 50), (1180, 50)],
            "sub": [(420, 90)],
            "roll": [(1400, 22)],
            "win": [(880, 65), (1100, 65), (1320, 85)],
        }
        seq = tones.get(kind)
        if not seq:
            return
        # 放到后台线程播放，避免 Beep 阻塞界面
        def _run():
            try:
                for freq, dur in seq:
                    winsound.Beep(int(freq), int(dur))
            except Exception:
                pass
        threading.Thread(target=_run, daemon=True).start()

    def _on_key(self, event):
        """全局快捷键：1~6 加分 / Shift+1~6 减分 / 空格点名 / Ctrl+Z 撤销。"""
        if not self.shortcuts_on:
            return None
        # 正在输入文字（改名对话框等）时不拦截按键
        try:
            focus = self.focus_get()
        except Exception:
            focus = None
        if focus is not None:
            try:
                if focus.winfo_class() in ("Entry", "TEntry", "Text"):
                    return None
            except Exception:
                pass
        keysym = getattr(event, "keysym", "")
        state = getattr(event, "state", 0)
        ctrl = bool(state & 0x4)
        shift = bool(state & 0x1)

        if ctrl and keysym.lower() in ("z", "y"):
            (self.undo_action if keysym.lower() == "z" else self.redo_action)()
            return "break"
        if keysym == "space":
            self.toggle_random_call()
            return "break"
        if keysym.isdigit():
            idx = int(keysym) - 1
            names = list(self.scores.keys())
            if 0 <= idx < len(names):
                (self.sub_score if shift else self.add_score)(names[idx])
                return "break"
        return None

    # ---------- 选中学生 + 快捷积分 ----------
    def select_student(self, name):
        """单击卡片选中学生，作为快捷积分规则的作用目标。"""
        if name not in self.scores:
            return
        # 再点一次取消选中
        self.selected_student = None if self.selected_student == name else name
        self._refresh_selection()

    def _refresh_selection(self):
        """刷新卡片选中态：选中的卡片用主题色加粗描边。"""
        sel = self.selected_student
        # 卡片属于主窗，始终取主窗配色（面板构建期间 self.c 会临时换成面板配色）
        main_c = THEME[resolve_theme(self.current_theme)]
        for name, card in self.card_frames.items():
            try:
                if name == sel:
                    card.configure(border_width=3, border_color=main_c["score_color"])
                else:
                    card.configure(border_width=1, border_color=main_c["card_border"])
            except Exception:
                pass

    def apply_quick_rule(self, rule):
        """把一条快捷规则应用到当前选中的学生。"""
        name = self.selected_student
        label = rule.get("label", "快捷积分")
        delta = int(rule.get("delta", 0))
        if not name or name not in self.scores:
            self.add_log("⚠ 请先点一下学生卡片，再使用快捷积分")
            return
        old = self.scores[name]
        new = old + delta
        if new < 0 and not self.allow_negative:
            new = 0
        if new == old:
            self.add_log(f"⚠ {name} 已是 0 分，不能再减")
            return
        self.scores[name] = new
        self.push_undo({"type": "quick", "name": name, "old": old, "new": new})
        self.refresh_score(name)
        sign = "+" if delta > 0 else ""
        self.add_log(f"⚡ {name} {label} {sign}{delta} → {new} 分")
        self._record_event(name, delta, new, label)
        self.animate_score(name, up=(delta > 0))
        self._play_sound("add" if delta > 0 else "sub")
        self.check_milestone(name)

    # ---------- 抽签不重复 ----------
    def toggle_roll_repeat(self):
        """开关：一轮内不重复抽签。"""
        self.roll_no_repeat = bool(self.repeat_sw.get())
        self.all_data["roll_no_repeat"] = self.roll_no_repeat
        save_data(self.all_data)
        self.roll_pool = []      # 模式切换后重新开始一轮
        self._refresh_roll_remain()
        self.add_log(f"抽签不重复：{'开启' if self.roll_no_repeat else '关闭'}")

    def _refresh_roll_remain(self):
        """刷新点名框右下角的本轮剩余人数。"""
        try:
            if self.roll_no_repeat:
                left = len(self.roll_pool) if self.roll_pool else len(self.scores)
                self.roll_remain.configure(text=f"本轮剩 {left} 人")
            else:
                self.roll_remain.configure(text="")
        except Exception:
            pass

    def _rebuild_cards(self):
        """按当前缩放重建全部学生卡片。"""
        for w in list(self.card_area.winfo_children()):
            try:
                w.destroy()
            except Exception:
                pass
        for d in (self.card_frames, self.name_labels, self.score_labels,
                  self.unit_labels, self.add_btns, self.sub_btns,
                  self.clear_btns, self.name_refs):
            d.clear()
        self.build_cards()
        self.apply_theme()
        self._refresh_selection()

    # ---------- 光荣榜 ----------
    @_panel_theme_scope
    def open_honor(self):
        """光荣榜：展示当前积分前三名与全班排名。"""
        self.close_menu()
        if getattr(self, "honor_win", None) and self.honor_win.winfo_exists():
            self.honor_win.show_panel()
            return
        rank = sorted(self.scores.items(), key=lambda x: x[1], reverse=True)
        win = PanelWindow(self, "光荣榜", 460, 520)
        self.honor_win = win

        bar = ctk.CTkFrame(win, height=50, corner_radius=0,
                            fg_color=self.c["header_a"])
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        ttl = ctk.CTkLabel(bar, text="🏅 光荣榜", font=("微软雅黑", 15, "bold"),
                            text_color="white")
        ttl.pack(side="left", padx=18)
        for w in (bar, ttl):
            w.bind("<Button-1>", win.start_drag)
            w.bind("<B1-Motion>", win.do_drag)
        ctk.CTkButton(bar, text="", image=self.ctk_icon("icon-close", (20, 20)),
                      width=32, height=32, corner_radius=8,
                      fg_color=self.c["header_a"], hover_color="#E5484D",
                      command=win.close).pack(side="right", padx=(0, 12), pady=9)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=14)

        # 今日之星：前三名做成横向颁奖卡
        ctk.CTkLabel(body, text="今日之星", font=("微软雅黑", 13, "bold"),
                     text_color=self.c["section_title"], anchor="w"
                     ).pack(fill="x", pady=(0, 8))
        podium = ctk.CTkFrame(body, fg_color="transparent")
        podium.pack(fill="x", pady=(0, 12))
        medals = ["🥇", "🥈", "🥉"]
        for i, (name, score) in enumerate(rank[:3]):
            cell = ctk.CTkFrame(podium, fg_color=self.c["card_bg"], corner_radius=14,
                                 border_width=1, border_color=self.c["card_border"])
            cell.pack(side="left", expand=True, fill="both", padx=4)
            ctk.CTkLabel(cell, text=medals[i], font=("微软雅黑", 24)
                         ).pack(pady=(10, 0))
            ctk.CTkLabel(cell, text=name, font=("微软雅黑", 12, "bold"),
                         text_color=self.c["text_main"]).pack()
            ctk.CTkLabel(cell, text=str(score), font=("微软雅黑", 20, "bold"),
                         text_color=self.c["btn_add"]).pack(pady=(0, 10))

        # 全班排名
        ctk.CTkLabel(body, text="全班排名", font=("微软雅黑", 13, "bold"),
                     text_color=self.c["section_title"], anchor="w"
                     ).pack(fill="x", pady=(0, 6))
        scroll = ctk.CTkScrollableFrame(body, fg_color="transparent",
                                        scrollbar_button_color=self.c["card_border"])
        scroll.pack(fill="both", expand=True)
        for i, (name, score) in enumerate(rank, 1):
            row = ctk.CTkFrame(scroll, fg_color=self.c["card_hover"] if i % 2 else "transparent",
                                corner_radius=10)
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=f"{i}", font=("微软雅黑", 12, "bold"), width=32,
                         text_color=self.c["text_gray"]).pack(side="left", padx=6, pady=7)
            ctk.CTkLabel(row, text=name, font=("微软雅黑", 13),
                         text_color=self.c["text_main"]).pack(side="left")
            ctk.CTkLabel(row, text=f"{score} 分", font=("微软雅黑", 13, "bold"),
                         text_color=self.c["btn_add"]).pack(side="right", padx=10)
        win.show_panel()
        self._play_sound("win")

    # ================= 数据：历史快照 / 图表 / 周报 =================
    def _update_history(self):
        """把当前积分记进今天的快照，供趋势图和周报统计。"""
        try:
            today = time.strftime("%Y-%m-%d")
            hist = self.all_data.setdefault("history", {})
            hist[today] = {k: int(v) for k, v in self.scores.items()}
            # 只保留最近 60 天，避免存档无限膨胀
            if len(hist) > 60:
                for d in sorted(hist.keys())[:-60]:
                    hist.pop(d, None)
        except Exception:
            pass

    def _week_dates(self):
        """返回本周一到今天的日期列表。"""
        today = time.localtime()
        # 周一为一周起点（tm_wday: 周一=0）
        monday = time.mktime((today.tm_year, today.tm_mon, today.tm_mday,
                              0, 0, 0, 0, 0, -1)) - today.tm_wday * 86400
        return [time.strftime("%Y-%m-%d", time.localtime(monday + i * 86400))
                for i in range(today.tm_wday + 1)]

    def _daily_totals(self):
        """把历史快照算成「每天全班总分的增量」。"""
        hist = self.all_data.get("history", {})
        dates = sorted(hist.keys())
        if not dates:
            return {}
        # 记录每天结束时的总分，相邻两天相减即为当天全班加分
        totals = {d: sum(hist[d].values()) for d in dates}
        gains = {}
        prev = 0
        for d in dates:
            gains[d] = totals[d] - prev
            prev = totals[d]
        # 当天数据用实时分数覆盖，保证图表即时刷新
        today = time.strftime("%Y-%m-%d")
        if today in totals:
            gains[today] = sum(self.scores.values()) - (
                totals[dates[dates.index(today) - 1]] if dates.index(today) > 0 else 0)
        return gains

    @_panel_theme_scope
    def open_data(self):
        """数据中心：本周趋势图 + 各学生占比 + 周报导出。"""
        self.close_menu()
        if self.data_win and self.data_win.winfo_exists():
            self.data_win.show_panel()
            return
        win = PanelWindow(self, "数据中心", 720, 560)
        self.data_win = win

        bar = ctk.CTkFrame(win, height=50, corner_radius=0,
                            fg_color=self.c["header_a"])
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        ttl = ctk.CTkLabel(bar, text="📊 数据中心", font=("微软雅黑", 15, "bold"),
                            text_color="white")
        ttl.pack(side="left", padx=18)
        for w in (bar, ttl):
            w.bind("<Button-1>", win.start_drag)
            w.bind("<B1-Motion>", win.do_drag)
        ctk.CTkButton(bar, text="", image=self.ctk_icon("icon-close", (20, 20)),
                      width=32, height=32, corner_radius=8,
                      fg_color=self.c["header_a"], hover_color="#E5484D",
                      command=win.close).pack(side="right", padx=(0, 12), pady=9)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=14)

        # 数据概览：三个数字卡片
        stat_row = ctk.CTkFrame(body, fg_color="transparent")
        stat_row.pack(fill="x", pady=(0, 12))
        week_gain = sum(self._daily_totals().get(d, 0) for d in self._week_dates())
        stats = [
            ("全班总分", str(sum(self.scores.values()))),
            ("本周加分", f"{week_gain}"),
            ("学生人数", f"{len(self.scores)}"),
        ]
        for label, value in stats:
            cell = ctk.CTkFrame(stat_row, fg_color=self.c["card_bg"],
                                 corner_radius=14, border_width=1,
                                 border_color=self.c["card_border"])
            cell.pack(side="left", expand=True, fill="both", padx=5)
            ctk.CTkLabel(cell, text=value, font=("微软雅黑", 24, "bold"),
                         text_color=self.c["score_color"]).pack(pady=(12, 0))
            ctk.CTkLabel(cell, text=label, font=("微软雅黑", 11),
                         text_color=self.c["text_gray"]).pack(pady=(0, 12))

        ctk.CTkLabel(body, text="本周每日加分", font=("微软雅黑", 13, "bold"),
                     text_color=self.c["section_title"], anchor="w"
                     ).pack(fill="x", pady=(4, 6))
        self.chart = tkinter.Canvas(body, height=180, highlightthickness=0,
                                     bg=self.c["card_bg"])
        self.chart.pack(fill="x")
        self.chart.bind("<Configure>", lambda e: self._draw_chart())

        ctk.CTkButton(body, text="导出本周报告（HTML）", height=38,
                      corner_radius=19, font=("微软雅黑", 13, "bold"),
                      fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                      text_color="white", command=self.export_weekly
                      ).pack(pady=(14, 4), fill="x")
        win.show_panel()
        self.after(120, self._draw_chart)

    def _draw_chart(self):
        """在 Canvas 上画本周每日加分的折线图。"""
        try:
            cv = self.chart
            if not cv.winfo_exists():
                return
            cv.delete("all")
            c = self._panel_palette()
            # 窗口刚创建时画布可能还没完成映射（宽高为 1），这里做尺寸兜底，
            # 保证第一次绘制就能出图；映射后 <Configure> 会再精确重画一次。
            w = cv.winfo_width()
            h = cv.winfo_height()
            if w <= 50:
                w = max(cv.winfo_reqwidth(), 640)
            if h <= 50:
                h = 180
            gains = self._daily_totals()
            dates = self._week_dates()
            vals = [max(0, gains.get(d, 0)) for d in dates]
            top = max(vals) if vals and max(vals) > 0 else 1
            pad_l, pad_r, pad_t, pad_b = 44, 16, 16, 30
            plot_w = w - pad_l - pad_r
            plot_h = h - pad_t - pad_b
            # 坐标轴
            cv.create_line(pad_l, pad_t, pad_l, pad_t + plot_h,
                           fill=c["card_border"])
            cv.create_line(pad_l, pad_t + plot_h, pad_l + plot_w,
                           pad_t + plot_h, fill=c["card_border"])
            # 刻度
            for i in range(3):
                y = pad_t + plot_h - plot_h * i / 2
                cv.create_text(pad_l - 8, y, text=str(int(top * i / 2)),
                               fill=c["text_gray"], anchor="e",
                               font=("微软雅黑", 10))
            # 折线与数据点
            n = len(vals)
            pts = []
            for i, v in enumerate(vals):
                x = pad_l + (plot_w * (i + 0.5) / n if n else 0)
                y = pad_t + plot_h - (plot_h * v / top)
                pts.append((x, y, v, dates[i]))
            if len(pts) > 1:
                flat = []
                for x, y, _v, _d in pts:
                    flat += [x, y]
                cv.create_line(*flat, fill=c["score_color"], width=2,
                               smooth=False)
            for x, y, v, d in pts:
                cv.create_oval(x - 4, y - 4, x + 4, y + 4,
                               fill=c["score_color"], outline="")
                cv.create_text(x, y - 12, text=str(v), fill=c["text_main"],
                               font=("微软雅黑", 10, "bold"))
                cv.create_text(x, pad_t + plot_h + 12, text=d[5:],
                               fill=c["text_gray"], font=("微软雅黑", 9))
        except Exception as e:
            self.log_error("绘制趋势图", e)

    def export_weekly(self):
        """导出本周积分报告（HTML，可直接打印或发家长群）。"""
        try:
            dates = self._week_dates()
            gains = self._daily_totals()
            week_gain = sum(gains.get(d, 0) for d in dates)
            hist = self.all_data.get("history", {})
            # 本周初（周一前一天）的基准分，用于算每人本周进步
            names = list(self.scores.keys())
            base = {}
            if dates:
                before = sorted([d for d in hist if d < dates[0]])
                if before:
                    base = hist[before[-1]]
            rows = []
            for i, (name, score) in enumerate(
                    sorted(self.scores.items(), key=lambda x: x[1], reverse=True), 1):
                start = int(base.get(name, 0))
                rows.append((i, name, score, score - start))

            html = [f"<!doctype html><meta charset='utf-8'>",
                    f"<title>WinTally 周报 {time.strftime('%Y-%m-%d')}</title>",
                    "<style>body{font-family:'Microsoft YaHei',sans-serif;"
                    "max-width:760px;margin:40px auto;color:#1f2937}"
                    "h1{color:#2563eb;font-size:24px}"
                    "table{border-collapse:collapse;width:100%;margin-top:16px}"
                    "th,td{border:1px solid #d1d5db;padding:8px 10px;font-size:14px}"
                    "th{background:#eff6ff;color:#1e40af;text-align:left}"
                    ".muted{color:#6b7280;font-size:13px}"
                    ".blank{height:26px}</style>",
                    f"<h1>课堂积分周报</h1>",
                    f"<div class='muted'>班级：{self.all_data.get('current_class','默认班级')}"
                    f" ｜ 统计周期：{dates[0] if dates else '-'} ~ {time.strftime('%Y-%m-%d')}"
                    f" ｜ 全班本周共加 {week_gain} 分</div>",
                    "<table><tr><th>排名</th><th>姓名</th><th>当前积分</th>"
                    "<th>本周进步</th><th>评语</th></tr>"]
            for i, name, score, delta in rows:
                sign = "+" if delta > 0 else ""
                html.append(f"<tr><td>{i}</td><td>{name}</td><td>{score}</td>"
                            f"<td>{sign}{delta}</td><td class='blank'></td></tr>")
            html.append("</table>")
            html.append("<h3>每日加分</h3><table><tr><th>日期</th><th>全班加分</th></tr>")
            for d in dates:
                html.append(f"<tr><td>{d}</td><td>{gains.get(d,0)}</td></tr>")
            html.append("</table>")
            html.append(f"<p class='muted'>由 WinTally V{APP_VERSION} 于 "
                        f"{time.strftime('%Y-%m-%d %H:%M')} 自动生成</p>")

            path = os.path.join(app_dir(), f"课堂周报_{time.strftime('%Y%m%d')}.html")
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(html))
            self.add_log(f"📄 周报已导出：{os.path.basename(path)}")
            webbrowser.open("file:///" + path.replace("\\", "/"))
        except Exception as e:
            self.log_error("导出周报", e)
            messagebox.showerror("导出失败", f"无法生成周报：\n{e}")

    # ================= 学生管理 =================
    @_panel_theme_scope
    def open_students(self):
        """学生管理：增删学生、调整人数。"""
        self.close_menu()
        if getattr(self, "students_win", None) and self.students_win.winfo_exists():
            self.students_win.show_panel()
            return
        win = PanelWindow(self, "学生管理", 460, 560)
        self.students_win = win

        bar = ctk.CTkFrame(win, height=50, corner_radius=0,
                            fg_color=self.c["header_a"])
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        ttl = ctk.CTkLabel(bar, text="👥 学生管理", font=("微软雅黑", 15, "bold"),
                            text_color="white")
        ttl.pack(side="left", padx=18)
        for w in (bar, ttl):
            w.bind("<Button-1>", win.start_drag)
            w.bind("<B1-Motion>", win.do_drag)
        ctk.CTkButton(bar, text="", image=self.ctk_icon("icon-close", (20, 20)),
                      width=32, height=32, corner_radius=8,
                      fg_color=self.c["header_a"], hover_color="#E5484D",
                      command=win.close).pack(side="right", padx=(0, 12), pady=9)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=12)

        # 添加学生
        add_row = ctk.CTkFrame(body, fg_color="transparent")
        add_row.pack(fill="x", pady=(0, 10))
        name_entry = ctk.CTkEntry(add_row, placeholder_text="输入学生姓名",
                                   height=34, corner_radius=17,
                                   font=("微软雅黑", 12))
        name_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(add_row, text="添加", width=76, height=34, corner_radius=17,
                      font=("微软雅黑", 12, "bold"),
                      fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                      text_color="white",
                      command=lambda: self._add_student_from(name_entry)
                      ).pack(side="right")

        ctk.CTkLabel(body, text="双击主页学生姓名可直接改名",
                     font=("微软雅黑", 11), text_color=self.c["status_text"],
                     anchor="w").pack(fill="x", pady=(0, 8))

        # 批量人数设置：一次把班级人数调到位（最多 45 人）
        count_row = ctk.CTkFrame(body, fg_color=self.c["card_bg"], corner_radius=12,
                                  border_width=1, border_color=self.c["card_border"])
        count_row.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(count_row, text="班级人数", font=("微软雅黑", 12, "bold"),
                     text_color=self.c["text_main"]).pack(side="left", padx=(12, 8), pady=10)
        count_entry = ctk.CTkEntry(count_row, width=70, height=32, corner_radius=16,
                                    font=("微软雅黑", 12))
        count_entry.insert(0, str(len(self.scores)))
        count_entry.pack(side="left")
        ctk.CTkLabel(count_row, text="人（上限 45）", font=("微软雅黑", 11),
                     text_color=self.c["text_gray"]).pack(side="left", padx=(6, 8))
        ctk.CTkButton(count_row, text="应用", width=70, height=32, corner_radius=16,
                      font=("微软雅黑", 12, "bold"),
                      fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                      text_color="white",
                      command=lambda: self._set_student_count(count_entry)
                      ).pack(side="right", padx=(0, 10))

        # 学生列表
        self.students_scroll = ctk.CTkScrollableFrame(
            body, fg_color="transparent",
            scrollbar_button_color=self.c["card_border"])
        self.students_scroll.pack(fill="both", expand=True)
        self._render_student_rows()
        win.show_panel()

    def _render_student_rows(self):
        for w in list(self.students_scroll.winfo_children()):
            w.destroy()
        for name in list(self.scores.keys()):
            row = ctk.CTkFrame(self.students_scroll, fg_color=self.c["card_bg"],
                                corner_radius=10, border_width=1,
                                border_color=self.c["card_border"])
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=name, font=("微软雅黑", 13),
                         text_color=self.c["text_main"]).pack(side="left", padx=12, pady=8)
            ctk.CTkButton(row, text="删除", width=64, height=28, corner_radius=14,
                          font=("微软雅黑", 11, "bold"),
                          fg_color="#E5484D", hover_color="#C93A3F",
                          text_color="white",
                          command=lambda n=name: self._remove_student(n)
                          ).pack(side="right", padx=8, pady=6)

    def _add_student_from(self, entry):
        name = entry.get().strip()
        if not name:
            self.add_log("⚠ 请输入学生姓名")
            return
        if name in self.scores:
            self.add_log(f"⚠ 学生「{name}」已存在")
            return
        if len(self.scores) >= 45:
            self.add_log("⚠ 最多支持 45 名学生")
            return
        self._add_student(name)
        entry.delete(0, "end")

    def _set_student_count(self, entry):
        """一次性把班级人数调整到指定值（上限 45 人）。"""
        try:
            n = int(str(entry.get()).strip())
        except Exception:
            self.add_log("⚠ 请输入有效的人数")
            return
        n = max(1, min(45, n))
        cur = len(self.scores)
        if n == cur:
            self.add_log(f"⚠ 当前已经是 {n} 人")
            return
        if n < cur:
            if not messagebox.askyesno(
                    "减少人数",
                    f"将从 {cur} 人减少到 {n} 人，多余的 {cur - n} 名学生"
                    f"（按列表末尾）会被删除。确定继续吗？"):
                return
            for name in list(self.scores.keys())[n:]:
                if self.selected_student == name:
                    self.selected_student = None
                self.scores.pop(name, None)
        else:
            i = 1
            while len(self.scores) < n:
                name = f"学生{i}"
                i += 1
                if name in self.scores:
                    continue
                self.scores[name] = 0
        self.all_data["students"] = self.scores
        save_data(self.all_data)
        self._rebuild_cards()
        self.add_log(f"👥 班级人数已设为 {n} 人")
        if getattr(self, "students_win", None) and self.students_win.winfo_exists():
            self._render_student_rows()
            try:
                entry.delete(0, "end")
                entry.insert(0, str(n))
            except Exception:
                pass

    def _add_student(self, name):
        """真正添加学生：写入数据并重建卡片。"""
        self.scores[name] = 0
        self.all_data["students"] = self.scores
        save_data(self.all_data)
        self._rebuild_cards()
        self.add_log(f"➕ 已添加学生：{name}")
        if getattr(self, "students_win", None) and self.students_win.winfo_exists():
            self._render_student_rows()

    def _remove_student(self, name):
        if len(self.scores) <= 1:
            self.add_log("⚠ 至少保留 1 名学生")
            return
        if not messagebox.askyesno("删除学生", f"确定删除「{name}」吗？\n该学生的积分记录会一并移除。"):
            return
        self.scores.pop(name, None)
        self.all_data["students"] = self.scores
        if self.selected_student == name:
            self.selected_student = None
        save_data(self.all_data)
        self._rebuild_cards()
        self.add_log(f"➖ 已删除学生：{name}")
        if getattr(self, "students_win", None) and self.students_win.winfo_exists():
            self._render_student_rows()

    # ================= 分组 PK =================
    @_panel_theme_scope
    def open_group(self):
        """分组 PK：把全班平均分成若干组，按组统计总分。"""
        self.close_menu()
        if self.group_win and self.group_win.winfo_exists():
            self.group_win.show_panel()
            return
        win = PanelWindow(self, "分组 PK", 520, 560)
        self.group_win = win

        bar = ctk.CTkFrame(win, height=50, corner_radius=0,
                            fg_color=self.c["header_a"])
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        ttl = ctk.CTkLabel(bar, text="👥 分组 PK", font=("微软雅黑", 15, "bold"),
                            text_color="white")
        ttl.pack(side="left", padx=18)
        for w in (bar, ttl):
            w.bind("<Button-1>", win.start_drag)
            w.bind("<B1-Motion>", win.do_drag)
        ctk.CTkButton(bar, text="", image=self.ctk_icon("icon-close", (20, 20)),
                      width=32, height=32, corner_radius=8,
                      fg_color=self.c["header_a"], hover_color="#E5484D",
                      command=win.close).pack(side="right", padx=(0, 12), pady=9)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=12)

        ctl = ctk.CTkFrame(body, fg_color="transparent")
        ctl.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(ctl, text="分成", font=("微软雅黑", 12),
                     text_color=self.c["text_main"]).pack(side="left")
        self.group_count = ctk.CTkOptionMenu(
            ctl, values=["2 组", "3 组", "4 组"], width=90, height=30,
            corner_radius=15, font=("微软雅黑", 12),
            fg_color=self.c["side_btn"], button_color=self.c["card_hover"],
            text_color=self.c["text_main"], dropdown_fg_color=self.c["card_bg"],
            dropdown_text_color=self.c["text_main"])
        self.group_count.set("3 组")
        self.group_count.pack(side="left", padx=6)
        ctk.CTkButton(ctl, text="重新分组", width=86, height=30, corner_radius=15,
                      font=("微软雅黑", 12, "bold"),
                      fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                      text_color="white", command=self._build_groups
                      ).pack(side="left", padx=4)
        ctk.CTkButton(ctl, text="全组 +1", width=80, height=30, corner_radius=15,
                      font=("微软雅黑", 12, "bold"),
                      fg_color=self.c["side_btn"], hover_color=self.c["side_btn_hover"],
                      text_color=self.c["text_main"], command=self._all_groups_add
                      ).pack(side="right")

        self.group_scroll = ctk.CTkScrollableFrame(
            body, fg_color="transparent",
            scrollbar_button_color=self.c["card_border"])
        self.group_scroll.pack(fill="both", expand=True)
        self._render_groups()
        win.show_panel()

    def _build_groups(self):
        """把当前学生平均分成 N 组。"""
        try:
            n = int(self.group_count.get().replace("组", "").strip())
        except Exception:
            n = 3
        names = list(self.scores.keys())
        groups = {f"第{i+1}组": {"members": [], "score": 0} for i in range(n)}
        # 按积分从高到低轮流分配，避免强弱过于集中
        for idx, (name, _score) in enumerate(
                sorted(self.scores.items(), key=lambda x: x[1], reverse=True)):
            groups[f"第{idx % n + 1}组"]["members"].append(name)
        self.all_data["groups"] = groups
        save_data(self.all_data)
        self._render_groups()
        self.add_log(f"👥 已重新分组：共 {n} 组")

    def _render_groups(self):
        for w in list(self.group_scroll.winfo_children()):
            w.destroy()
        groups = self.all_data.get("groups") or {}
        if not groups:
            ctk.CTkLabel(self.group_scroll,
                         text="还没有分组，点上面的「重新分组」即可自动分配",
                         font=("微软雅黑", 12),
                         text_color=self.c["status_text"]).pack(pady=20)
            return
        # 每组总分 = 组内成员当前积分之和
        scored = {}
        for gname, info in groups.items():
            member_scores = [self.scores.get(m, 0) for m in info.get("members", [])]
            scored[gname] = sum(member_scores)
        best = max(scored.values()) if scored else 0
        for gname, info in groups.items():
            card = ctk.CTkFrame(self.group_scroll, fg_color=self.c["card_bg"],
                                corner_radius=12, border_width=2,
                                border_color=self.c["score_color"]
                                if scored[gname] == best and best > 0
                                else self.c["card_border"])
            card.pack(fill="x", pady=5)
            top = ctk.CTkFrame(card, fg_color="transparent")
            top.pack(fill="x", padx=12, pady=(8, 2))
            ctk.CTkLabel(top, text=gname, font=("微软雅黑", 13, "bold"),
                         text_color=self.c["text_main"]).pack(side="left")
            ctk.CTkLabel(top, text=f"{scored[gname]} 分",
                         font=("微软雅黑", 15, "bold"),
                         text_color=self.c["btn_add"]).pack(side="right")
            ctk.CTkLabel(card, text="、".join(info.get("members", [])),
                         font=("微软雅黑", 11), text_color=self.c["text_gray"],
                         anchor="w", wraplength=420).pack(fill="x", padx=12, pady=(0, 4))
            brow = ctk.CTkFrame(card, fg_color="transparent")
            brow.pack(fill="x", padx=12, pady=(0, 10))
            ctk.CTkButton(brow, text="全组加分", width=92, height=28,
                          corner_radius=14, font=("微软雅黑", 11, "bold"),
                          fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                          text_color="white",
                          command=lambda g=gname: self._group_add(g)
                          ).pack(side="left")

    def _group_add(self, group_name):
        """给某一组的所有成员加分。"""
        info = (self.all_data.get("groups") or {}).get(group_name)
        if not info:
            return
        count = 0
        for m in info.get("members", []):
            if m in self.scores:
                self.scores[m] += self.point_value
                count += 1
        if count:
            for m in info.get("members", []):
                if m in self.scores:
                    self.refresh_score(m)
            self._play_sound("add")
            self.add_log(f"👥 {group_name} 全组 +{self.point_value}（{count} 人）")
        self._render_groups()

    def _all_groups_add(self):
        groups = self.all_data.get("groups") or {}
        for gname in list(groups.keys()):
            self._group_add(gname)

    # ================= 多班级 =================
    @_panel_theme_scope
    def open_class_mgr(self):
        """班级管理：新建、切换、删除班级，每个班独立存档。"""
        self.close_menu()
        if self.class_win and self.class_win.winfo_exists():
            self.class_win.show_panel()
            return
        win = PanelWindow(self, "班级管理", 440, 500)
        self.class_win = win

        bar = ctk.CTkFrame(win, height=50, corner_radius=0,
                            fg_color=self.c["header_a"])
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        ttl = ctk.CTkLabel(bar, text="🏫 班级管理", font=("微软雅黑", 15, "bold"),
                            text_color="white")
        ttl.pack(side="left", padx=18)
        for w in (bar, ttl):
            w.bind("<Button-1>", win.start_drag)
            w.bind("<B1-Motion>", win.do_drag)
        ctk.CTkButton(bar, text="", image=self.ctk_icon("icon-close", (20, 20)),
                      width=32, height=32, corner_radius=8,
                      fg_color=self.c["header_a"], hover_color="#E5484D",
                      command=win.close).pack(side="right", padx=(0, 12), pady=9)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=12)

        add_row = ctk.CTkFrame(body, fg_color="transparent")
        add_row.pack(fill="x", pady=(0, 10))
        entry = ctk.CTkEntry(add_row, placeholder_text="输入班级名称", height=34,
                              corner_radius=17, font=("微软雅黑", 12))
        entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(add_row, text="新建", width=76, height=34, corner_radius=17,
                      font=("微软雅黑", 12, "bold"),
                      fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                      text_color="white",
                      command=lambda: self._new_class(entry)).pack(side="right")

        self.class_scroll = ctk.CTkScrollableFrame(
            body, fg_color="transparent",
            scrollbar_button_color=self.c["card_border"])
        self.class_scroll.pack(fill="both", expand=True)
        self._render_classes()
        win.show_panel()

    def _class_names(self):
        cur = self.all_data.get("current_class", "默认班级")
        names = [cur] + [n for n in self.all_data.get("classes", {}) if n != cur]
        return names

    def _render_classes(self):
        for w in list(self.class_scroll.winfo_children()):
            w.destroy()
        cur = self.all_data.get("current_class", "默认班级")
        for name in self._class_names():
            row = ctk.CTkFrame(self.class_scroll, fg_color=self.c["card_bg"],
                                corner_radius=10, border_width=2,
                                border_color=self.c["score_color"]
                                if name == cur else self.c["card_border"])
            row.pack(fill="x", pady=3)
            tag = "（当前）" if name == cur else ""
            ctk.CTkLabel(row, text=f"{name}{tag}", font=("微软雅黑", 13),
                         text_color=self.c["text_main"]).pack(side="left", padx=12, pady=8)
            if name != cur:
                ctk.CTkButton(row, text="切换", width=64, height=28, corner_radius=14,
                              font=("微软雅黑", 11, "bold"),
                              fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                              text_color="white",
                              command=lambda n=name: self._switch_class(n)
                              ).pack(side="right", padx=8, pady=6)
                ctk.CTkButton(row, text="删除", width=58, height=28, corner_radius=14,
                              font=("微软雅黑", 11),
                              fg_color="#E5484D", hover_color="#C93A3F",
                              text_color="white",
                              command=lambda n=name: self._delete_class(n)
                              ).pack(side="right", pady=6)

    def _new_class(self, entry):
        name = entry.get().strip()
        if not name:
            self.add_log("⚠ 请输入班级名称")
            return
        if name in self._class_names():
            self.add_log(f"⚠ 班级「{name}」已存在")
            return
        self.all_data.setdefault("classes", {})[name] = {
            "学生1": 0, "学生2": 0, "学生3": 0,
            "学生4": 0, "学生5": 0, "学生6": 0,
        }
        save_data(self.all_data)
        self._render_classes()
        self.add_log(f"🏫 已新建班级：{name}")
        entry.delete(0, "end")

    def _switch_class(self, target):
        """切换班级：先把当前班级存档，再载入目标班级。"""
        cur = self.all_data.get("current_class", "默认班级")
        classes = self.all_data.setdefault("classes", {})
        classes[cur] = dict(self.scores)
        self.scores = {k: int(v) for k, v in classes.get(target, {}).items()}
        if not self.scores:
            self.scores = {"学生1": 0}
        self.all_data["students"] = self.scores
        self.all_data["current_class"] = target
        self.selected_student = None
        save_data(self.all_data)
        self._rebuild_cards()
        self._render_classes()
        self.add_log(f"🏫 已切换到班级：{target}")

    def _delete_class(self, name):
        if not messagebox.askyesno("删除班级", f"确定删除「{name}」吗？\n该班积分数据会一并删除。"):
            return
        self.all_data.get("classes", {}).pop(name, None)
        save_data(self.all_data)
        self._render_classes()
        self.add_log(f"🏫 已删除班级：{name}")

    # ================= 课堂计时器 =================
    @_panel_theme_scope
    def open_timer(self):
        """课堂计时器：倒计时到点提示。"""
        self.close_menu()
        if self.timer_win and self.timer_win.winfo_exists():
            self.timer_win.show_panel()
            return
        win = PanelWindow(self, "课堂计时", 340, 400)
        self.timer_win = win

        bar = ctk.CTkFrame(win, height=50, corner_radius=0,
                            fg_color=self.c["header_a"])
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        ttl = ctk.CTkLabel(bar, text="⏱ 课堂计时", font=("微软雅黑", 15, "bold"),
                            text_color="white")
        ttl.pack(side="left", padx=18)
        for w in (bar, ttl):
            w.bind("<Button-1>", win.start_drag)
            w.bind("<B1-Motion>", win.do_drag)
        ctk.CTkButton(bar, text="", image=self.ctk_icon("icon-close", (20, 20)),
                      width=32, height=32, corner_radius=4,
                      fg_color=self.c["header_a"], hover_color="#E5484D",
                      command=win.close).pack(side="right", padx=(0, 12), pady=9)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=16)

        self.timer_label = ctk.CTkLabel(body, text="05:00",
                                         font=("微软雅黑", 52, "bold"),
                                         text_color=self.c["score_color"])
        self.timer_label.pack(pady=(6, 12))

        # 预设时长
        presets = ctk.CTkFrame(body, fg_color="transparent")
        presets.pack(fill="x", pady=(0, 12))
        for m in (1, 3, 5, 10, 15):
            ctk.CTkButton(presets, text=f"{m}分", width=54, height=32,
                          corner_radius=16, font=("微软雅黑", 11, "bold"),
                          fg_color=self.c["side_btn"],
                          hover_color=self.c["side_btn_hover"],
                          text_color=self.c["text_main"],
                          command=lambda mm=m: self._timer_set(mm)
                          ).pack(side="left", padx=3)

        btns = ctk.CTkFrame(body, fg_color="transparent")
        btns.pack(fill="x", pady=(0, 8))
        self.timer_btn = ctk.CTkButton(
            btns, text="开始", height=40, corner_radius=20,
            font=("微软雅黑", 14, "bold"),
            fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
            text_color="white", command=self._timer_toggle)
        self.timer_btn.pack(fill="x")
        ctk.CTkButton(btns, text="重置", height=34, corner_radius=17,
                      font=("微软雅黑", 12),
                      fg_color=self.c["side_btn"],
                      hover_color=self.c["side_btn_hover"],
                      text_color=self.c["text_main"],
                      command=self._timer_reset).pack(fill="x", pady=(8, 0))

        self.timer_left = int(self.all_data.get("timer_minutes", 5)) * 60
        self._timer_render()
        win.show_panel()

    def _timer_set(self, minutes):
        self.all_data["timer_minutes"] = minutes
        save_data(self.all_data)
        self._timer_reset()

    def _timer_reset(self):
        self.timer_running = False
        if self.timer_job:
            try:
                self.after_cancel(self.timer_job)
            except Exception:
                pass
            self.timer_job = None
        self.timer_left = int(self.all_data.get("timer_minutes", 5)) * 60
        try:
            self.timer_btn.configure(text="开始")
        except Exception:
            pass
        self._timer_render()

    def _timer_toggle(self):
        if self.timer_running:
            self.timer_running = False
            if self.timer_job:
                try:
                    self.after_cancel(self.timer_job)
                except Exception:
                    pass
                self.timer_job = None
            self.timer_btn.configure(text="继续")
        else:
            if self.timer_left <= 0:
                self.timer_left = int(self.all_data.get("timer_minutes", 5)) * 60
            self.timer_running = True
            self.timer_btn.configure(text="暂停")
            self._timer_tick()

    def _timer_tick(self):
        if not self.timer_running:
            return
        self.timer_left = max(0, self.timer_left - 1)
        self._timer_render()
        if self.timer_left <= 0:
            self.timer_running = False
            self.timer_btn.configure(text="开始")
            self._play_sound("win")
            try:
                messagebox.showinfo("时间到", "课堂计时结束！")
            except Exception:
                pass
            return
        self.timer_job = self.after(1000, self._timer_tick)

    def _timer_render(self):
        try:
            m, s = divmod(max(0, self.timer_left), 60)
            text = f"{m:02d}:{s:02d}"
            color = "#E5484D" if self.timer_left <= 10 else self.c["score_color"]
            self.timer_label.configure(text=text, text_color=color)
        except Exception:
            pass

    # ================= 操作记录弹窗 =================
    @_panel_theme_scope
    def open_log_viewer(self):
        """弹窗查看本次运行的完整操作记录。"""
        self.close_menu()
        if getattr(self, "log_win", None) and self.log_win.winfo_exists():
            self.log_win.show_panel()
            self._refresh_log_viewer()
            return
        win = PanelWindow(self, "操作记录", 620, 560)
        self.log_win = win

        bar = ctk.CTkFrame(win, height=50, corner_radius=0,
                            fg_color=self.c["header_a"])
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        ttl = ctk.CTkLabel(bar, text="📜 操作记录", font=("微软雅黑", 15, "bold"),
                            text_color="white")
        ttl.pack(side="left", padx=18)
        for w in (bar, ttl):
            w.bind("<Button-1>", win.start_drag)
            w.bind("<B1-Motion>", win.do_drag)
        ctk.CTkButton(bar, text="", image=self.ctk_icon("icon-close", (20, 20)),
                      width=32, height=32, corner_radius=8,
                      fg_color=self.c["header_a"], hover_color="#E5484D",
                      command=win.close).pack(side="right", padx=(0, 12), pady=9)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=14, pady=12)

        self.log_text = ctk.CTkTextbox(
            body, corner_radius=12, font=("微软雅黑", 12), spacing2=3,
            fg_color=self.c["log_bg"], border_color=self.c["log_border"],
            border_width=1, text_color=self.c["text_main"])
        self.log_text.pack(fill="both", expand=True)

        btns = ctk.CTkFrame(body, fg_color="transparent")
        btns.pack(fill="x", pady=(10, 0))
        ctk.CTkButton(btns, text="复制全部", width=100, height=32, corner_radius=16,
                      font=("微软雅黑", 12), fg_color=self.c["side_btn"],
                      hover_color=self.c["side_btn_hover"],
                      text_color=self.c["text_main"],
                      command=self._copy_logs).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="打开日志文件", width=120, height=32, corner_radius=16,
                      font=("微软雅黑", 12), fg_color=self.c["side_btn"],
                      hover_color=self.c["side_btn_hover"],
                      text_color=self.c["text_main"],
                      command=self._open_log_file).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="刷新", width=80, height=32, corner_radius=16,
                      font=("微软雅黑", 12), fg_color=self.c["side_btn"],
                      hover_color=self.c["side_btn_hover"],
                      text_color=self.c["text_main"],
                      command=self._refresh_log_viewer).pack(side="right")

        self._refresh_log_viewer()
        win.show_panel()

    def _refresh_log_viewer(self):
        """把内存里的完整日志刷进弹窗（最新的在最上面）。"""
        try:
            box = self.log_text
            box.configure(state="normal")
            box.delete("1.0", "end")
            for line in reversed(self.session_logs):
                box.insert("end", line + "\n")
            box.configure(state="disabled")
        except Exception:
            pass

    def _copy_logs(self):
        try:
            self.clipboard_clear()
            self.clipboard_append("\n".join(self.session_logs))
            self.add_log("已复制操作记录到剪贴板")
        except Exception as e:
            self.log_error("复制操作记录", e)

    def _open_log_file(self):
        """用系统默认程序打开本次运行的日志文件。"""
        path = getattr(self, "log_path", None)
        # 兜底：当前日志路径缺失时，找目录里最新的 .log
        if not path or not os.path.exists(path):
            try:
                cands = [os.path.join(app_dir(), f) for f in os.listdir(app_dir())
                         if f.startswith("WinTally日志_") and f.endswith(".log")]
                if cands:
                    path = max(cands, key=os.path.getmtime)
            except Exception:
                path = None
        if not path or not os.path.exists(path):
            messagebox.showinfo("提示", "还没有日志文件，做几步操作后会自动生成。")
            return
        try:
            os.startfile(path)
        except Exception as e:
            self.log_error("打开日志文件", e)
            messagebox.showerror("打开失败", f"无法打开日志文件：\n{path}\n{e}")

    # ================= 快捷规则编辑 =================
    @_panel_theme_scope
    def open_rule_editor(self):
        """编辑侧栏那三条快捷积分规则的名称与分值。"""
        self.close_menu()
        if getattr(self, "rule_win", None) and self.rule_win.winfo_exists():
            self.rule_win.show_panel()
            return
        win = PanelWindow(self, "快捷积分规则", 520, 420)
        self.rule_win = win

        bar = ctk.CTkFrame(win, height=50, corner_radius=0,
                            fg_color=self.c["header_a"])
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        ttl = ctk.CTkLabel(bar, text="⚡ 快捷积分规则", font=("微软雅黑", 15, "bold"),
                            text_color="white")
        ttl.pack(side="left", padx=18)
        for w in (bar, ttl):
            w.bind("<Button-1>", win.start_drag)
            w.bind("<B1-Motion>", win.do_drag)
        ctk.CTkButton(bar, text="", image=self.ctk_icon("icon-close", (20, 20)),
                      width=32, height=32, corner_radius=8,
                      fg_color=self.c["header_a"], hover_color="#E5484D",
                      command=win.close).pack(side="right", padx=(0, 12), pady=9)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=14)

        ctk.CTkLabel(body, text="规则名称与分值可自由修改，保存后侧栏按钮立即更新。",
                     font=("微软雅黑", 11), text_color=self.c["status_text"],
                     anchor="w").pack(fill="x", pady=(0, 10))

        editors = []
        for idx, rule in enumerate(self.all_data["quick_rules"]):
            row = ctk.CTkFrame(body, fg_color=self.c["card_bg"], corner_radius=12,
                                border_width=1, border_color=self.c["card_border"])
            row.pack(fill="x", pady=5)
            ctk.CTkLabel(row, text=f"规则 {idx+1}", font=("微软雅黑", 12, "bold"),
                         text_color=self.c["text_main"], width=56
                         ).pack(side="left", padx=(12, 6), pady=10)
            name_var = ctk.CTkEntry(row, height=32, corner_radius=16, width=140,
                                     font=("微软雅黑", 12),
                                     placeholder_text="名称")
            name_var.insert(0, rule.get("label", ""))
            name_var.pack(side="left", padx=4)
            ctk.CTkLabel(row, text="分值", font=("微软雅黑", 11),
                         text_color=self.c["text_gray"]).pack(side="left", padx=(8, 4))
            delta_var = ctk.CTkOptionMenu(
                row, values=[str(v) for v in range(-10, 11) if v != 0],
                width=76, height=32, corner_radius=16, font=("微软雅黑", 12),
                fg_color=self.c["side_btn"], button_color=self.c["card_hover"],
                text_color=self.c["text_main"], dropdown_fg_color=self.c["card_bg"],
                dropdown_text_color=self.c["text_main"])
            delta_var.set(str(rule.get("delta", 1)))
            delta_var.pack(side="left", padx=4)
            editors.append((name_var, delta_var))

        def save():
            new_rules = []
            for name_var, delta_var in editors:
                label = name_var.get().strip() or "快捷积分"
                try:
                    delta = int(delta_var.get())
                except Exception:
                    delta = 1
                new_rules.append({"label": label, "short": label[:2],
                                  "delta": delta})
            self.all_data["quick_rules"] = new_rules
            save_data(self.all_data)
            # 重建侧栏按钮
            for b in getattr(self, "quick_btns", []):
                try:
                    b.destroy()
                except Exception:
                    pass
            self._rebuild_quick_buttons()
            self.add_log("⚡ 快捷积分规则已更新")
            win.close()
            self.rule_win = None

        ctk.CTkButton(body, text="保存规则", height=38, corner_radius=19,
                      font=("微软雅黑", 13, "bold"),
                      fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                      text_color="white", command=save).pack(fill="x", pady=(14, 0))
        win.show_panel()

    def _rebuild_quick_buttons(self):
        """按当前规则重建侧栏的快捷积分按钮。"""
        parent = getattr(self, "quick_row", None)
        if parent is None or not parent.winfo_exists():
            return
        for w in list(parent.winfo_children()):
            try:
                w.destroy()
            except Exception:
                pass
        self.quick_btns = []
        for rule in self.all_data["quick_rules"]:
            delta = int(rule.get("delta", 0))
            short = rule.get("short") or rule.get("label", "")[:2]
            sign = "＋" if delta > 0 else "－"
            b = ctk.CTkButton(
                parent, text=f"{short}{sign}{abs(delta)}", width=100, height=32,
                corner_radius=16, font=("微软雅黑", 11, "bold"),
                fg_color=self.c["side_btn"], hover_color=self.c["side_btn_hover"],
                text_color=self.c["side_btn_text"],
                command=lambda r=rule: self.apply_quick_rule(r))
            b.pack(side="left", padx=2)
            self.quick_btns.append(b)

    # ================= 数据备份 / 恢复 =================
    def export_backup(self):
        """把全部数据（含设置、历史、班级、分组）导出为备份文件。"""
        try:
            path = os.path.join(
                app_dir(), f"WinTally备份_{time.strftime('%Y%m%d_%H%M%S')}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.all_data, f, ensure_ascii=False, indent=2)
            self.add_log(f"💾 已导出备份：{os.path.basename(path)}")
            messagebox.showinfo("备份成功", f"数据已备份到：\n{path}")
        except Exception as e:
            self.log_error("导出备份", e)
            messagebox.showerror("备份失败", f"无法写入备份文件：\n{e}")

    def import_backup(self):
        """从备份文件恢复数据（会先自动备份当前数据，防止误操作丢失）。"""
        try:
            path = filedialog.askopenfilename(
                title="选择备份文件",
                filetypes=[("WinTally 备份", "*.json"), ("所有文件", "*.*")])
            if not path:
                return
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or "students" not in data:
                messagebox.showerror("恢复失败", "这不是有效的 WinTally 备份文件。")
                return
            if not messagebox.askyesno(
                    "确认恢复",
                    "恢复会覆盖当前的所有数据（学生、积分、设置、历史）。\n"
                    "恢复前会自动备份当前数据。确定继续吗？"):
                return
            # 先给当前数据留个自动备份
            auto = os.path.join(
                app_dir(), f"WinTally自动备份_{time.strftime('%Y%m%d_%H%M%S')}.json")
            with open(auto, "w", encoding="utf-8") as f:
                json.dump(self.all_data, f, ensure_ascii=False, indent=2)
            # 校验并写回
            self.all_data = validate_data(data)
            save_data(self.all_data)
            self.scores = self.all_data["students"]
            self._reload_after_restore()
            self.add_log(f"💾 已从备份恢复：{os.path.basename(path)}")
            messagebox.showinfo("恢复成功",
                                f"数据已恢复。\n当前数据的自动备份：\n{auto}")
        except Exception as e:
            self.log_error("从备份恢复", e)
            messagebox.showerror("恢复失败", f"{e}")

    def _reload_after_restore(self):
        """恢复数据后，把界面与内存状态同步到新数据。"""
        self.current_theme = self.all_data["theme"]
        self.c = THEME[resolve_theme(self.current_theme)]
        ctk.set_appearance_mode(self.current_theme)
        self.point_value = self.all_data["point_value"]
        self.corner_radius = self.all_data["corner_radius"]
        self.score_anim = self.all_data["score_anim"]
        self.celebration_on = self.all_data["celebration"]
        self.hover_effect = self.all_data["hover_effect"]
        self.allow_negative = self.all_data["allow_negative"]
        self.milestone_step = self.all_data["milestone_step"]
        self.roll_animation = self.all_data["roll_animation"]
        self.roll_no_repeat = self.all_data["roll_no_repeat"]
        self.shortcuts_on = self.all_data["shortcuts"]
        self.sound_on = self.all_data["sound"]
        self.mini_topmost = self.all_data["mini_topmost"]
        self.start_topmost = self.all_data["start_topmost"]
        self.selected_student = None
        self.roll_pool = []
        self.attributes("-topmost", bool(self.all_data["always_on_top"]
                                        or self.start_topmost))
        self._rebuild_cards()
        self._rebuild_quick_buttons()
        self._sync_round_corners()

    # ================= 学生详情页 =================
    def _record_event(self, name, delta, new_score, reason=""):
        """记录某个学生的一次积分变化，供详情页展示。"""
        try:
            logs = self.all_data.setdefault("student_log", {})
            items = logs.setdefault(name, [])
            items.append({
                "t": time.strftime("%m-%d %H:%M"),
                "d": int(delta),
                "s": int(new_score),
                "r": reason,
            })
            # 每人最多保留 100 条，避免存档膨胀
            if len(items) > 100:
                del items[:-100]
        except Exception:
            pass

    @_panel_theme_scope
    def open_student_detail(self, name, keep_selection=False):
        """打开学生详情页：大号积分、加减分、快捷规则、个人积分记录。"""
        self.close_menu()
        if name not in self.scores:
            return
        if not keep_selection:
            self.select_student(name)

        # 已打开则直接重建内容，切换到点击的那个学生
        if getattr(self, "detail_win", None) and self.detail_win.winfo_exists():
            win = self.detail_win
            for w in list(win.winfo_children()):
                w.destroy()
        else:
            win = PanelWindow(self, "学生详情", 480, 620)
            self.detail_win = win
        self.detail_student = name

        bar = ctk.CTkFrame(win, height=50, corner_radius=0,
                            fg_color=self.c["header_a"])
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        ttl = ctk.CTkLabel(bar, text=f"👤 {name}", font=("微软雅黑", 15, "bold"),
                            text_color="white")
        ttl.pack(side="left", padx=18)
        for w in (bar, ttl):
            w.bind("<Button-1>", win.start_drag)
            w.bind("<B1-Motion>", win.do_drag)
        ctk.CTkButton(bar, text="", image=self.ctk_icon("icon-close", (20, 20)),
                      width=32, height=32, corner_radius=8,
                      fg_color=self.c["header_a"], hover_color="#E5484D",
                      command=win.close).pack(side="right", padx=(0, 12), pady=9)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=12)

        # ---------- 头部：头像 + 当前积分 ----------
        head = ctk.CTkFrame(body, fg_color=self.c["card_bg"], corner_radius=16,
                             border_width=1, border_color=self.c["card_border"])
        head.pack(fill="x", pady=(0, 10))
        idx = list(self.scores.keys()).index(name) + 1
        ctk.CTkLabel(head, text="", image=self.ctk_avatar(idx, size=(72, 72))
                     ).pack(side="left", padx=16, pady=14)
        info = ctk.CTkFrame(head, fg_color="transparent")
        info.pack(side="left", pady=14)
        ctk.CTkLabel(info, text=name, font=("微软雅黑", 16, "bold"),
                     text_color=self.c["text_main"], anchor="w").pack(anchor="w")
        score_lbl = ctk.CTkLabel(info, text=f"{self.scores[name]} 分",
                                  font=("微软雅黑", 30, "bold"),
                                  text_color=self.c["score_color"], anchor="w")
        score_lbl.pack(anchor="w")

        # ---------- 加减分 ----------
        ops = ctk.CTkFrame(body, fg_color="transparent")
        ops.pack(fill="x", pady=(0, 8))
        ctk.CTkButton(ops, text=f"＋ {self.point_value}", width=90, height=44,
                      corner_radius=22, font=("微软雅黑", 15, "bold"),
                      fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                      text_color="white",
                      command=lambda n=name: self._detail_add(n)
                      ).pack(side="left", expand=True, fill="x", padx=(0, 6))
        ctk.CTkButton(ops, text="－ 1", width=90, height=44, corner_radius=22,
                      font=("微软雅黑", 15, "bold"),
                      fg_color=self.c["btn_sub"], hover_color=self.c["btn_sub_hover"],
                      text_color=self.c["btn_sub_text"],
                      command=lambda n=name: self._detail_sub(n)
                      ).pack(side="left", expand=True, fill="x", padx=6)
        ctk.CTkButton(ops, text="清零", width=90, height=44, corner_radius=22,
                      font=("微软雅黑", 15, "bold"),
                      fg_color=self.c["btn_clear"], hover_color=self.c["btn_clear_hover"],
                      text_color=self.c["btn_clear_text"],
                      command=lambda n=name: self._detail_clear(n)
                      ).pack(side="left", expand=True, fill="x", padx=(6, 0))

        # ---------- 快捷规则 ----------
        ctk.CTkLabel(body, text="快捷积分", font=("微软雅黑", 12, "bold"),
                     text_color=self.c["section_title"], anchor="w"
                     ).pack(fill="x", pady=(6, 4))
        qrow = ctk.CTkFrame(body, fg_color="transparent")
        qrow.pack(fill="x", pady=(0, 10))
        for rule in self.all_data["quick_rules"]:
            delta = int(rule.get("delta", 0))
            sign = "+" if delta > 0 else ""
            short = rule.get("short") or rule.get("label", "")[:2]
            ctk.CTkButton(qrow, text=f"{short}{sign}{delta}",
                          width=80, height=34, corner_radius=17,
                          font=("微软雅黑", 11, "bold"),
                          fg_color=self.c["score_color"],
                          hover_color=self.c["header_b"],
                          text_color="white",
                          command=lambda r=rule, n=name: self._detail_rule(n, r)
                          ).pack(side="left", expand=True, fill="x", padx=2)

        # ---------- 个人积分记录 ----------
        logs = (self.all_data.get("student_log") or {}).get(name, [])
        total_add = sum(e["d"] for e in logs if e["d"] > 0)
        ctk.CTkLabel(body, text=f"积分记录（累计加分 {total_add}）",
                     font=("微软雅黑", 12, "bold"),
                     text_color=self.c["section_title"], anchor="w"
                     ).pack(fill="x", pady=(4, 4))
        box = ctk.CTkScrollableFrame(body, fg_color=self.c["card_bg"],
                                      corner_radius=12,
                                      border_width=1, border_color=self.c["card_border"],
                                      scrollbar_button_color=self.c["card_border"])
        box.pack(fill="both", expand=True)
        if not logs:
            ctk.CTkLabel(box, text="还没有积分变动记录",
                         font=("微软雅黑", 12),
                         text_color=self.c["status_text"]).pack(pady=20)
        else:
            for e in reversed(logs):
                row = ctk.CTkFrame(box, fg_color="transparent")
                row.pack(fill="x", padx=10, pady=3)
                ctk.CTkLabel(row, text=e["t"], font=("微软雅黑", 10),
                             text_color=self.c["text_gray"], width=84,
                             anchor="w").pack(side="left")
                reason = e.get("r") or "手动调整"
                ctk.CTkLabel(row, text=reason, font=("微软雅黑", 11),
                             text_color=self.c["text_main"], anchor="w"
                             ).pack(side="left", padx=(4, 0))
                d = e["d"]
                ctk.CTkLabel(row, text=f"{d:+d}", font=("微软雅黑", 12, "bold"),
                             text_color=self.c["btn_add"] if d > 0 else "#E5484D"
                             ).pack(side="right", padx=(0, 8))
                ctk.CTkLabel(row, text=f"→ {e['s']}", font=("微软雅黑", 11),
                             text_color=self.c["text_gray"]
                             ).pack(side="right")

        win.show_panel()

    def _detail_add(self, name):
        self.add_score(name)
        self._refresh_detail(name)

    def _detail_sub(self, name):
        self.sub_score(name)
        self._refresh_detail(name)

    def _detail_clear(self, name):
        self.clear_single(name)
        self._refresh_detail(name)

    def _detail_rule(self, name, rule):
        self.selected_student = name
        self.apply_quick_rule(rule)
        self._refresh_detail(name)

    def _refresh_detail(self, name):
        """详情页操作后刷新内容（保持在同一个学生上）。"""
        if getattr(self, "detail_win", None) and self.detail_win.winfo_exists():
            self.open_student_detail(name, keep_selection=True)

    # ================= 关于窗口 =================
    @_panel_theme_scope
    def open_about(self):
        """打开关于面板，展示软件名称、版本与官网链接。"""
        self.close_menu()
        if self.about_win and self.about_win.winfo_exists():
            self.about_win.show_panel()
            return

        win = PanelWindow(self, "关于 WinTally", 440, 420)
        self.about_win = win

        bar = ctk.CTkFrame(win, height=52, corner_radius=0,
                            fg_color=self.c["header_a"])
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        lbl = ctk.CTkLabel(bar, text="关于", font=("微软雅黑", 16, "bold"),
                            text_color="white")
        lbl.pack(side="left", padx=20)
        for w in (bar, lbl):
            w.bind("<Button-1>", win.start_drag)
            w.bind("<B1-Motion>", win.do_drag)
        ctk.CTkButton(bar, text="", image=self.ctk_icon("icon-close", (20, 20)),
                      width=32, height=32, corner_radius=8,
                      fg_color=self.c["header_a"], hover_color="#E5484D",
                      command=win.close).pack(side="right", padx=(0, 12), pady=10)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=24, pady=18)

        # 名称与版本
        ctk.CTkLabel(body, text=APP_NAME, font=("微软雅黑", 30, "bold"),
                     text_color=self.c["score_color"]).pack()
        ctk.CTkLabel(body, text=f"课堂积分板 · 版本 V{APP_VERSION}",
                     font=("微软雅黑", 13),
                     text_color=self.c["text_gray"]).pack(pady=(2, 14))

        # 简介
        ctk.CTkLabel(body, text="Windows 桌面课堂积分板\n"
                                "纯本地运行，不联网、不上传任何数据",
                     font=("微软雅黑", 12), justify="center",
                     text_color=self.c["text_main"]).pack(pady=(0, 16))

        # 官网链接
        ctk.CTkLabel(body, text="官方网站", font=("微软雅黑", 13, "bold"),
                     text_color=self.c["section_title"]).pack()
        link = ctk.CTkButton(
            body, text=WEBSITE_URL, width=380, height=38, corner_radius=19,
            font=("微软雅黑", 11, "bold"),
            fg_color=self.c["side_btn"], hover_color=self.c["side_btn_hover"],
            text_color=self.c["score_color"], command=self.open_website
        )
        link.pack(pady=(6, 6))
        ctk.CTkButton(body, text="打开官网", width=140, height=36, corner_radius=18,
                      font=("微软雅黑", 13, "bold"),
                      fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                      text_color="white", command=self.open_website).pack(pady=(2, 12))

        # 仓库链接
        for label, url in (("GitHub 仓库", GITHUB_URL), ("Gitee 仓库", GITEE_URL)):
            ctk.CTkButton(
                body, text=label, width=380, height=32, corner_radius=16,
                font=("微软雅黑", 11),
                fg_color="transparent", hover_color=self.c["side_btn_hover"],
                text_color=self.c["text_gray"],
                command=lambda u=url: webbrowser.open(u)
            ).pack(pady=1)

        ctk.CTkLabel(body, text="MIT License · 源码公开，欢迎 Issue 与 PR",
                     font=("微软雅黑", 11), text_color=self.c["status_text"]
                     ).pack(pady=(12, 0))

        win.protocol("WM_DELETE_WINDOW", lambda: self._close_about(win))
        win.show_panel()

    def _close_about(self, win):
        try:
            win.close()
        except Exception:
            pass
        self.about_win = None

    def open_website(self):
        """在默认浏览器中打开官网。"""
        try:
            webbrowser.open(WEBSITE_URL)
            self.add_log("🌐 已打开官网")
        except Exception:
            pass

    def _card_columns(self):
        """按学生人数决定卡片列数，人多时自动加列。"""
        n = len(self.scores)
        if n <= 4:
            return 2
        if n <= 9:
            return 3
        if n <= 16:
            return 4
        if n <= 25:
            return 5
        return 6

    def _card_scale(self):
        """按人数等比缩放卡片内容，保证 45 人也排得下。"""
        n = len(self.scores)
        if n <= 6:
            return 1.0
        if n <= 12:
            return 0.82
        if n <= 24:
            return 0.64
        return 0.54

    def build_cards(self):
        """构建学生卡片。人多时自动加列、缩小内容，并支持上下滚动。"""
        students = list(self.scores.keys())
        z = self._card_scale()
        cols = self._card_columns()

        def fs(base, minimum=9):
            """字号按缩放比例收敛，且不低于可读下限。"""
            return max(minimum, int(base * z))

        rows = (len(students) + cols - 1) // cols
        for r in range(rows):
            row_frame = ctk.CTkFrame(self.card_area, fg_color="transparent")
            row_frame.pack(fill="x", pady=int(4 * z))
            for c in range(cols):
                idx = r * cols + c
                if idx >= len(students):
                    # 空位补一个同尺寸透明块，保证同行卡片宽度一致
                    ctk.CTkFrame(row_frame, fg_color="transparent").pack(
                        side="left", expand=True, fill="both", padx=int(5 * z))
                    continue

                name = students[idx]
                holder = ctk.CTkFrame(row_frame, fg_color="transparent",
                                      corner_radius=int(24 * z))
                holder.pack(side="left", expand=True, fill="both",
                            padx=int(5 * z), pady=1)
                card = ctk.CTkFrame(holder, corner_radius=int(20 * z), border_width=1)
                card.pack(fill="both", expand=True, padx=2, pady=2)
                self.card_frames[name] = card

                # 每张卡片绑定一个稳定的姓名槽，所有回调经它间接取当前姓名
                ref = [name]
                self.name_refs[name] = ref
                # 单击卡片：选中并打开该学生的详情页
                card.bind("<Enter>", lambda e, r=ref: self.card_hover(r[0], True))
                card.bind("<Leave>", lambda e, r=ref: self.card_hover(r[0], False))
                card.bind("<Button-1>", lambda e, r=ref: self._open_card(r[0]))

                av = int(64 * z)
                avatar = ctk.CTkLabel(card, text="",
                                      image=self.ctk_avatar(idx + 1, size=(av, av)))
                avatar.pack(pady=(int(12 * z), int(2 * z)))

                name_label = ctk.CTkLabel(
                    card, text=name, font=("微软雅黑", fs(18), "bold"),
                    cursor="hand2")
                name_label.pack(pady=(0, int(2 * z)))
                name_label.bind("<Double-Button-1>", lambda e, r=ref: self.rename_student(r[0]))
                name_label.bind("<Button-1>", lambda e, r=ref: self._open_card(r[0]))
                self.name_labels[name] = name_label

                score_label = ctk.CTkLabel(
                    card, text=str(self.scores[name]),
                    font=("微软雅黑", fs(42, 16), "bold"))
                score_label.pack(pady=(int(2 * z), 0))
                score_label.bind("<Button-1>", lambda e, r=ref: self._open_card(r[0]))
                self.score_labels[name] = score_label

                unit_label = ctk.CTkLabel(card, text="积分",
                                          font=("微软雅黑", fs(11, 8)))
                unit_label.pack(pady=(0, int(8 * z)))
                self.unit_labels[name] = unit_label

                # 卡片上的快捷加分：人少时直接可点，人多时点卡片进详情页加
                add_btn = ctk.CTkButton(
                    card, text=f"＋ {self.point_value}",
                    width=int(max(70, 156 * z)), height=int(max(26, 42 * z)),
                    corner_radius=int(max(13, 21 * z)),
                    font=("微软雅黑", fs(16, 11), "bold"),
                    command=lambda r=ref: self.add_score(r[0]))
                add_btn.pack(pady=(0, int(6 * z)))
                self.add_btns[name] = add_btn

                btn_row = ctk.CTkFrame(card, fg_color="transparent")
                btn_row.pack(pady=(0, int(10 * z)))
                sub_btn = ctk.CTkButton(
                    btn_row, text="－1",
                    width=int(max(46, 72 * z)), height=int(max(22, 32 * z)),
                    corner_radius=int(max(11, 16 * z)),
                    font=("微软雅黑", fs(13, 10), "bold"),
                    command=lambda r=ref: self.sub_score(r[0]))
                sub_btn.pack(side="left", padx=int(4 * z))
                self.sub_btns[name] = sub_btn

                clear_btn = ctk.CTkButton(
                    btn_row, text="清零" if z >= 0.6 else "清",
                    width=int(max(40, 72 * z)), height=int(max(22, 32 * z)),
                    corner_radius=int(max(11, 16 * z)),
                    font=("微软雅黑", fs(13, 10), "bold"),
                    command=lambda r=ref: self.clear_single(r[0]))
                clear_btn.pack(side="left", padx=int(4 * z))
                self.clear_btns[name] = clear_btn

                for w in (avatar, name_label, score_label, unit_label,
                          add_btn, btn_row):
                    w.bind("<Enter>", lambda e, r=ref: self.card_hover(r[0], True))
                    w.bind("<Leave>", lambda e, r=ref: self.card_hover(r[0], False))

    def _open_card(self, name):
        """点卡片：选中该学生并打开详情页。"""
        self.select_student(name)
        self.open_student_detail(name, keep_selection=True)

    def _section_title(self, text):
        """分区标题：左侧一条竖向强调色 + 标题文字，强化视觉层次。"""
        row = ctk.CTkFrame(self.side_panel, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(18, 8))
        bar = ctk.CTkFrame(row, width=4, height=18, corner_radius=2, fg_color="#3B82F6")
        bar.pack(side="left", padx=(0, 9))
        bar.pack_propagate(False)
        label = ctk.CTkLabel(row, text=text, font=("微软雅黑", 15, "bold"), anchor="w")
        label.pack(side="left")
        self.section_bars.append(bar)
        self.section_labels.append(label)

    def build_sidebar(self):
        self.side_panel = ctk.CTkFrame(self.body, width=370, corner_radius=18)
        self.side_panel.pack(side="right", fill="y")
        self.side_panel.pack_propagate(False)
        self.section_bars = []
        self.section_labels = []

        self._section_title("加分分值")
        vrow = ctk.CTkFrame(self.side_panel, fg_color="transparent")
        vrow.pack(padx=20, fill="x")
        self.value_btns = {}
        for val in (1, 2, 5):
            b = ctk.CTkButton(vrow, text=f"+{val}", width=76, height=34,
                              corner_radius=17, font=("微软雅黑", 15, "bold"),
                              command=lambda v=val: self.set_point_value(v))
            b.pack(side="left", padx=5)
            self.value_btns[val] = b

        self._section_title("课堂工具")

        # 按钮做紧凑一些，为下面的快捷规则留出空间
        for attr, text, icon, cmd in (
            ("roll_btn", "随机点名", "dice", self.toggle_random_call),
            ("undo_btn", "撤销", "undo", self.undo_action),
            ("redo_btn", "重做", "redo", self.redo_action),
            ("timer_btn", "课堂计时", "timer", self.open_timer),
            ("honor_btn", "光荣榜", "trophy", self.open_honor),
            ("export_btn", "导出积分表", "export", self.export_csv),
        ):
            b = ctk.CTkButton(
                self.side_panel, text=text, image=self.ctk_icon(icon, (30, 30)),
                compound="left", height=42, corner_radius=21,
                font=("微软雅黑", 14, "bold"), command=cmd)
            b.pack(padx=22, fill="x", pady=3)
            setattr(self, attr, b)

        # 点名展示区（含"不重复"开关与剩余人数）
        self.roll_display = ctk.CTkFrame(self.side_panel, height=104, corner_radius=14)
        self.roll_display.pack(padx=20, pady=(10, 0), fill="x")
        self.roll_display.pack_propagate(False)
        self.roll_avatar = ctk.CTkLabel(self.roll_display, text="?",
                                        font=("微软雅黑", 24, "bold"))
        self.roll_avatar.place(relx=0.22, rely=0.38, anchor="center")
        self.roll_text = ctk.CTkLabel(self.roll_display, text="点击开始抽选",
                                      font=("微软雅黑", 16, "bold"))
        self.roll_text.place(relx=0.63, rely=0.38, anchor="center")
        # 底部一行：不重复开关 + 剩余人数
        self.repeat_sw = ctk.CTkSwitch(
            self.roll_display, text="不重复", font=("微软雅黑", 11),
            width=36, height=20, switch_width=34, switch_height=18,
            fg_color=self.c["card_border"], progress_color=self.c["score_color"],
            button_color="#FFFFFF", button_hover_color="#FFFFFF",
            border_width=2,
            command=self.toggle_roll_repeat)
        if self.roll_no_repeat:
            self.repeat_sw.select()
        self.repeat_sw.place(relx=0.06, rely=0.82, anchor="w")
        self.roll_remain = ctk.CTkLabel(self.roll_display, text="",
                                         font=("微软雅黑", 11))
        self.roll_remain.place(relx=0.94, rely=0.82, anchor="e")
        self._refresh_roll_remain()

        self._section_title("快捷积分")
        qrow = ctk.CTkFrame(self.side_panel, fg_color="transparent")
        qrow.pack(padx=20, fill="x")
        # 保存引用，规则编辑后可原地重建按钮
        self.quick_row = qrow
        self.quick_btns = []
        for rule in self.all_data["quick_rules"]:
            delta = int(rule.get("delta", 0))
            short = rule.get("short") or rule.get("label", "")[:2]
            sign = "＋" if delta > 0 else "－"
            b = ctk.CTkButton(
                qrow, text=f"{short}{sign}{abs(delta)}", width=100, height=32,
                corner_radius=16, font=("微软雅黑", 11, "bold"),
                command=lambda r=rule: self.apply_quick_rule(r))
            b.pack(side="left", padx=2)
            self.quick_btns.append(b)

        # 操作记录改为弹窗查看，侧栏把空间让给其他功能
        self._section_title("操作记录")
        self.log_btn = ctk.CTkButton(
            self.side_panel, text="📜 查看操作记录", height=36, corner_radius=18,
            font=("微软雅黑", 12, "bold"),
            fg_color=self.c["side_btn"], hover_color=self.c["side_btn_hover"],
            text_color=self.c["side_btn_text"], command=self.open_log_viewer)
        self.log_btn.pack(padx=20, pady=(0, 14), fill="x")

        # 快捷键：装在根窗口上，输入框获得焦点时会自动让路
        self.bind("<Key>", self._on_key)

    # ---------- 主题应用 ----------
    def apply_theme(self):
        self.configure(fg_color=self.c["bg_canvas"])

        # 标题栏配色
        self.header.configure(fg_color=self.c["header_a"])

        # 主题/置顶/迷你统一浅底深字，与蓝色标题栏形成清晰对比
        header_pill_fg = "#FFFFFF" if self.current_theme == "light" else "#2A3A55"
        header_pill_hover = "#E2E8F0" if self.current_theme == "light" else "#35486B"
        for btn in (self.theme_btn, self.topmost_btn, self.mini_btn, self.menu_btn):
            btn.configure(fg_color=header_pill_fg, hover_color=header_pill_hover,
                          text_color=self.c["text_main"])
        self.reset_all_btn.configure(fg_color=self.c["btn_sub_text"],
                                     hover_color="#B91C1C", text_color="white")
        self.min_win_btn.configure(
            fg_color=self.c["header_a"], hover_color=self.c["header_b"],
            text_color="white")
        self.close_win_btn.configure(
            fg_color=self.c["header_a"], hover_color="#E5484D", text_color="white")

        self.side_panel.configure(fg_color=self.c["side_panel"])
        for lbl in self.section_labels:
            lbl.configure(text_color=self.c["section_title"])
        for bar in self.section_bars:
            bar.configure(fg_color=self.c["section_title"])

        for name in self.scores:
            card = self.card_frames[name]
            card.configure(fg_color=self.c["card_bg"], border_color=self.c["card_border"])
            self.name_labels[name].configure(text_color=self.c["text_main"])
            self.score_labels[name].configure(text_color=self.c["score_color"])
            self.unit_labels[name].configure(text_color=self.c["text_gray"])
            self.add_btns[name].configure(
                fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                text_color="white")
            self.sub_btns[name].configure(
                fg_color=self.c["btn_sub"], hover_color=self.c["btn_sub_hover"],
                text_color=self.c["btn_sub_text"])
            self.clear_btns[name].configure(
                fg_color=self.c["btn_clear"], hover_color=self.c["btn_clear_hover"],
                text_color=self.c["btn_clear_text"])

        for b in (self.roll_btn, self.undo_btn, self.redo_btn, self.timer_btn, self.export_btn):
            b.configure(fg_color=self.c["side_btn"], hover_color=self.c["side_btn_hover"],
                        text_color=self.c["side_btn_text"])

        self.roll_display.configure(fg_color=self.c["card_bg"])
        self.roll_text.configure(text_color=self.c["text_main"])
        self.roll_avatar.configure(text_color=self.c["text_gray"])
        self.log_btn.configure(fg_color=self.c["side_btn"],
                               hover_color=self.c["side_btn_hover"],
                               text_color=self.c["side_btn_text"])
        self.status_bar.configure(text_color=self.c["status_text"])

        self.update_value_btns()
        # 主题切换后选中描边颜色也要跟着变
        self._refresh_selection()

    def toggle_theme(self):
        """标题栏按钮：在 浅色 → 深色 → 跟随系统 之间轮换。"""
        order = {"light": "dark", "dark": "system", "system": "light"}
        self.current_theme = order.get(self.current_theme, "light")
        self.c = THEME[resolve_theme(self.current_theme)]
        ctk.set_appearance_mode(self.current_theme)
        self.all_data["theme"] = self.current_theme
        save_data(self.all_data)
        self.apply_theme()
        self.add_log(f"切换为{'深色' if self.current_theme == 'dark' else '浅色'}模式")

    # ---------- 卡片悬浮 ----------
    def card_hover(self, name, enter):
        if name not in self.card_frames:
            return
        # 悬浮高亮可在设置里关闭
        if not self.hover_effect:
            self.card_frames[name].configure(
                fg_color=self.c["card_bg"], border_color=self.c["card_border"])
            return
        self.card_frames[name].configure(
            fg_color=self.c["card_hover"] if enter else self.c["card_bg"],
            border_color=self.c["score_color"] if enter else self.c["card_border"])

    # ---------- 分值 ----------
    def set_point_value(self, val):
        self.point_value = val
        self.all_data["point_value"] = val
        save_data(self.all_data)
        for name, b in self.add_btns.items():
            b.configure(text=f"＋ {val}")
        self.update_value_btns()
        self.add_log(f"加分分值设为 +{val}")

    def update_value_btns(self):
        for val, b in self.value_btns.items():
            if val == self.point_value:
                b.configure(fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                           text_color="white")
            else:
                b.configure(fg_color=self.c["side_btn"], hover_color=self.c["side_btn_hover"],
                            text_color=self.c["text_gray"])

    # ---------- 积分操作 ----------
    def push_undo(self, entry):
        self.undo_stack.append(entry)
        self.redo_stack.clear()

    def refresh_score(self, name):
        self.score_labels[name].configure(text=str(self.scores[name]))
        self.all_data["students"] = self.scores
        # 每次分数变动都刷新当日快照，趋势图与周报据此统计
        self._update_history()
        save_data(self.all_data)

    def add_score(self, name):
        old = self.scores[name]
        self.scores[name] += self.point_value
        self.push_undo({"type": "add", "name": name, "old": old, "new": self.scores[name]})
        self.refresh_score(name)
        self.animate_score(name, up=True)
        self.add_log(f"✅ {name} +{self.point_value} → {self.scores[name]} 分")
        self._record_event(name, self.point_value, self.scores[name], "加分")
        self._play_sound("add")
        self.check_milestone(name)

    def sub_score(self, name):
        # 允许负分时不做下限限制，否则不低于 0
        if not self.allow_negative and self.scores[name] <= 0:
            self.add_log(f"⚠ {name} 已是 0 分，不能再减")
            return
        old = self.scores[name]
        self.scores[name] -= 1
        self.push_undo({"type": "sub", "name": name, "old": old, "new": self.scores[name]})
        self.refresh_score(name)
        self.animate_score(name, up=False)
        self.add_log(f"➖ {name} -1 → {self.scores[name]} 分")
        self._record_event(name, -1, self.scores[name], "减分")
        self._play_sound("sub")

    def clear_single(self, name):
        if not messagebox.askyesno("确认清零", f"确定清空「{name}」的积分吗？"):
            return
        old = self.scores[name]
        self.scores[name] = 0
        self.push_undo({"type": "clear", "name": name, "old": old, "new": 0})
        self._record_event(name, -old, 0, "清零")
        self.refresh_score(name)
        self.add_log(f"🗑 {name} 已清零")

    # ---------- 迷你悬浮模式：小卡片置顶、可拖动、只保留加分 ----------
    def enter_mini(self):
        if self.mini_win and self.mini_win.winfo_exists():
            return
        self._prev_topmost = bool(self.attributes("-topmost"))
        self._prev_geom = self.geometry()

        top = ctk.CTkToplevel(self)
        self.mini_win = top
        top.overrideredirect(True)
        # 迷你窗置顶可在设置里关闭
        top.attributes("-topmost", bool(self.mini_topmost))
        top.configure(fg_color=self.c["side_panel"])
        top.pack_propagate(False)

        bar = ctk.CTkFrame(top, height=32, corner_radius=10, fg_color=self.c["header_a"])
        bar.pack(fill="x", padx=2, pady=(2, 0))
        ctk.CTkLabel(bar, text="课堂积分 · 迷你",
                     font=("微软雅黑", 11, "bold"), text_color="white"
                     ).pack(side="left", padx=10)
        ctk.CTkButton(bar, text="恢复", width=54, height=22, corner_radius=11,
                       font=("微软雅黑", 11, "bold"), command=self.exit_mini
                       ).pack(side="right", padx=7, pady=5)
        bar.bind("<Button-1>", self._mini_drag_start)
        bar.bind("<B1-Motion>", self._mini_drag_motion)

        body = ctk.CTkFrame(top, fg_color="transparent")
        body.pack(fill="x", padx=8, pady=(6, 8))
        self.mini_score_labels = {}
        for idx, name in enumerate(self.scores.keys()):
            r, c = divmod(idx, 2)
            cell = ctk.CTkFrame(body, fg_color=self.c["card_bg"],
                                corner_radius=14, height=46, width=148)
            cell.grid(row=r, column=c, padx=5, pady=3, sticky="nsew")
            cell.pack_propagate(False)
            ctk.CTkLabel(cell, image=self.ctk_avatar(idx + 1, size=(34, 34)), text=""
                         ).pack(side="left", padx=(8, 3), pady=6)
            mid = ctk.CTkFrame(cell, fg_color="transparent")
            mid.pack(side="left", fill="both", expand=True)
            ctk.CTkLabel(mid, text=name, font=("微软雅黑", 11, "bold"),
                         text_color=self.c["text_main"]
                         ).pack(anchor="w")
            sc = ctk.CTkLabel(mid, text=str(self.scores[name]),
                              font=("微软雅黑", 15, "bold"),
                              text_color=self.c["score_color"])
            sc.pack(anchor="w")
            self.mini_score_labels[name] = sc
            ctk.CTkButton(cell, text=f"+{self.point_value}", width=42, height=22,
                          corner_radius=11, font=("微软雅黑", 11, "bold"),
                          fg_color=self.c["btn_add"], hover_color=self.c["btn_add_hover"],
                          command=lambda r=self.name_refs.get(name, [name]): self.mini_add(r[0])
                          ).pack(side="right", padx=7)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)

        sw = top.winfo_screenwidth()
        sh = top.winfo_screenheight()
        # 迷你窗打开时按屏幕尺寸适配：小屏自动缩小，且保证不超出屏幕边界
        if sh < 800:
            W, H = 300, 196
        else:
            W, H = 340, 218
        mx = max(8, sw - W - 20)
        my = max(8, sh - H - 80)
        top.geometry(f"{W}x{H}+{mx}+{my}")
        top.after(60, lambda: self._sync_round_corners_of(top))
        self.withdraw()

    def mini_add(self, name):
        if name not in self.scores:
            return
        old = self.scores[name]
        self.scores[name] += self.point_value
        self.push_undo({"type": "add", "name": name, "old": old, "new": self.scores[name]})
        self.refresh_score(name)
        if name in self.mini_score_labels and self.mini_score_labels[name].winfo_exists():
            self.mini_score_labels[name].configure(text=str(self.scores[name]))
        self.add_log(f"✅ {name} +{self.point_value} → {self.scores[name]} 分")
        self.check_milestone(name)

    def exit_mini(self):
        if self.mini_win and self.mini_win.winfo_exists():
            self.mini_win.destroy()
        self.mini_win = None
        self.mini_score_labels = {}
        self.deiconify()
        self.geometry(self._prev_geom)
        self.attributes("-topmost", self._prev_topmost)

    def _mini_drag_start(self, e):
        self._drag_x = e.x_root - self.mini_win.winfo_x()
        self._drag_y = e.y_root - self.mini_win.winfo_y()

    def _mini_drag_motion(self, e):
        self.mini_win.geometry(f"+{e.x_root - self._drag_x}+{e.y_root - self._drag_y}")

    # ---------- 无边框主窗：拖动 / 最小化 / 关闭 ----------
    def _main_drag_start(self, e):
        self._mx = e.x_root - self.winfo_x()
        self._my = e.y_root - self.winfo_y()

    def _main_drag_motion(self, e):
        self.geometry(f"+{e.x_root - self._mx}+{e.y_root - self._my}")

    def minimize_window(self):
        """收起主窗为一个置顶「恢复」小按钮，保证随时可唤出，绝不丢失。"""
        if self.restore_float and self.restore_float.winfo_exists():
            return
        self.withdraw()
        f = ctk.CTkToplevel(self)
        f.overrideredirect(True)
        f.attributes("-topmost", True)
        sw, sh = f.winfo_screenwidth(), f.winfo_screenheight()
        f.geometry(f"116x46+{sw - 132}+{sh - 118}")
        f.configure(fg_color=self.c["header_a"])
        ctk.CTkButton(
            f, text="⤢ 恢复", width=112, height=42, corner_radius=21,
            font=("微软雅黑", 13, "bold"),
            fg_color=self.c["header_a"], hover_color=self.c["header_b"],
            text_color="white", command=self.restore_from_min
        ).pack(padx=2, pady=2)
        self.restore_float = f
        # 恢复浮窗也套圆角，避免出现直角小块
        f.after(60, lambda: self._sync_round_corners_of(f))

    def restore_from_min(self):
        if self.restore_float and self.restore_float.winfo_exists():
            self.restore_float.destroy()
        self.restore_float = None
        self.deiconify()

    def close_window(self):
        try:
            save_data(self.all_data)
        except Exception as e:
            self.log_error("退出时保存存档", e)
        # 退出前保存本次运行日志
        self.save_session_log()
        self.destroy()

    def reset_all(self):
        if not messagebox.askyesno("确认重置", "确定清空所有学生的积分吗？（可撤销）"):
            return
        snapshot = self.scores.copy()
        for name in self.scores:
            self.scores[name] = 0
            self.score_labels[name].configure(text="0")
        self.push_undo({"type": "reset_all", "snapshot": snapshot})
        save_data(self.all_data)
        self.add_log("✅ 全部积分已重置")

    # ---------- 撤销 / 重做 ----------
    def undo_action(self):
        if not self.undo_stack:
            self.add_log("⚠ 暂无可撤销操作")
            return
        entry = self.undo_stack.pop()
        if entry["type"] == "reset_all":
            self.scores = entry["snapshot"].copy()
            for n, v in self.scores.items():
                self.score_labels[n].configure(text=str(v))
            self.all_data["students"] = self.scores
        elif entry["type"] == "rename":
            self._apply_rename(entry["new_name"], entry["old_name"])
        else:
            name = entry["name"]
            if name not in self.scores:
                self.add_log("⚠ 记录已失效，跳过该步撤销")
                save_data(self.all_data)
                return
            self.scores[name] = entry["old"]
            self.refresh_score(name)
        self.redo_stack.append(entry)
        save_data(self.all_data)
        self.add_log("↩ 已撤销上一步")

    def redo_action(self):
        if not self.redo_stack:
            self.add_log("⚠ 暂无可重做操作")
            return
        entry = self.redo_stack.pop()
        if entry["type"] == "reset_all":
            for name in self.scores:
                self.scores[name] = 0
                self.score_labels[name].configure(text="0")
            self.all_data["students"] = self.scores
        elif entry["type"] == "rename":
            self._apply_rename(entry["old_name"], entry["new_name"])
        else:
            name = entry["name"]
            if name not in self.scores:
                self.add_log("⚠ 记录已失效，跳过该步重做")
                save_data(self.all_data)
                return
            self.scores[name] = entry["new"]
            self.refresh_score(name)
        self.undo_stack.append(entry)
        save_data(self.all_data)
        self.add_log("↪ 已重做上一步")

    # ---------- 随机点名 ----------
    def toggle_random_call(self):
        if self.is_rolling:
            self.is_rolling = False
            self.roll_btn.configure(text="随机点名")
            name = self.roll_text.cget("text")
            self.show_roll_avatar(name)
            # 停止时把抽中的人移出本轮池子，保证一轮内不重复
            if self.roll_no_repeat and name in self.roll_pool:
                self.roll_pool.remove(name)
                self._refresh_roll_remain()
                if not self.roll_pool:
                    self.add_log("🎉 全班都抽过一轮了，下次点名自动开启新一轮")
            self.add_log(f"🎯 抽中：{name}")
        else:
            self.is_rolling = True
            self.roll_btn.configure(text="停止抽选")
            # 不重复模式：池子空了就重新装满，开始新一轮
            if self.roll_no_repeat and not self.roll_pool:
                self.roll_pool = list(self.scores.keys())
                self._refresh_roll_remain()
                self.add_log("🔁 新一轮抽签已开始")
            # 关闭滚动动画时直接给出结果
            if not self.roll_animation:
                self.is_rolling = False
                self.roll_btn.configure(text="随机点名")
                pool = self.roll_pool if self.roll_no_repeat and self.roll_pool \
                    else list(self.scores.keys())
                name = random.choice(pool)
                self.roll_text.configure(text=name)
                self.show_roll_avatar(name)
                if self.roll_no_repeat and name in self.roll_pool:
                    self.roll_pool.remove(name)
                    self._refresh_roll_remain()
                self._play_sound("win")
                self.add_log(f"🎯 抽中：{name}")
                return
            self.roll_students()

    def roll_students(self):
        if not self.is_rolling or not self.winfo_exists():
            return
        # 不重复模式下只从本轮剩余的人里抽
        pool = self.roll_pool if self.roll_no_repeat and self.roll_pool \
            else list(self.scores.keys())
        name = random.choice(pool)
        self.roll_text.configure(text=name)
        # 速度可在设置里调整：数值越小滚动越快
        interval = {"fast": 40, "normal": 80, "slow": 150}.get(
            self.all_data.get("roll_speed", "normal"), 80)
        self.after(interval, self.roll_students)

    def show_roll_avatar(self, name):
        if name in self.scores:
            idx = list(self.scores.keys()).index(name) + 1
            self.roll_avatar.configure(image=self.ctk_avatar(idx, size=(54, 54)), text="")

    # ---------- 改名 ----------
    def _migrate_name(self, old, new):
        """改名时同步各类历史引用，防止撤销/重做使用已失效的旧姓名。"""
        for stack in (self.undo_stack, self.redo_stack):
            for entry in stack:
                if entry.get("name") == old:
                    entry["name"] = new
                if entry.get("type") == "reset_all" and old in entry["snapshot"]:
                    entry["snapshot"] = {
                        new if k == old else k: v for k, v in entry["snapshot"].items()
                    }
        if old in self.milestone_fired:
            self.milestone_fired.discard(old)
            self.milestone_fired.add(new)

    def _apply_rename(self, old_name, new_name):
        # 用原顺序重建 students，避免 pop+赋值把改名学生挤到末尾、卡片重排
        self.scores = {new_name if k == old_name else k: v for k, v in self.scores.items()}
        self.all_data["students"] = self.scores
        for key in ("score_labels", "card_frames", "name_labels", "unit_labels",
                    "add_btns", "sub_btns", "clear_btns"):
            getattr(self, key)[new_name] = getattr(self, key).pop(old_name)
        if old_name in self.mini_score_labels:
            self.mini_score_labels[new_name] = self.mini_score_labels.pop(old_name)
        if old_name in self.name_refs:
            ref = self.name_refs.pop(old_name)
            ref[0] = new_name          # 关键：让已绑定的所有回调指向新姓名
            self.name_refs[new_name] = ref
        self.name_labels[new_name].configure(text=new_name)
        self._migrate_name(old_name, new_name)

    def rename_student(self, old_name):
        dlg = ctk.CTkInputDialog(text=f"请输入「{old_name}」的新姓名：", title="修改姓名")
        new_name = dlg.get_input()
        if not new_name or new_name == old_name:
            return
        if new_name in self.scores:
            messagebox.showwarning("提示", "该姓名已存在")
            return
        self._apply_rename(old_name, new_name)
        self.push_undo({"type": "rename", "old_name": old_name, "new_name": new_name})
        save_data(self.all_data)
        self.add_log(f"✏ 「{old_name}」改名为「{new_name}」")

    # ---------- 导出 CSV ----------
    def export_csv(self):
        fn = os.path.join(app_dir(), f"课堂积分表_{time.strftime('%Y%m%d_%H%M%S')}.csv")
        rank = sorted(self.scores.items(), key=lambda x: x[1], reverse=True)
        try:
            with open(fn, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["排名", "学生姓名", "积分"])
                for i, (name, score) in enumerate(rank, 1):
                    w.writerow([i, name, score])
        except Exception as e:
            # 写盘失败要留痕，否则用户只看到没反应
            self.log_error("导出积分表", e)
            messagebox.showerror("导出失败", f"无法写入文件：\n{e}")
            return
        self.add_log(f"📊 已导出：{os.path.basename(fn)}")
        messagebox.showinfo("导出成功", f"积分表已保存到：\n{fn}")

    # ---------- 置顶 ----------
    def toggle_topmost(self):
        state = not self.all_data["always_on_top"]
        self.all_data["always_on_top"] = state
        self.attributes("-topmost", state)
        save_data(self.all_data)
        self.topmost_btn.configure(text="已置顶" if state else "置顶")
        self.add_log(f"📌 窗口置顶：{'开启' if state else '关闭'}")

    # ---------- 分数脉冲动画（放大后回弹，稳定不依赖解析当前字号） ----------
    # ---------- 分数反馈：仅颜色闪烁 + 独立上浮气泡；不改字号、不触发布局重排，避免整卡抖动 ----------
    def animate_score(self, name, up=True):
        if not self.score_anim:
            return
        label = self.score_labels[name]
        flash = self.c["btn_add"] if up else self.c["btn_sub_text"]
        label.configure(text_color=flash)
        self.after(220, lambda: label.configure(text_color=self.c["score_color"])
                   if label.winfo_exists() else None)
        if not up:
            return
        card = self.card_frames[name]
        bx = max(card.winfo_width() // 2, 40)
        by = max(label.winfo_y() - 2, 6)
        bub = ctk.CTkLabel(card, text=f"+{self.point_value}",
                           font=("微软雅黑", 18, "bold"), text_color=flash,
                           fg_color="transparent")
        bub.place(x=bx, y=by, anchor="center")
        self._float_bubble(bub, bx, by, 0)

    def _float_bubble(self, bub, bx, by, step):
        if not bub.winfo_exists():
            return
        if step < 6:
            bub.place(x=bx, y=by - step * 5, anchor="center")
            self.after(28, lambda: self._float_bubble(bub, bx, by, step + 1))
        else:
            bub.destroy()

    # ---------- 里程碑庆祝 ----------
    def check_milestone(self, name):
        score = self.scores[name]
        step = max(1, int(self.milestone_step))
        if score > 0 and score % step == 0 and name not in self.milestone_fired:
            self.milestone_fired.add(name)
            if self.celebration_on:
                self.show_celebration(name, score)
        elif score % step != 0:
            self.milestone_fired.discard(name)

    def show_celebration(self, name, score):
        if self.celebration_win and self.celebration_win.winfo_exists():
            self.celebration_win.destroy()
        win = ctk.CTkToplevel(self)
        self.celebration_win = win
        win.overrideredirect(True)          # 隐藏系统白色标题栏
        win.geometry("340x330")
        win.resizable(False, False)
        win.configure(fg_color="#FFF8EC")
        # 无边框窗口不再使用 transient（Windows 上二者叠加会导致窗口不显示）
        win.attributes("-topmost", True)
        sticker = random.choice(["medal", "star", "trophy-big", "thumb"])
        sticker_img = Image.open(asset("stickers", f"{sticker}.png")).convert("RGB")
        img = ctk.CTkImage(light_image=sticker_img, dark_image=sticker_img, size=(150, 150))
        ctk.CTkLabel(win, image=img, text="").pack(pady=(22, 6))
        ctk.CTkLabel(win, text=f"🎉 {name} 太棒了！", font=("微软雅黑", 20, "bold"),
                     text_color="#D97706").pack()
        ctk.CTkLabel(win, text=f"达成 {score} 分里程碑", font=("微软雅黑", 15),
                     text_color="#92400E").pack(pady=(4, 16))
        win.bind("<Button-1>", lambda e: win.destroy())
        win.after(2400, lambda: win.destroy() if win.winfo_exists() else None)
        # 庆祝窗同样套上圆角，与主窗保持一致的柔和轮廓
        win.after(80, lambda: self._sync_round_corners_of(win))

    # ---------- 日志 ----------
    def _init_log_file(self):
        """启动时先建好日志文件，边运行边写入。

        这样即使程序崩溃或被杀进程，已经发生的操作和报错也已留在磁盘上，
        不会像"退出时才写"那样全部丢失。
        """
        try:
            ts = time.strftime("%Y%m%d_%H%M%S")
            self.log_path = os.path.join(app_dir(), f"WinTally日志_{ts}.log")
            self._log_fh = open(self.log_path, "w", encoding="utf-8", buffering=1)
            self._log_fh.write(f"WinTally 操作日志  V{APP_VERSION}\n")
            self._log_fh.write(f"开始时间：{self.session_start}\n")
            self._log_fh.write("=" * 46 + "\n")
        except Exception:
            self._log_fh = None
            self.log_path = None

    def _write_log(self, text):
        """把一行日志立即写入文件（失败不影响程序运行）。"""
        fh = getattr(self, "_log_fh", None)
        if fh is None:
            return
        try:
            fh.write(text + "\n")
            fh.flush()
        except Exception:
            pass

    def add_log(self, text):
        """记录一条操作日志：写入内存与文件，并在状态栏显示。"""
        ts = time.strftime("%H:%M:%S")
        line = f"[{ts}] {text}"
        # 完整日志留档
        try:
            self.session_logs.append(line)
        except Exception:
            pass
        self._write_log(line)
        # 状态栏失败（如控件已销毁）不能影响日志记录本身
        try:
            self.status_bar.configure(text=text)
        except Exception:
            pass

    def log_error(self, where, exc):
        """把报错写入日志，并在状态栏提示。"""
        detail = "".join(traceback.format_exception(
            type(exc), exc, exc.__traceback__)).strip()
        ts = time.strftime("%H:%M:%S")
        head = f"[{ts}] ❌ 报错于 {where}：{type(exc).__name__}: {exc}"
        self.session_logs.append(head)
        self._write_log(head)
        for ln in detail.splitlines():
            self._write_log("    " + ln)
        try:
            self.status_bar.configure(text=head)
        except Exception:
            pass

    def _install_exception_hooks(self):
        """接管 Python 与 Tk 的全局异常，确保任何未捕获报错都进日志。"""
        # 窗口关闭瞬间，某些控件的延迟回调会落到已销毁的控件上。
        # 这类 TclError 是 Tk 的收尾竞态，不影响任何功能，单独降级处理，
        # 免得真正的错误被淹没在噪音里。
        benign_hints = ("bad window path name", "application has been destroyed",
                        "invalid command name", "can't invoke")

        def hook(exc_type, exc_value, exc_tb):
            try:
                msg = str(exc_value)
                if exc_type.__name__ == "TclError" and any(
                        h in msg for h in benign_hints):
                    if not getattr(self, "_benign_noted", False):
                        self._benign_noted = True
                        self.add_log("⚠ 有界面控件回调在窗口关闭后触发（无害，已忽略）")
                    return
                detail = "".join(traceback.format_exception(
                    exc_type, exc_value, exc_tb)).strip()
                ts = time.strftime("%H:%M:%S")
                head = f"[{ts}] ❌ 未捕获异常：{exc_type.__name__}: {exc_value}"
                self.session_logs.append(head)
                self._write_log(head)
                for ln in detail.splitlines():
                    self._write_log("    " + ln)
                try:
                    self.status_bar.configure(text=head)
                except Exception:
                    pass
            except Exception:
                pass

        sys.excepthook = hook

        # Tk 回调里的异常默认只打印到控制台，这里改为同时写日志
        def tk_hook(exc_type, exc_value, exc_tb):
            hook(exc_type, exc_value, exc_tb)

        try:
            self.report_callback_exception = tk_hook
        except Exception:
            pass

    def save_session_log(self):
        """程序退出时收尾：补上结束信息与积分快照，然后关闭文件。"""
        try:
            if self._log_saved:
                return
            self._log_saved = True
            ts = time.strftime("%H:%M:%S")
            self.session_logs.append(f"[{ts}] 程序退出")
            self._write_log(f"[{ts}] 程序退出")
            self._write_log("=" * 46)
            self._write_log("结束时间：" + time.strftime("%Y-%m-%d %H:%M:%S"))
            self._write_log("退出时积分：")
            for name, score in self.scores.items():
                self._write_log(f"  {name}：{score} 分")
            fh = getattr(self, "_log_fh", None)
            if fh is not None:
                fh.close()
                self._log_fh = None
        except Exception:
            pass


if __name__ == "__main__":
    app = ScoreApp()
    # 兜底：即使程序被强制结束或异常退出，也尽量把日志落盘
    atexit.register(app.save_session_log)
    app.mainloop()
