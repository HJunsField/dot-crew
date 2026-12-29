"""[Claude 연결], [Codex 연결]: 깔려 있으면 새 터미널에서 켜고, 없으면 공식 설치 명령을 돌린다."""
import os
import re
import shlex
import shutil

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


def open_terminal(tool, folder="", install=False):
    """터미널이 없으면 OSError."""
    return realwindow._terminal(command(tool, folder, install))
