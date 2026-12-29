"""[?]를 누르면 열리는 창: 사용법, 연결, 관리하는 법. 제목을 누르면 펴지고 접힌다. 처음에는 모두 접혀 있다.

위에서 "이 PC"가 Windows인지 Linux인지 고르고, 칸에 주소와 폴더를 적으면 명령에 채워진다.
"""
import os
import shlex
import tkinter as tk

import config
import style
from connect import INSTALL
from style import ACCENT, CARD, CODE, CODE_FONT, FAINT, FONT, GREEN, INK, LINE, PAPER, button

HERE = config.HERE
SYSTEMS = {"windows": "Windows", "linux": "Linux"}
# (이름, 입력칸의 말, 안 적었을 때 쓰는 값)
FIELDS = [("address", "노드 주소", "사용자이름@192.168.0.10"), ("name", "노드 이름", "docker"),
          ("folder", "이 PC의 dot-crew 폴더", ""), ("work", "노드에서 일할 폴더", "~")]
FOLDERS = {"windows": r"$HOME\dot-crew", "linux": "~/dot-crew"}  # 다른 운영체제를 볼 때의 폴더 보기
CLONE = "git clone https://github.com/HJunsField/dot-crew.git {folder}"
LINUX_NEEDS = "sudo apt update && sudo apt install -y python3-tk python3-pip git openssh-client fonts-nanum libnotify-bin"
NODE_NEEDS = "sudo apt update && sudo apt install -y openssh-server tmux curl python3"
ADDRESS_OF = 'echo "$(whoami)@$(hostname -I | cut -d" " -f1)"'
FINGERPRINT = "ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub"

