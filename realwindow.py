"""진짜 Claude 창을 연다. 이 PC의 세션은 그 창을 앞으로, tmux 세션은 새 터미널에서 ssh로 붙는다."""
import ctypes
import os
import re
import shlex
import shutil
import subprocess
import sys
from ctypes import wintypes

import bundle
import codex
import sessions

NEW_CONSOLE = 0x10
WINDOWS = os.name == "nt"
# 리눅스의 터미널과, 그 뒤에 명령을 붙이는 방법
TERMINALS = (("x-terminal-emulator", "-e"), ("gnome-terminal", "--"), ("konsole", "-e"), ("xfce4-terminal", "-x"),
             ("xterm", "-e"))
if WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    WALKER = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
if WINDOWS:
    for function in user32.GetAncestor, user32.GetWindow:
        function.argtypes, function.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
    for function in user32.IsWindowVisible, user32.IsIconic, user32.SetForegroundWindow, user32.GetWindowTextLengthW:
        function.argtypes = [wintypes.HWND]
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

# 그 claude가 있는 tmux 칸에 붙는다. $1 = 프로세스 번호
ATTACH = r'''
socket=$(tr '\0' '\n' <"/proc/$1/environ" | sed -n 's/^TMUX=\([^,]*\),.*/\1/p')
tty=/dev/$(ps -o tty= -p "$1")
where=$([ -n "$socket" ] && tmux -S "$socket" list-panes -a -F '#{pane_tty} #{session_name}:#{window_index}.#{pane_index}' |
        sed -n "s|^$tty ||p" | head -n 1)
[ -n "$where" ] && exec tmux -S "$socket" attach -t "$where"
echo "세션을 찾지 못했어요. Enter를 누르면 닫혀요."; read -r _
'''


class PROCESS(ctypes.Structure):  # PROCESSENTRY32W
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                ("name", wintypes.WCHAR * 260)]


def open_tmux(address, pid, startup=None):
    """새 터미널에서 그 tmux 칸에 붙는다. address가 없으면 이 PC(리눅스)의 tmux다."""
    attach = ["sh", "-c", ATTACH, "dot-cat", str(int(pid))]
    command = ["ssh", "-t", "--", address, shlex.join(attach)] if address else attach
    return _terminal(command, startup)


def open_codex(address, talk):
    """새 터미널에서 codex resume으로 같은 대화를 연다. 백그라운드 서버가 쥔 세션에만 쓴다."""
    talk = talk[len(codex.MARK):] if talk.startswith(codex.MARK) else talk
    if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z-]*", talk):
        raise OSError("모르는 세션 번호")
    if address:
        inside = 'PATH="$HOME/.local/bin:$HOME/.npm-global/bin:/usr/local/bin:$PATH"; exec codex resume "$1"'
        return _terminal(["ssh", "-t", "--", address, shlex.join(["sh", "-c", inside, "dot-cat", talk])])
    start = codex.command()
    if not start:
        raise OSError("codex를 찾지 못했어요")
    return _terminal(start + ["resume", talk])


def open_setup(address):
    """새 터미널에서 setup_node.py를 돌린다."""
    return _terminal(bundle.helper("setup_node", address, console=True))


# $1 = 작업 폴더, $2 = tmux 이름, $3 = claude나 codex. 없으면 묻고 깐 뒤 켠다. 같은 tmux 이름이 있으면 거기에 붙는다
START = r'''PATH="$HOME/.local/bin:$HOME/.npm-global/bin:/usr/local/bin:$PATH"
stop() { echo "$1"; echo "Enter를 누르면 닫혀요."; read -r _; exit 1; }
if ! command -v "$3" >/dev/null 2>&1; then
    printf '이 노드에 %s가 없어요. 설치할까요? [Y/n] ' "$3"; read -r answer
    case "$answer" in [nN]*) exit 0 ;; esac
    command -v curl >/dev/null 2>&1 || stop "curl이 필요해요: sudo apt install -y curl"
    case "$3" in
        claude) curl -fsSL https://claude.ai/install.sh | bash ;;
        codex) curl -fsSL https://chatgpt.com/codex/install.sh | sh ;;
    esac
    command -v "$3" >/dev/null 2>&1 || stop "설치하지 못했어요. 위의 글을 확인하세요."
fi
tool=$(command -v "$3")
if ! command -v tmux >/dev/null 2>&1; then
    echo "글을 넣으려면 tmux가 필요해 깝니다. sudo 비밀번호를 물을 수 있어요."
    sudo apt-get install -y tmux || sudo dnf install -y tmux
fi
case "$1" in "~") folder=$HOME ;; "~/"*) folder=$HOME/${1#??} ;; *) folder=$1 ;; esac
cd -- "$folder" || stop "폴더가 없어요: $1"
command -v tmux >/dev/null 2>&1 && exec tmux new-session -A -s "$2" "$tool"
exec "$tool"'''


