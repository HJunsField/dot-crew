"""한글을 치는 칸.

Windows의 Tk 글 칸은 조합이 끝난 글자를 나중에 처리할 키 입력으로 줄 세워서, 글자 순서가 섞이거나 빠진다.
그래서 Windows에서는 메모장이 쓰는 기본 입력 칸(EDIT)을 Tk 틀 안에 둔다. 다른 곳에서는 Tk 칸을 그대로 쓴다.

Windows가 Python을 거꾸로 부르게 하지 않는다(tkinter와 섞이면 죽을 수 있다). 단축키는 틈틈이 물어본다.
"""
import os
import tkinter as tk
from tkinter import font as tkfont

POLL = 30  # ms

if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")

    def _declare(function, result, *arguments):
        function.restype, function.argtypes = result, list(arguments)

    _declare(user32.CreateWindowExW, wintypes.HWND, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
             wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
             wintypes.HINSTANCE, ctypes.c_void_p)
    _declare(user32.SendMessageW, ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t)
    _declare(user32.SetWindowTextW, wintypes.BOOL, wintypes.HWND, wintypes.LPCWSTR)
    _declare(user32.GetWindowTextW, ctypes.c_int, wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    _declare(user32.GetWindowTextLengthW, ctypes.c_int, wintypes.HWND)
    _declare(user32.MoveWindow, wintypes.BOOL, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
             ctypes.c_int, wintypes.BOOL)
    _declare(user32.SetFocus, wintypes.HWND, wintypes.HWND)
    _declare(user32.GetFocus, wintypes.HWND)
    _declare(user32.GetKeyState, ctypes.c_short, ctypes.c_int)
    _declare(gdi32.CreateFontW, wintypes.HFONT, *[ctypes.c_int] * 5, *[wintypes.DWORD] * 8, wintypes.LPCWSTR)
    _declare(gdi32.DeleteObject, wintypes.BOOL, wintypes.HGDIOBJ)

WS_CHILD_VISIBLE, WS_VSCROLL = 0x50000000, 0x00200000
ES_MULTILINE, ES_AUTOVSCROLL, ES_AUTOHSCROLL, ES_WANTRETURN = 0x4, 0x40, 0x80, 0x1000
WM_SETFONT, EM_SETSEL = 0x30, 0xB1
VK_RETURN, VK_CONTROL, VK_ESCAPE = 0x0D, 0x11, 0x1B


class NativeInput(tk.Frame):
    """get/insert/delete/focus_set만 있는 글 칸. keys는 {"send": Ctrl+Enter, "enter": Enter, "escape": Esc}."""

    def __init__(self, parent, font, lines=1, keys=None):
        linespace = tkfont.Font(parent, font=font).metrics("linespace")
        super().__init__(parent, height=linespace * lines + 8, width=10, bg="white",
                         highlightthickness=1, highlightbackground="#c9c0ae")
        self.keys, self.down = keys or {}, set()
        self.update_idletasks()  # 틀의 창(HWND)이 있어야 그 안에 만든다
        style = WS_CHILD_VISIBLE | (ES_MULTILINE | ES_AUTOVSCROLL | ES_WANTRETURN | WS_VSCROLL if lines > 1
                                    else ES_AUTOHSCROLL)
        self.edit = user32.CreateWindowExW(0, "EDIT", "", style, 3, 3, 10, linespace * lines,
                                           self.winfo_id(), None, None, None)
        if not self.edit:
            raise OSError("입력 칸을 만들지 못했어요")
        height = -round(self.winfo_fpixels(f"{font[1]}p"))
        self.font = gdi32.CreateFontW(height, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, font[0])
        user32.SendMessageW(self.edit, WM_SETFONT, self.font, 1)
        self.bind("<Configure>", lambda e: user32.MoveWindow(self.edit, 3, 3, max(1, e.width - 8),
                                                              max(1, e.height - 8), True))
        self.bind("<Destroy>", lambda _: gdi32.DeleteObject(self.font))
        self.after(POLL, self.poll)

    def get(self, *_):
        length = user32.GetWindowTextLengthW(self.edit)
        text = ctypes.create_unicode_buffer(length + 2)
        user32.GetWindowTextW(self.edit, text, length + 2)
        return text.value.replace("\r\n", "\n")

    def set(self, text):
        user32.SetWindowTextW(self.edit, text.replace("\n", "\r\n"))
        end = user32.GetWindowTextLengthW(self.edit)
        user32.SendMessageW(self.edit, EM_SETSEL, end, end)

    def delete(self, *_):
        self.set("")

    def insert(self, _, text):
        self.set(self.get() + text)

    def focus_set(self):
        super().focus_set()  # Tk가 창을 먼저 켜고
        user32.SetFocus(self.edit)

    def pressed(self):
        """지금 눌린 단축키 이름. 이 칸에 커서가 있을 때만."""
        if user32.GetFocus() != self.edit:
            return set()
        down = {vk for vk in (VK_RETURN, VK_CONTROL, VK_ESCAPE) if user32.GetKeyState(vk) < 0}
        found = set()
        if VK_RETURN in down:
            found.add("send" if VK_CONTROL in down else "enter")
        if VK_ESCAPE in down:
            found.add("escape")
        return found

    def poll(self):
        if not self.winfo_exists():
            return
        down = self.pressed()
        new, self.down = down - self.down, down  # 누르고 있어도 한 번만
        self.after(POLL, self.poll)
        for name in new:
            if name in self.keys and self.winfo_exists():
                self.keys[name]()


def message_box(parent, font, send):
    """여러 줄 지시 칸. Ctrl+Enter면 send."""
    if os.name == "nt":
        return NativeInput(parent, font, lines=4, keys={"send": send})
    box = tk.Text(parent, height=4, width=10, font=font, wrap="word", undo=True)
    box.bind("<Control-Return>", lambda _: send() or "break")
    return box


def name_box(parent, text, font, done, cancel):
    """한 줄 이름 칸. Enter면 done, Esc면 cancel. (Tk 칸은 창의 <Return>·<Escape>가 받는다.)"""
    if os.name == "nt":
        box = NativeInput(parent, font, keys={"enter": done, "send": done, "escape": cancel})
    else:
        box = tk.Entry(parent, font=font)
    box.insert(0, text)
    return box
