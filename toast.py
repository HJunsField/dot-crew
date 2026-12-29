"""Windows 알림 영역(트레이). 캐릭터 아이콘을 두고 알림을 띄우고, 우클릭 메뉴(열기·종료)를 받는다.

PowerShell을 부르는 방법보다 훨씬 가볍다 (프로세스를 새로 만들지 않는다).
아이콘의 창과 메시지 반복은 따로 도는 스레드에 둔다. 그 스레드는 tkinter를 건드리지 않고 events에 적기만 한다.
"""
import ctypes
import os
import queue
import shutil
import subprocess
import threading
from ctypes import wintypes

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 1, 2, 4, 16
WM_NULL, WM_DESTROY, WM_CLOSE, WM_APP = 0, 2, 0x10, 0x8000
WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONUP, NIN_BALLOONUSERCLICK = 0x202, 0x203, 0x205, 0x405
ICON_MESSAGE, SHOW_MESSAGE = WM_APP + 1, WM_APP + 2  # 아이콘에서 온 것, 또 켠 dot-crew가 "보여 줘"
IDI_APPLICATION = 32512
CLASS = "dot-crew-tray"
MENU = ((1, "열기", "open"), (2, "종료", "quit"))


class NOTIFYICONDATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT), ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON), ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HICON)]


if os.name == "nt":
    user32 = ctypes.WinDLL("user32")
    shell32 = ctypes.WinDLL("shell32")
    kernel32 = ctypes.WinDLL("kernel32")
    PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t)

    class WNDCLASS(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", PROC), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

    def _declare(function, result, *arguments):
        function.restype, function.argtypes = result, list(arguments)

    _declare(user32.DefWindowProcW, ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t)
    _declare(user32.RegisterClassW, wintypes.ATOM, ctypes.POINTER(WNDCLASS))
    _declare(user32.CreateWindowExW, wintypes.HWND, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
             wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
             wintypes.HINSTANCE, ctypes.c_void_p)
    _declare(user32.FindWindowW, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR)
    _declare(user32.PostMessageW, wintypes.BOOL, wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t)
    _declare(user32.GetMessageW, wintypes.BOOL, ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT,
             wintypes.UINT)
    _declare(user32.DispatchMessageW, ctypes.c_ssize_t, ctypes.POINTER(wintypes.MSG))
    _declare(user32.DestroyWindow, wintypes.BOOL, wintypes.HWND)
    _declare(user32.RegisterWindowMessageW, wintypes.UINT, wintypes.LPCWSTR)
    _declare(user32.LoadImageW, wintypes.HANDLE, wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int,
             ctypes.c_int, wintypes.UINT)
    _declare(user32.LoadIconW, wintypes.HICON, wintypes.HINSTANCE, ctypes.c_void_p)
    _declare(user32.CreatePopupMenu, wintypes.HMENU)
    _declare(user32.AppendMenuW, wintypes.BOOL, wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR)
    _declare(user32.TrackPopupMenu, ctypes.c_int, wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
             ctypes.c_int, wintypes.HWND, ctypes.c_void_p)
    _declare(user32.DestroyMenu, wintypes.BOOL, wintypes.HMENU)
    _declare(user32.GetCursorPos, wintypes.BOOL, ctypes.POINTER(wintypes.POINT))
    _declare(user32.SetForegroundWindow, wintypes.BOOL, wintypes.HWND)
    _declare(kernel32.GetModuleHandleW, wintypes.HMODULE, wintypes.LPCWSTR)
    shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATA)]


def show_running():
    """이미 켜진 dot-crew가 있으면 그 창을 보이게 하고 True."""
    if os.name != "nt":
        return False
    window = user32.FindWindowW(CLASS, None)
    return bool(window) and bool(user32.PostMessageW(window, SHOW_MESSAGE, 0, 0))