# 운영체제를 안 가리는 단계는 목록, 가리는 것은 {"windows": ..., "linux": ...}
# 단계는 (설명, 명령). 명령이 None이면 설명만 보인다. 명령 하나는 한 번에 붙여 넣어도 되는 것만 담는다.
# 설명이 "+"로 시작하면 앞 단계와 한 묶음이다 (1-1, 1-2).
GUIDE = [
    ("사용법", "", [
        ("캐릭터는 아바타를 만든 만큼만 있습니다. 터미널 세션의 상태는 그 PC의 첫 캐릭터가 알려 줍니다.", None),
        ("캐릭터를 누르면 작업 창이 열립니다. 터미널에서 켠 세션의 답은 그 터미널에서 봅니다.", None),
        ("창은 가장자리를 끌어 키우고, 캐릭터는 Ctrl+휠로 키웁니다. Esc는 창 닫기.", None),
        ("Windows에서 캐릭터 창의 [X]는 작업 표시줄 오른쪽(∧)으로 숨깁니다. 아이콘을 누르면 열고, 우클릭 → [종료]로 끕니다.", None),
    ]),
    ("작업 시키기", "작업 창", [
        ("캐릭터('시켜 주세요')를 누르거나, [+] 목록에서 그 PC의 [작업]을 누릅니다.", None),
        ("[+ Claude] / [+ Codex]로 한 작업을 여러 탭으로 나눕니다. ×로 닫고, 두 번 눌러 이름을 바꿉니다.", None),
        ("탭을 끌면 자리가 바뀝니다. 창 밖에 놓으면 그 세션만 따로 뜨고, 다른 창에 놓으면 합쳐집니다.", None),
        ("Claude나 Codex를 고르고 지시를 써서 Ctrl+Enter. 터미널 없이 그 PC에서 하고 답이 나옵니다.", None),
        ("그 PC에 Claude·Codex가 깔려 있고 로그인돼 있어야 합니다. 처음 한 번은 [설치·로그인].", None),
        ("허락이 필요한 일은 창에 [허락]/[거절]이 뜹니다. 권한을 바꾸면 묻는 범위가 달라집니다.", None),
        ("[+ 아바타]로 같은 PC에 아바타를 더 만듭니다. [꾸미기]에서 이름과 모습을 바꿉니다.", None),
        ("대화는 [새 대화]를 누르거나 폴더를 바꾸기 전까지 이어집니다. dot-crew를 끄면 끝납니다.", None),
    ]),
    ("Claude · Codex 연결", "내 PC", {
        system: [
            ("내 PC의 작업 폴더는 자동으로 채워집니다. 다른 폴더는 적거나 [폴더 찾기]로 고른 뒤 누르세요.", None),
            ("[+] → 내 PC [설정]의 [Claude 연결] / [Codex 연결]을 누릅니다. 없으면 물어보고 깔아 줍니다. 처음엔 로그인하세요.", None),
            ("Claude를 깝니다. ([Claude 연결]이 설치할 때 실행하는 명령)", claude),
            ("+Claude를 켭니다.", "claude"),
            ("Codex를 깝니다. ([Codex 연결]이 설치할 때 실행하는 명령)", codex_),
            ("+Codex를 켭니다.", "codex"),
            ("Claude 데스크톱 앱의 Code 탭은 설치 없이 '· 앱'으로 나옵니다. 보기만 됩니다.", None),
            ("Codex를 --no-daemon으로 켜면 허락 대기 표시가 안 됩니다.", None),
        ]
        for system, claude, codex_ in (
            ("windows", INSTALL["claude", True], INSTALL["codex", True]),
            ("linux", INSTALL["claude", False], INSTALL["codex", False]))
    }),
    ("노드 연결", "다른 컴퓨터", [
        ("창 위 [+]에 사용자이름@주소를 넣고 [연결].  처음이면 뜨는 터미널에 yes와 비밀번호를 칩니다.", "{address}"),
        ("목록의 [설정]에서 이름, 주소, 작업 폴더를 바꾸고, [Claude 연결] / [Codex 연결]로 그 폴더에서 켭니다. 없으면 깔아 줍니다.", None),
        ("직접 켤 때: tmux 안에서 켜면 터미널을 닫아도 계속 돕니다. Ctrl+B, D로 나옵니다.",
         "tmux new -s work -c {work} claude"),
    ]),
    ("자동으로 실행되는 명령", "무엇을 하나", [
        ("작업 창의 Claude: 지시와 허락 답은 표준 입력으로 주고받습니다.",
         "claude -p --input-format stream-json --output-format stream-json --permission-prompt-tool stdio"),
        ("+작업 창의 Codex: 같은 방식입니다.", "codex app-server"),
        ("[+] 연결: SSH 열쇠가 없으면 만듭니다.", "ssh-keygen -q -t ed25519"),
        ("+[+] 연결: 공개 열쇠를 노드에 넣습니다. 비밀번호는 ssh가 직접 받습니다.",
         'ssh {address} "umask 077; mkdir -p ~/.ssh; cat >> ~/.ssh/authorized_keys"'),
        ("상태 보기: 몇 초마다 묻습니다. 노드에서는 SSH로 같은 것을 합니다.", "claude agents --json --all"),
        ("상태 보기: Claude 앱과 Codex는 기록 파일(~/.claude/projects, ~/.codex/sessions)을 읽기만 합니다.", None),
        ("노드의 [Claude 연결]: 없으면 물어보고 깝니다.",
         "ssh -t {address} \"curl -fsSL https://claude.ai/install.sh | bash\""),
        ("+노드의 [Codex 연결]: 없으면 물어보고 깝니다.",
         "ssh -t {address} \"curl -fsSL https://chatgpt.com/codex/install.sh | sh\""),
        ("+깔린 뒤 tmux 안에서 켭니다.", "ssh -t {address} tmux new-session -A -s dot-폴더 claude"),
    ]),
    ("노드 준비: 노드가 Linux", "노드에서", [
        ("Ubuntu / Debian: SSH를 깝니다.", NODE_NEEDS),
        ("+Ubuntu / Debian: SSH를 켭니다.", "sudo systemctl enable --now ssh"),
        ("Rocky / RHEL: SSH를 깝니다.", "sudo dnf install -y openssh-server tmux curl python3"),
        ("+Rocky / RHEL: SSH를 켭니다.", "sudo systemctl enable --now sshd"),
        ("나오는 글이 [+]에 넣을 주소입니다.", ADDRESS_OF),
        ("지문을 적어 둡니다. 처음 연결할 때 견줍니다.", FINGERPRINT),
        ("방화벽(ufw)을 쓰면 SSH를 허락합니다.", "sudo ufw allow ssh"),
        ("Claude Code를 깝니다.", "curl -fsSL https://claude.ai/install.sh | bash"),
        ("+Claude Code를 켭니다. 처음엔 로그인하세요.", "claude"),
        ("Codex를 깝니다.", "curl -fsSL https://chatgpt.com/codex/install.sh | sh"),
        ("+Codex를 켭니다. 처음엔 로그인하세요.", "codex"),
        ("+로그인 뒤 127.0.0.1:1455에 연결할 수 없으면: 이 PC에서 이렇게 들어가 codex를 다시 켭니다. "
         "([설치·로그인]으로 켜면 저절로 이어집니다.)", "ssh -L 1455:127.0.0.1:1455 {address}"),
    ]),
    ("노드 준비: 노드가 Windows", "WSL", [
        ("Windows는 그 안의 WSL(Ubuntu)을 노드로 씁니다. Windows 11 22H2 이상.", None),
        ("관리자 PowerShell: WSL을 깔고 다시 시작합니다.", "wsl --install"),
        ("PowerShell: 네트워크를 mirrored로 바꿉니다. 이미 .wslconfig가 있으면 직접 고치세요.",
         'Add-Content "$env:USERPROFILE\\.wslconfig" "[wsl2]`nnetworkingMode=mirrored"'),
        ("+관리자 PowerShell: 22번 포트를 허락합니다.",
         "New-NetFirewallHyperVRule -Name dot-crew-ssh -DisplayName dot-crew-ssh -Direction Inbound "
         "-VMCreatorId '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -Protocol TCP -LocalPorts 22"),
        ("+WSL을 껐다 켭니다.", "wsl --shutdown; wsl"),
        ("그다음은 WSL 안에서 '노드가 Linux'의 Ubuntu 순서대로. systemctl 오류면 /etc/wsl.conf의 [boot]에 systemd=true.",
         None),
        ("주소는 그 Windows의 IP입니다. WSL 창을 하나 켜 두세요.", "ipconfig"),
    ]),
    ("문제 해결", "안 될 때", {
        system: [
            ("터미널 세션의 상태가 안 보여요: 그 세션에서 말을 한 번 걸어야 잡힙니다.", None),
            ("'연결 끊김': 노드가 켜져 있는지, SSH가 되는지 봅니다.", "ssh {address} exit"),
            ("+가상 머신(VMware 등)이 안 붙어요: 이 PC에서 22번 포트가 닿는지 봅니다.",
             "Test-NetConnection {host} -Port 22" if system == "windows" else "nc -vz {host} 22"),
            ("+안 닿으면 노드 안에서: SSH가 켜져 있는지(active), 주소가 맞는지 봅니다.",
             "systemctl is-active ssh; hostname -I"),
            ("+노드를 다시 만들어 지문이 바뀐 것이 맞을 때", "ssh-keygen -R {host}"),
            ("창이 이상해요: 오류 글을 보면서 켭니다.", f"cd {{folder}}{joint} {python} dotcrew.pyw"),
        ]
        for system, joint, python in (("windows", ";", "python"), ("linux", " &&", "python3"))
    }),
    ("관리 · 설치", "업데이트 · 삭제", {
        "windows": [
            ("새 버전: 알림 영역 아이콘 우클릭 → [종료] 뒤에 받고 다시 켭니다.", "cd {folder}; git pull"),
            ("새 PC에 깝니다: Python과 Git. 끝나면 PowerShell을 새로 엽니다.", "winget install Python.Python.3.13 Git.Git"),
            ("+저장소를 받습니다.", CLONE),
            ("+부품을 깔고 바로가기를 만듭니다.", "cd {folder}; python -m pip install --target libs -r requirements.txt; python shortcut.py"),
            ("훅 넣기 (선택, 상태가 더 정확해짐)", "cd {folder}; python hooks.py install {name}"),
            ("+훅 빼기", "cd {folder}; python hooks.py remove {name}"),
            ("지우기 (훅을 먼저 빼세요)", "Remove-Item -Recurse -Force {folder}"),
        ],
        "linux": [
            ("새 버전을 받고 창을 다시 켭니다.", "cd {folder} && git pull"),
            ("새 PC에 깝니다: 필요한 것.", LINUX_NEEDS),
            ("+저장소를 받습니다.", CLONE),
            ("+부품을 깔고 바로가기를 만듭니다.",
             "cd {folder} && python3 -m pip install --target libs -r requirements.txt && python3 shortcut.py"),
            ("훅 넣기 (선택, 상태가 더 정확해짐)", "cd {folder} && python3 hooks.py install {name}"),
            ("+훅 빼기", "cd {folder} && python3 hooks.py remove {name}"),
            ("지우기 (훅을 먼저 빼세요)", "rm -rf ~/.local/share/applications/dot-crew.desktop {folder}"),
        ],
    }),
]


