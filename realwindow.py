"""새 터미널을 연다: 노드 준비, 노드에서 Claude·Codex 켜기, 대화 이어 열기."""
import os
import re
import shlex
import shutil
import subprocess

import bundle

NEW_CONSOLE = 0x10
WINDOWS = os.name == "nt"
# 리눅스의 터미널과, 그 뒤에 명령을 붙이는 방법
TERMINALS = (("x-terminal-emulator", "-e"), ("gnome-terminal", "--"), ("konsole", "-e"), ("xfce4-terminal", "-x"),
             ("xterm", "-e"))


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
# codex의 뒤에서 도는 서버는 터미널을 닫아도 대화를 붙잡는다. 되는 버전이면 그것 없이 연다
[ "$tool" = codex ] && codex resume --help 2>/dev/null | grep -q -- --no-daemon && set -- "$@" --no-daemon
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
