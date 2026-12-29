"""모든 창이 같이 쓰는 색과 단추. 색은 캐릭터 그림의 크림색 바탕에 맞춘다."""
import os
import tkinter as tk

PAPER, INK, FAINT = "#f6f1e7", "#3b3038", "#8a7f86"
CARD, LINE, CODE = "#fffdf8", "#e3dac8", "#efe8d9"
ACCENT, GREEN = "#ffd166", "#b7e4c7"  # "답 기다려요"와 "다 했어요" 말풍선의 색
FONT, CODE_FONT = "Malgun Gothic", "Consolas"


def button(parent, text, command, primary=False, size=9, **more):
    """평평한 단추. primary는 지금 누를 만한 것에만 쓴다."""
    more.setdefault("padx", 8)
    return tk.Button(parent, text=text, command=command, bg=ACCENT if primary else CODE, fg=INK, font=(FONT, size),
                     relief="flat", bd=0, highlightthickness=0, activebackground=ACCENT, activeforeground=INK,
                     disabledforeground="#b9aeb2", cursor="hand2", **more)


class Note(tk.Label):
    """알림 한 줄. 글이 없으면 자리를 차지하지 않는다. 글이 생기면 처음 놓은 자리에 다시 나온다."""

    def __init__(self, parent, **options):
        self.holder = tk.Frame(parent, bg=PAPER)  # 자리를 지키는 틀
        super().__init__(self.holder, **options)

    def pack(self, **options):
        self.holder.pack(**options)
        self._show()

    def config(self, **options):
        super().config(**options)
        if "text" in options:
            self._show()

    def _show(self):
        if self["text"]:
            tk.Label.pack(self, fill="x")
        else:
            self.pack_forget()
            self.holder.config(height=1)  # 비운 틀은 스스로 줄지 않는다


def commit_ime(widget):
    """조합 중인 한글을 지금 글로 확정한다. 안 그러면 마지막 글자가 늦게 들어가 빠지거나 순서가 섞인다."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        user32, imm = ctypes.WinDLL("user32"), ctypes.WinDLL("imm32")
        user32.GetFocus.restype = wintypes.HWND
        imm.ImmGetContext.restype, imm.ImmGetContext.argtypes = wintypes.HANDLE, [wintypes.HWND]
        imm.ImmNotifyIME.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
        imm.ImmReleaseContext.argtypes = [wintypes.HWND, wintypes.HANDLE]
        window = user32.GetFocus()
        context = window and imm.ImmGetContext(window)
        if context:
            imm.ImmNotifyIME(context, 0x15, 0x1, 0)  # NI_COMPOSITIONSTR, CPS_COMPLETE
            imm.ImmReleaseContext(window, context)
    widget.update()  # 확정한 글자가 칸에 들어갈 때까지


def front(window):
    """지금 켠 창을 맨 앞에. 누르거나 끌어 옮길 때도 다른 창 밑에 깔리지 않게 한다."""
    window.attributes("-topmost", True)
    window.bind("<FocusIn>", lambda _: window.lift())
    window.bind("<Button-1>", lambda _: window.lift(), add="+")
    raise_window(window)


def raise_window(window):
    if window.state() != "normal" and window.state() != "zoomed":
        window.deiconify()  # 최소화해 둔 창은 lift만으로는 안 올라온다
    window.lift()
    window.focus_force()