def first_node():
    """더해 둔 첫 노드의 주소, 이름, 작업 폴더. 도움말의 칸에 미리 적어 손으로 치지 않게 한다."""
    try:
        node = config.load().get("vms", [])[0]
    except (config.ConfigError, IndexError):
        return {}
    return {"address": node["ssh"], "name": node["name"], "work": node.get("folder", "")}


def numbers(steps):
    """단계마다 왼쪽에 적을 번호. 명령이 없는 줄은 "•", 한 묶음은 "1-1", "1-2"."""
    groups, marks = [], []
    for say, command in steps:
        if command is None:
            marks.append(None)
            continue
        if say.startswith("+") and groups:
            groups[-1] += 1
        else:
            groups.append(1)
        marks.append((len(groups), groups[-1]))
    return ["•" if m is None else f"{m[0]}-{m[1]}" if groups[m[0] - 1] > 1 else str(m[0]) for m in marks]


def this_system():
    return "windows" if os.name == "nt" else "linux"


def powershell(text):
    """PowerShell의 작은따옴표 글. 그 안에서는 $와 백틱이 풀리지 않는다. 둥근 따옴표도 따옴표로 친다."""
    for mark in "'\u2018\u2019\u201a\u201b":
        text = text.replace(mark, mark * 2)
    return f"'{text}'"