def open_node(address, folder, tool="claude"):
    """새 터미널에서 그 노드에 SSH로 들어가 claude나 codex를 켠다. 없으면 먼저 묻고 깐다."""
    folder = folder.strip() or "~"
    name = re.sub(r"[^0-9A-Za-z가-힣_-]+", "-", folder.rstrip("/").rpartition("/")[2]).strip("-") or "home"
    name = f"dot-{name}" if tool == "claude" else f"dot-{tool}-{name}"
    # Codex 로그인은 노드의 127.0.0.1:1455로 돌아온다. 브라우저는 이 PC에 있어서 그 문을 SSH로 이어 준다
    forward = ["-L", "1455:127.0.0.1:1455"] if tool == "codex" else []
    return _terminal(["ssh", "-t", *forward, "--", address,
                      shlex.join(["sh", "-c", START, "dot-cat", folder, name, tool])])


# $1 = 작업 폴더, $2 = claude나 codex, 나머지 = 그 도구에 줄 인자
RESUME = r'''PATH="$HOME/.local/bin:$HOME/.npm-global/bin:/usr/local/bin:$PATH"
stop() { echo "$1"; echo "Enter를 누르면 닫혀요."; read -r _; exit 1; }
folder=$1 tool=$2; shift 2
command -v "$tool" >/dev/null 2>&1 || stop "이 노드에 $tool 가 없어요. 작업 창의 [설치·로그인]을 먼저 누르세요."
case "$folder" in "~") folder=$HOME ;; "~/"*) folder=$HOME/${folder#??} ;; esac
cd -- "$folder" || stop "폴더가 없어요: $folder"
"$tool" "$@"
echo; echo "Enter를 누르면 닫혀요."; read -r _'''


def open_resume(address, folder, tool, args):
    """새 터미널에서 그 노드에 SSH로 들어가 대화를 이어 연다."""
    return _terminal(["ssh", "-t", "--", address,
                      shlex.join(["sh", "-c", RESUME, "dot-crew", folder.strip() or "~", tool, *args])])


def _terminal(command, startup=None):
    if WINDOWS:
        return subprocess.Popen(command, creationflags=NEW_CONSOLE, startupinfo=startup)
    for terminal, option in TERMINALS:
        if shutil.which(terminal):
            return subprocess.Popen([terminal, option, *command], start_new_session=True)
    raise OSError("터미널을 찾지 못했어요")


def find(pid):
    """이 PC의 세션이 보이는 창. 못 찾으면 0. 남의 콘솔에 잠깐 붙어야 해서 다른 프로세스에 맡긴다."""
    done = subprocess.run(bundle.helper("realwindow", str(int(pid))), stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=10, creationflags=sessions.NO_WINDOW)
    return int(done.stdout.strip() or 0)


def bring(window):
    """창을 앞으로. 사용자가 방금 이 프로그램의 단추를 눌렀을 때만 Windows가 허락한다."""
    if user32.IsIconic(window):
        user32.ShowWindow(window, 9)  # SW_RESTORE
    return bool(user32.SetForegroundWindow(window))


def _console_window(pid):
    """콘솔 창, 또는 Windows Terminal이면 그 콘솔을 보여 주는 창."""
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetConsoleWindow.restype = wintypes.HWND
    kernel.FreeConsole()
    kernel.SetConsoleCtrlHandler(None, True)
    if not kernel.AttachConsole(pid):
        return 0
    window = kernel.GetConsoleWindow()
    kernel.FreeConsole()
    # Windows Terminal의 콘솔은 가짜 창(PseudoConsoleWindow)이고, 그것의 주인이 진짜 터미널 창이다.
    window = user32.GetAncestor(window, 3)  # GA_ROOTOWNER. 주인이 없으면 자기 자신
    name = ctypes.create_unicode_buffer(40)
    user32.GetClassNameW(window, name, 40)
    return window if user32.IsWindowVisible(window) and name.value != "PseudoConsoleWindow" else 0


def _parent_window(pid):
    """부모를 거슬러 올라가며 보이는 창이 딱 하나인 프로그램을 찾는다. 둘 이상이면 어느 것인지 몰라 포기한다."""
    windows = {}

    def collect(window, _):
        if user32.IsWindowVisible(window) and user32.GetWindowTextLengthW(window) and not user32.GetWindow(window, 4):
            owner = wintypes.DWORD()
            user32.GetWindowThreadProcessId(window, ctypes.byref(owner))
            windows.setdefault(owner.value, []).append(window)
        return True

    user32.EnumWindows(WALKER(collect), 0)
    processes = _processes()
    while pid in processes:
        pid, name = processes.pop(pid)
        if processes.get(pid, (0, ""))[1].lower() == "explorer.exe":
            return 0  # 바탕 화면까지 왔다
        if pid in windows:
            return windows[pid][0] if len(windows[pid]) == 1 else 0
    return 0


def _processes():
    """{프로세스 번호: (부모 번호, 파일 이름)}"""
    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = wintypes.HANDLE(kernel.CreateToolhelp32Snapshot(2, 0))
    entry, found = PROCESS(size=ctypes.sizeof(PROCESS)), {}
    more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        found[entry.pid] = entry.parent, entry.name
        more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    kernel.CloseHandle(snapshot)
    return found


if __name__ == "__main__":
    target = int(sys.argv[1])
    print(_console_window(target) or _parent_window(target))
