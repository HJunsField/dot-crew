"""[Claude 연결], [Codex 연결]: 깔려 있으면 새 터미널에서 켜고, 없으면 공식 설치 명령을 돌린다."""
import getpass
import os
import re
import shlex
import shutil
import socket
import subprocess

import codex
import realwindow
import sessions

NAMES = {"claude": "Claude Code", "codex": "Codex"}
# 각 회사가 안내하는 설치 명령 그대로
INSTALL = {
    ("claude", True): "irm https://claude.ai/install.ps1 | iex",
    ("claude", False): "curl -fsSL https://claude.ai/install.sh | bash",
    ("codex", True): "irm https://chatgpt.com/codex/install.ps1 | iex",
    ("codex", False): "curl -fsSL https://chatgpt.com/codex/install.sh | sh",
}


def my_address():
    """이 PC의 "사용자이름@IP". 네트워크가 없으면 "". 아무것도 보내지 않고, 바깥으로 나갈 때 쓸 IP만 묻는다."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            ip = probe.getsockname()[0]
        return "" if ip.startswith(("127.", "0.")) else f"{getpass.getuser()}@{ip}"
    except (OSError, KeyError, ImportError):
        return ""


def ssh_hosts(path=""):
    """~/.ssh/config에 적어 둔 컴퓨터 이름들. *나 ?가 든 것은 뺀다."""
    names = []
    try:
        with open(path or os.path.expanduser("~/.ssh/config"), encoding="utf-8", errors="replace") as f:
            for line in f:
                words = line.replace("=", " ", 1).split()
                if words[:1] and words[0].lower() == "host":
                    names += [w for w in words[1:] if not set(w) & set("*?!") and w not in names]
    except OSError:
        pass
    return names


def found(tool):
    """깔려 있으면 켜는 명령(목록), 없으면 None."""
    if tool == "codex":
        return codex.command()
    path = sessions.find_claude()
    return [path] if path else None


def install_command(tool):
    return INSTALL[tool, sessions.WINDOWS]


def _quote(text):
    """PowerShell의 작은따옴표 글."""
    for mark in "'\u2018\u2019\u201a\u201b":
        text = text.replace(mark, mark * 2)
    return f"'{text}'"


def command(tool, folder="", install=False):
    """새 터미널에서 돌릴 명령(목록). folder는 켤 작업 폴더."""
    folder = os.path.expanduser(folder.strip() or "~")
    if sessions.WINDOWS:
        if install:
            script = install_command(tool)
        else:
            run = " ".join(map(_quote, found(tool)))
            script = f"Set-Location -LiteralPath {_quote(folder)}; & {run}"
        return ["powershell", "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", script]
    if install:
        script = install_command(tool)
    else:
        run = shlex.join(found(tool))
        if shutil.which("tmux"):  # tmux 안에서 켜야 창에서 글을 넣을 수 있다
            name = re.sub(r"[^0-9A-Za-z가-힣_-]+", "-", os.path.basename(folder.rstrip("/"))).strip("-") or "home"
            run = shlex.join(["tmux", "new-session", "-A", "-s", f"{tool}-{name}", run])  # 폴더마다 따로
        script = f"cd -- {shlex.quote(folder)} && {run}"
    return ["bash", "-c", script + "; echo; read -r -p 'Enter를 누르면 닫혀요' _"]


def resume_args(tool, session):
    """그 대화를 이어 여는 인자. session이 없으면 지난 대화 목록을 연다."""
    if tool == "claude":
        return ["--resume", *([session] if session else [])]
    return ["resume", session or "--include-non-interactive"]


def _alone(run):
    """codex가 뒤에서 도는 서버 없이 열 수 있으면 --no-daemon을 붙인다. 그 서버는 터미널을 닫아도 대화를 붙잡는다."""
    try:
        done = subprocess.run(run + ["resume", "--help"], stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
                              creationflags=sessions.NO_WINDOW if sessions.WINDOWS else 0)
    except (OSError, subprocess.SubprocessError):
        return []
    return ["--no-daemon"] if b"--no-daemon" in done.stdout else []


def resume_command(tool, folder, session=""):
    """이 PC의 새 터미널에서 대화를 이어 여는 명령(목록)."""
    folder = os.path.expanduser(folder.strip() or "~")
    run = found(tool)
    run = run + resume_args(tool, session) + (_alone(run) if tool == "codex" else [])
    if sessions.WINDOWS:
        script = f"Set-Location -LiteralPath {_quote(folder)}; & {' '.join(map(_quote, run))}"
        return ["powershell", "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", script]
    script = f"cd -- {shlex.quote(folder)} && {shlex.join(run)}"
    return ["bash", "-c", script + "; echo; read -r -p 'Enter를 누르면 닫혀요' _"]


def open_terminal(tool, folder="", install=False):
    """터미널이 없으면 OSError."""
    return realwindow._terminal(command(tool, folder, install))