def shell(path):
    """sh에 넘길 폴더. 맨 앞의 ~는 집 폴더로 풀려야 해서 따옴표 밖에 둔다."""
    if path == "~":
        return path
    if path.startswith("~/"):
        return "~/" + shlex.quote(path[2:]) if path[2:] else "~/"
    return shlex.quote(path)


def commands(system=None, **typed):
    """(제목, 꼬리표, [(설명, 명령)]). 안 적었거나 주소가 이상하면 보기 값을 쓴다."""
    system = system or this_system()
    value = {key: typed.get(key, "").strip() or default for key, _, default in FIELDS}
    if not config.ADDRESS.fullmatch(value["address"]):
        value["address"] = FIELDS[0][2]
    folder = value["folder"] or (HERE if system == this_system() else FOLDERS[system])
    if system == "linux":
        folder, name = shell(folder), shlex.quote(value["name"])
    else:  # $HOME은 풀려야 해서 큰따옴표로 감싼 보기만 따로 둔다
        folder, name = f'"{folder}"' if folder == FOLDERS["windows"] else powershell(folder), powershell(value["name"])
    fills = {"{address}": value["address"], "{host}": value["address"].rpartition("@")[2], "{name}": name,
             "{folder}": folder, "{work}": shell(value["work"])}

    def fill(command):
        for mark, text in fills.items():
            command = command and command.replace(mark, text)
        return command
    return [(title, tag, [(say, fill(command)) for say, command in
                          (steps[system] if isinstance(steps, dict) else steps)]) for title, tag, steps in GUIDE]