class Toaster:
    def __init__(self, icon_path=""):
        self.events = queue.Queue()  # "open" | "quit". 창 쪽에서 읽는다
        self.icon_path, self.tray, self.data = icon_path, False, None
        ready = threading.Event()
        self.thread = threading.Thread(target=self._loop, args=(ready,), daemon=True)
        self.thread.start()
        ready.wait(3)

    def _loop(self, ready):
        try:
            instance = kernel32.GetModuleHandleW(None)
            again = user32.RegisterWindowMessageW("TaskbarCreated")  # 탐색기가 다시 켜지면 아이콘을 다시 만든다
            self.proc = PROC(lambda *message: self._message(again, *message))  # 창이 있는 동안 붙들어 둔다
            kind = WNDCLASS(lpfnWndProc=self.proc, hInstance=instance, lpszClassName=CLASS)
            user32.RegisterClassW(ctypes.byref(kind))  # 두 번째(시험)는 이미 있어 실패해도 된다
            window = user32.CreateWindowExW(0, CLASS, "dot-crew", 0, 0, 0, 0, 0, None, None, instance, None)
            if not window:
                return
            icon = user32.LoadImageW(None, self.icon_path, 1, 0, 0, 0x10 | 0x40) \
                or user32.LoadIconW(None, IDI_APPLICATION)  # LR_LOADFROMFILE | LR_DEFAULTSIZE
            self.data = NOTIFYICONDATA(cbSize=ctypes.sizeof(NOTIFYICONDATA), hWnd=window, uID=1,
                                       uCallbackMessage=ICON_MESSAGE, hIcon=icon, szTip="dot-crew")
            self.tray = bool(self.add())
        finally:
            ready.set()
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.DispatchMessageW(ctypes.byref(message))
            if message.message == WM_CLOSE:
                break

    def _message(self, again, window, message, wparam, lparam):
        if message == ICON_MESSAGE:
            if lparam in (WM_LBUTTONUP, WM_LBUTTONDBLCLK, NIN_BALLOONUSERCLICK):
                self.events.put("open")
            elif lparam == WM_RBUTTONUP:
                self._menu(window)
        elif message == SHOW_MESSAGE:
            self.events.put("open")
        elif message == again:
            self.tray = bool(self.add())
        elif message == WM_CLOSE:
            shell32.Shell_NotifyIconW(NIM_DELETE, self.data)
            user32.DestroyWindow(window)
        else:
            return user32.DefWindowProcW(window, message, wparam, lparam)
        return 0

    def _menu(self, window):
        menu = user32.CreatePopupMenu()
        for number, text, _ in MENU:
            user32.AppendMenuW(menu, 0, number, text)
        at = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(at))
        user32.SetForegroundWindow(window)  # 안 그러면 다른 곳을 눌러도 메뉴가 안 닫힌다
        picked = user32.TrackPopupMenu(menu, 0x100 | 0x2, at.x, at.y, 0, window, None)  # 고른 번호를 돌려받는다
        user32.PostMessageW(window, WM_NULL, 0, 0)
        user32.DestroyMenu(menu)
        for number, _, event in MENU:
            if picked == number:
                self.events.put(event)

    def add(self):
        self.data.uFlags = NIF_ICON | NIF_TIP | NIF_MESSAGE
        return shell32.Shell_NotifyIconW(NIM_ADD, self.data)

    def show(self, title, text):
        if not self.data:
            return
        self.data.szInfoTitle, self.data.szInfo = title[:63], text[:255]
        self.data.uFlags = NIF_INFO
        if not shell32.Shell_NotifyIconW(NIM_MODIFY, self.data) and self.add():
            self.data.uFlags = NIF_INFO
            shell32.Shell_NotifyIconW(NIM_MODIFY, self.data)

    def close(self):
        if self.data:
            user32.PostMessageW(self.data.hWnd, WM_CLOSE, 0, 0)
            self.thread.join(2)


class DesktopToaster:
    """리눅스의 알림. notify-send(libnotify-bin)가 없으면 말풍선만 뜬다."""

    tray = False  # 숨겨 둘 곳이 없으니 창을 닫으면 끝난다

    def __init__(self, icon_path=""):
        self.events = queue.Queue()
        self.command = shutil.which("notify-send")

    def show(self, title, text):
        if self.command:
            try:
                subprocess.Popen([self.command, "--app-name=dot-crew", "--", title[:63], text[:255]],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass

    def close(self):
        pass


if os.name != "nt":
    Toaster = DesktopToaster
