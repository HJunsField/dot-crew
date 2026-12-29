"""도트 캐릭터 그림. 미리 구운 시트(assets/crew.png)에서 한 칸을 잘라 준다.

시트는 가로로 상태마다 두 장, 세로로 직무 여섯이다. 고치려면 tools/build_sprites.py를 본다.
"""
import os
import re
import tkinter as tk
import zlib

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
SHEET, ICON, ICO = (os.path.join(ASSETS, name) for name in ("crew.png", "icon.png", "dotcrew.ico"))
WIDTH, HEIGHT = 112, 150  # 시트의 한 칸

STATES = ["busy", "waiting", "done", "idle", "stopped", "unknown", "lost"]
# 직무와, 폴더나 컴퓨터 이름에 이 낱말이 있으면 그 직무가 된다. 마음대로 더해도 된다.
ROLES = {
    "dev": {"dev", "app", "web", "site", "api", "front", "frontend", "back", "backend"},
    "network": {"network", "net", "cisco", "router", "switch", "ospf", "vpn", "tac"},
    "windows": {"windows", "win", "ad", "itoc", "desktop"},
    "security": {"security", "sec", "firewall", "asa", "ctf", "auth"},
    "linux": {"linux", "ubuntu", "rocky", "centos", "docker", "nginx", "server"},
    "aws": {"aws", "cloud", "terraform", "k8s", "ec2", "infra"},
}


def role_for(machine, cwd):
    """폴더 이름, 컴퓨터 이름 차례로 낱말을 찾는다. 없으면 이름으로 정한다 (언제 켜도 같다)."""
    folder = re.split(r"[\\/]", cwd.rstrip("\\/"))[-1]
    for name in folder, machine:
        for word in re.findall(r"[a-z]+\d*[a-z]*", name.lower()):
            for role, words in ROLES.items():
                if word in words or word.rstrip("0123456789") in words:
                    return role
    return list(ROLES)[zlib.crc32((machine + cwd).encode("utf-8")) % len(ROLES)]


def cut(sheet, state, frame, role, scale):
    """시트(PhotoImage)에서 한 칸을 정수 배로 키워 잘라 낸다. 정수 배라서 도트가 흐려지지 않는다."""
    x = (STATES.index(state) * 2 + frame) * WIDTH
    y = list(ROLES).index(role) * HEIGHT
    made = tk.PhotoImage(master=sheet.tk, width=WIDTH * scale, height=HEIGHT * scale)
    sheet.tk.call(made, "copy", sheet, "-from", x, y, x + WIDTH, y + HEIGHT, "-zoom", scale)
    return made