class HelpWindow:
    def __init__(self, parent, px):
        self.px, self.system, self.opened = px, this_system(), set()
        self.root = tk.Toplevel(parent, bg=PAPER)
        self.root.title("dot-crew 도움말")
        # 캐릭터 창과 같은 크기로, 그 옆에 위를 맞춰 연다. 캐릭터가 적어 창이 낮으면 읽을 만큼은 키운다
        width = max(parent.winfo_width(), px(370))
        height = min(max(parent.winfo_height(), px(440)), parent.winfo_screenheight() - px(80))
        x = parent.winfo_x() - width - px(8)
        if x < 0:
            x = parent.winfo_x() + parent.winfo_width() + px(8)
        x = max(0, min(x, parent.winfo_screenwidth() - width))
        y = max(0, min(parent.winfo_y(), parent.winfo_screenheight() - height - px(60)))
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(px(340), px(300))
        style.front(self.root)  # 캐릭터 창이 늘 위라서, 그 밑에 깔리지 않게
        self.typed = {key: tk.StringVar(master=self.root, value=HERE if key == "folder" else "")
                      for key, _, _ in FIELDS}
        for key, value in first_node().items():
            self.typed[key].set(value)

        head = tk.Frame(self.root, bg=PAPER, padx=px(8), pady=px(6))
        head.pack(fill="x")
        tk.Label(head, text="도움말", bg=PAPER, fg=INK, font=(FONT, 11, "bold")).pack(side="left")
        self.tabs = {}
        for system, label in reversed(SYSTEMS.items()):
            self.tabs[system] = button(head, label, lambda s=system: self.choose(s), padx=px(8))
            self.tabs[system].pack(side="right", padx=1)
        tk.Label(head, text="이 PC", bg=PAPER, fg=FAINT, font=(FONT, 8)).pack(side="right", padx=px(6))

        self.note = tk.Label(self.root, text="제목을 누르면 펴집니다.", bg=PAPER, fg=FAINT, font=(FONT, 8),
                             anchor="w", padx=px(8), pady=px(3))
        self.note.pack(side="bottom", fill="x")
        scroll = tk.Scrollbar(self.root, relief="flat", bd=0, width=px(10))
        scroll.pack(side="right", fill="y")
        self.canvas = tk.Canvas(self.root, bg=PAPER, highlightthickness=0, yscrollcommand=scroll.set)
        self.canvas.pack(fill="both", expand=True)
        scroll.config(command=self.canvas.yview)
        self.page = tk.Frame(self.canvas, bg=PAPER)
        inside = self.canvas.create_window(0, 0, window=self.page, anchor="nw")
        self.page.bind("<Configure>", lambda e: self.canvas.config(scrollregion=(0, 0, e.width, e.height)))
        self.canvas.bind("<Configure>", lambda e: (self.canvas.itemconfig(inside, width=e.width), self.wrap(e.width)))
        for wheel in "<MouseWheel>", "<Button-4>", "<Button-5>":
            self.root.bind(wheel, self.wheel)

        self.heads, self.bodies, self.wrapped = [], [], []
        self.inputs = self.card("명령에 넣을 값", "주소 · 폴더", 0)
        for row, (key, label, _) in enumerate(FIELDS):
            tk.Label(self.inputs, text=label, bg=CARD, fg=INK, font=(FONT, 9), anchor="w").grid(
                row=row, column=0, sticky="w", pady=2)
            tk.Entry(self.inputs, textvariable=self.typed[key], font=(FONT, 10), relief="solid", bd=1).grid(
                row=row, column=1, sticky="we", padx=(px(8), 0), pady=2)
        self.inputs.columnconfigure(1, weight=1)
        for index, (title, tag, _) in enumerate(commands(self.system), 1):
            self.card(title, tag, index)
        self.inputs.master.pack_configure(after=self.bodies[1].master)  # "사용법" 다음에
        for variable in self.typed.values():
            variable.trace_add("write", lambda *_: self.fill())
        self.buttons = []  # 펴진 곳의 [복사]들
        self.choose(self.system)

    def open_section(self, title):
        """그 제목의 카드만 펴고 거기로 내려간다."""
        index = 1 + [t for t, _, _ in GUIDE].index(title)
        for other in list(self.opened):
            self.toggle(other)
        self.toggle(index)
        self.root.update_idletasks()
        card = self.bodies[index].master
        self.canvas.yview_moveto(card.winfo_y() / max(1, self.page.winfo_reqheight()))
        self.root.lift()

    def card(self, title, tag, index):
        """접고 펴는 카드 하나. 안쪽 틀을 돌려준다."""
        px = self.px
        card = tk.Frame(self.page, bg=CARD, highlightthickness=1, highlightbackground=LINE)
        card.pack(fill="x", padx=px(8), pady=(px(4), 0))
        bar = tk.Frame(card, bg=CARD, cursor="hand2", padx=px(6), pady=px(5))
        bar.pack(fill="x")
        arrow = tk.Label(bar, text="▸", bg=CARD, fg=FAINT, font=(FONT, 11, "bold"), width=2)
        arrow.pack(side="left")
        name = tk.Label(bar, text=title, bg=CARD, fg=INK, font=(FONT, 10, "bold"))
        name.pack(side="left")
        parts = [bar, arrow, name]
        if tag:
            label = tk.Label(bar, text=tag, bg=GREEN, fg=INK, font=(FONT, 8), padx=px(6))
            label.pack(side="right")
            parts.append(label)
        for part in parts:
            part.bind("<Button-1>", lambda _, i=index: self.toggle(i))
        body = tk.Frame(card, bg=CARD, padx=px(8), pady=px(2))
        self.heads.append(arrow)
        self.bodies.append(body)
        return body

    def toggle(self, index):
        self.opened ^= {index}
        self.show(index)
        if index:
            self.fill()
        else:
            self.wrap(self.canvas.winfo_width())

    def show(self, index):
        open_ = index in self.opened
        self.heads[index].config(text="▾" if open_ else "▸")
        if open_:
            self.bodies[index].pack(fill="x", pady=(0, self.px(8)))
        else:
            self.bodies[index].pack_forget()

    def choose(self, system):
        self.system = system
        for key, button in self.tabs.items():
            button.config(bg=ACCENT if key == system else CODE, fg=INK if key == system else FAINT)
        self.typed["folder"].set(HERE if system == this_system() else FOLDERS[system])  # fill도 다시 불린다

    def fill(self):
        """펴진 카드만 다시 그린다."""
        px = self.px
        self.buttons, self.wrapped = [], []
        cards = commands(self.system, **{key: variable.get() for key, variable in self.typed.items()})
        for index, (_, _, steps) in enumerate(cards, 1):
            body = self.bodies[index]
            for old in body.winfo_children():
                old.destroy()
            if index not in self.opened:
                continue
            for mark, (say, command) in zip(numbers(steps), steps):
                row = tk.Frame(body, bg=CARD)
                row.pack(fill="x", pady=(px(6), 0))
                tk.Label(row, text=mark, bg=CARD, fg=FAINT, font=(FONT, 9, "bold"), width=3,
                         anchor="n").pack(side="left", anchor="n")
                words = tk.Label(row, text=say.removeprefix("+"), bg=CARD, fg=INK, font=(FONT, 9), anchor="w", justify="left")
                words.pack(side="left", fill="x", expand=True)
                self.wrapped.append((words, 92))
                if command is None:
                    continue
                box = tk.Frame(body, bg=CODE, padx=px(8), pady=px(6))
                box.pack(fill="x", padx=(px(20), 0), pady=(px(3), 0))
                copy = button(box, "복사", None, primary=True, size=8, padx=px(6))
                copy.config(command=lambda c=command, b=copy: self.copy(c, b))
                copy.pack(side="right", anchor="n")
                code = tk.Label(box, text=command, bg=CODE, fg=INK, font=(CODE_FONT, 9), anchor="w",
                                justify="left")
                code.pack(side="left", fill="x", expand=True)
                self.wrapped.append((code, 145))
                self.buttons.append(copy)
        self.wrap(self.canvas.winfo_width())

    def wrap(self, width):
        for label, used in self.wrapped:
            label.config(wraplength=max(self.px(140), width - self.px(used)))

    def wheel(self, event):
        if self.page.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if event.num == 4 or event.delta > 0 else 1, "units")

    def copy(self, command, button):
        self.root.clipboard_clear()
        self.root.clipboard_append(command)
        button.config(text="복사됨")
        button.after(1500, lambda: button.winfo_exists() and button.config(text="복사"))
        self.note.config(text="붙여 넣고 Enter를 누르세요.")
