"""[도움말]을 누르면 열리는 창: 사용법, 연결, 관리하는 법. 제목을 누르면 펴지고 접힌다. 처음에는 모두 접혀 있다.

위에서 "이 PC"가 Windows인지 Linux인지 고르고, 칸에 주소와 폴더를 적으면 명령에 채워진다.
"""
import os
import shlex
import tkinter as tk

import config
from style import ACCENT, CARD, CODE, CODE_FONT, FAINT, FONT, GREEN, INK, LINE, PAPER, button

HERE = config.HERE
SYSTEMS = {"windows": "Windows", "linux": "Linux"}
# (이름, 입력칸의 말, 안 적었을 때 쓰는 값)
FIELDS = [("address", "노드 주소", "사용자이름@192.168.0.10"), ("name", "노드 이름", "docker"),
          ("folder", "이 PC의 dot-crew 폴더", ""), ("work", "노드에서 일할 폴더", "~")]
FOLDERS = {"windows": r"$HOME\dot-crew", "linux": "~/dot-crew"}  # 다른 운영체제를 볼 때의 폴더 보기
CLONE = "git clone https://github.com/HJunsField/dot-crew.git {folder}"
LINUX_NEEDS = "sudo apt update && sudo apt install -y python3-tk python3-pip git openssh-client fonts-nanum libnotify-bin"
NODE_NEEDS = "sudo apt update && sudo apt install -y openssh-server tmux curl python3 && sudo systemctl enable --now ssh"
ADDRESS_OF = 'echo "$(whoami)@$(hostname -I | cut -d" " -f1)"'
FINGERPRINT = "ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub"

# 운영체제를 안 가리는 것은 문자열, 가리는 것은 {"windows": ..., "linux": ...}
# 단계는 (설명, 명령). 명령이 None이면 설명만 보인다. 명령 하나는 한 번에 붙여 넣어도 되는 것만 담는다.
GUIDE = [
    ("사용법", "", [
        ("내 PC는 자동으로 연결됩니다. Claude Code, Codex, Claude 앱(Code 탭)에서 말을 걸면 캐릭터가 나타납니다.", None),
        ("캐릭터를 누르면 마지막 답을 읽고 복사합니다. 답을 기다리는 캐릭터가 맨 앞입니다.", None),
        ("글을 쓰고 Ctrl+Enter로 보냅니다. 캐릭터 아래가 ✎ 글 넣기일 때만 됩니다.", None),
        ("[터미널에서 열기]: 그 세션이 돌고 있는 터미널을 화면에 띄웁니다. 허락(y/n)을 눌러야 할 때 씁니다.", None),
        ("Esc를 누르면 창이 닫힙니다. 창을 닫아도 쓰던 글은 남습니다.", None),
        ("다른 컴퓨터는 [+ 노드]로 한 번만 더하면, 다음부터 자동으로 연결됩니다.", None),
        ("창 크기는 가장자리를 끌어 바꿉니다. 캐릭터 크기는 Ctrl+휠 또는 Ctrl +/−.", None),
    ]),
    ("Claude Code 연결", "보기 + 글 넣기", {
        "windows": [
            ("설치합니다. 끝나면 PowerShell을 새로 엽니다.", "irm https://claude.ai/install.ps1 | iex"),
            ("켜고 로그인한 뒤 말을 걸면 캐릭터가 나타납니다.", "claude"),
        ],
        "linux": [
            ("설치합니다. 끝나면 터미널을 새로 엽니다.", "curl -fsSL https://claude.ai/install.sh | bash"),
            ("tmux 안에서 켜야 창에서 글을 넣을 수 있습니다. (sudo apt install -y tmux)", "tmux new -s work claude"),
        ],
    }),
    ("Claude 앱으로 쓰기", "설치 없이 보기", [
        ("Claude 데스크톱 앱의 Code 탭에서 일하면 '· 앱' 캐릭터가 나타납니다. 따로 깔 것이 없습니다.", None),
        ("보기와 답 읽기만 됩니다. 글은 앱에서 쓰세요. 허락 대기는 '일하는 중'으로 보입니다.", None),
        ("claude.ai 채팅과 앱의 채팅은 나오지 않습니다.", None),
    ]),
    ("Codex 연결", "이 PC · 노드", [
        ("상태, 허락 대기, 답 읽기와 복사, 글 넣기, 터미널에서 열기가 됩니다.", None),
        ("허락 대기와 터미널에서 열기는 codex를 --no-daemon으로 켜면 안 됩니다.", None),
        ("노드의 Codex: 노드에 python3와 codex가 있으면 같이 나옵니다.", None),
        ("창을 끈 Codex 세션에도 글이 맡겨지고, 뒤에서 실행되거나 다음에 이을 때 실행될 수 있습니다.", None),
        ("설치합니다. Node.js가 있어야 합니다.", "npm install -g @openai/codex"),
        ("켜고 로그인한 뒤 말을 겁니다. 노드에서도 같습니다.", "codex"),
    ]),
    ("노드 연결", "주소만 넣기", [
        ("창의 [+ 노드]에 사용자이름@주소를 넣고 [연결]을 누릅니다.", "{address}"),
        ("처음이면 터미널 창이 뜹니다. 지문이 노드에서 적은 것과 같으면 yes, 그다음 비밀번호를 칩니다.", None),
        ("끝. SSH 열쇠는 알아서 만들어 넣고, 다음부터는 켤 때 자동으로 연결됩니다.", None),
        ("[+ 노드] 목록의 [설정]에서 이름, 주소, 작업 폴더를 바꾸거나 지웁니다.", None),
        ("[Claude 열기]는 그 작업 폴더에서 Claude를 켭니다. (노드에 tmux 필요)", None),
    ]),
    ("노드 준비: 노드가 Linux", "노드에서", [
        ("Ubuntu / Debian: 필요한 것을 깝니다.", NODE_NEEDS),
        ("Rocky / RHEL: 필요한 것을 깝니다.",
         "sudo dnf install -y openssh-server tmux curl python3 && sudo systemctl enable --now sshd"),
        ("Claude Code를 깝니다.", "curl -fsSL https://claude.ai/install.sh | bash"),
        ("한 번 켜서 로그인합니다.", "~/.local/bin/claude"),
        ("방화벽(ufw)을 쓰면 SSH를 허락합니다. (Rocky는 보통 이미 열려 있습니다)", "sudo ufw allow ssh"),
        ("나오는 글이 [+ 노드]에 넣을 주소입니다.", ADDRESS_OF),
        ("지문을 적어 둡니다. 연결할 때 견줍니다.", FINGERPRINT),
    ]),
    ("노드 준비: 노드가 Windows", "WSL", [
        ("Windows 자체는 노드가 될 수 없어서, 그 안의 WSL(Ubuntu)을 노드로 씁니다. Windows 11 22H2 이상.", None),
        ("① 그 Windows의 관리자 PowerShell: WSL을 깔고 다시 시작합니다.", "wsl --install"),
        ("② PowerShell: 바깥에서 닿게 네트워크를 mirrored로 바꿉니다. 이미 .wslconfig가 있으면 직접 고치세요.",
         'Add-Content "$env:USERPROFILE\\.wslconfig" "[wsl2]`nnetworkingMode=mirrored"'),
        ("③ 관리자 PowerShell: 22번 포트로 들어오는 것을 허락합니다.",
         "New-NetFirewallHyperVRule -Name dot-crew-ssh -DisplayName dot-crew-ssh -Direction Inbound "
         "-VMCreatorId '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -Protocol TCP -LocalPorts 22"),
        ("④ WSL을 껐다 켭니다.", "wsl --shutdown; wsl"),
        ("⑤ WSL(Ubuntu) 안: 필요한 것을 깝니다. systemctl 오류가 나면 /etc/wsl.conf의 [boot]에 systemd=true.",
         NODE_NEEDS),
        ("⑥ WSL 안: Claude Code를 깝니다.", "curl -fsSL https://claude.ai/install.sh | bash"),
        ("⑦ WSL 안: 지문을 적어 둡니다.", FINGERPRINT),
        ("주소는 그 Windows의 IP입니다. WSL이 꺼지면 끊기니 WSL 창을 하나 켜 두세요.", "ipconfig"),
    ]),
    ("노드에서 일하기", "tmux", [
        ("[+ 노드] → [설정] → [Claude 열기]를 누르면 아래를 직접 칠 필요가 없습니다.", None),
        ("노드가 Windows면 먼저 WSL에 들어갑니다.", "wsl"),
        ("작업 폴더에서 tmux로 켭니다. 그래야 창에서 글을 넣을 수 있습니다.", "tmux new -s work -c {work} claude"),
        ("Ctrl+B 다음 D로 나온 뒤, 다시 붙습니다.", "tmux attach -t work"),
    ]),
    ("문제 해결", "안 될 때", {
        system: [
            ("캐릭터가 안 나와요: 그 세션에서 말을 한 번 걸어야 나옵니다. Claude Code가 깔렸는지도 봅니다.",
             "claude --version"),
            ("'tmux 밖이에요': 노드와 Linux에서는 tmux 안에서 켠 세션에만 글을 넣을 수 있습니다.",
             "tmux new -s work claude"),
            ("'연결 끊김': 노드가 켜져 있는지, SSH가 되는지 봅니다.", "ssh {address} exit"),
            ("노드를 다시 만들어 지문이 바뀐 것이 맞을 때", "ssh-keygen -R {host}"),
            ("창이 이상해요: 오류 글을 보면서 켭니다.", f"cd {{folder}}{joint} {python} dotcrew.pyw"),
            ("SSH 라이브러리를 다시 깝니다.",
             f"cd {{folder}}{joint} {python} -m pip install --upgrade --target libs -r requirements.txt"),
        ]
        for system, joint, python in (("windows", ";", "python"), ("linux", " &&", "python3"))
    }),
    ("관리하기", "업데이트 · 훅 · 삭제", {
        "windows": [
            ("새 버전을 받습니다. 받은 뒤 창을 다시 켭니다.", "cd {folder}; git pull"),
            ("훅 넣기 (선택). 창에 더한 노드 이름과 같아야 합니다.", "cd {folder}; python hooks.py install {name}"),
            ("훅 빼기", "cd {folder}; python hooks.py remove {name}"),
            ("지우기: 훅을 뺀 뒤 바로가기와 폴더를 지웁니다.", "Remove-Item -Recurse -Force {folder}"),
        ],
        "linux": [
            ("새 버전을 받습니다. 받은 뒤 창을 다시 켭니다.", "cd {folder} && git pull"),
            ("훅 넣기 (선택). 창에 더한 노드 이름과 같아야 합니다.", "cd {folder} && python3 hooks.py install {name}"),
            ("훅 빼기", "cd {folder} && python3 hooks.py remove {name}"),
            ("지우기: 훅을 뺀 뒤 앱 목록 항목과 폴더를 지웁니다.",
             "rm -rf ~/.local/share/applications/dot-crew.desktop {folder}"),
        ],
    }),
    ("처음 설치", "새 PC에 깔 때", {
        "windows": [
            ("Python과 Git을 깝니다. 끝나면 PowerShell을 새로 엽니다.", "winget install Python.Python.3.13 Git.Git"),
            ("내려받습니다.", CLONE),
            ("SSH 라이브러리를 깝니다.", "cd {folder}; python -m pip install --target libs -r requirements.txt"),
            ("바탕 화면에 바로가기를 만듭니다.", "cd {folder}; python shortcut.py"),
        ],
        "linux": [
            ("필요한 것을 깝니다. (Ubuntu / Debian)", LINUX_NEEDS),
            ("내려받습니다.", CLONE),
            ("SSH 라이브러리를 깝니다.",
             "cd {folder} && python3 -m pip install --target libs -r requirements.txt"),
            ("앱 목록에 dot-crew를 만듭니다.", "cd {folder} && python3 shortcut.py"),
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
        self.root.attributes("-topmost", True)  # 캐릭터 창이 "항상 위"라서, 그 밑에 깔리지 않게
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
            number = 0
            for say, command in steps:
                number += command is not None
                mark = "•" if command is None else str(number)
                row = tk.Frame(body, bg=CARD)
                row.pack(fill="x", pady=(px(6), 0))
                tk.Label(row, text=mark, bg=CARD, fg=FAINT, font=(FONT, 9, "bold"), width=2,
                         anchor="n").pack(side="left", anchor="n")
                words = tk.Label(row, text=say, bg=CARD, fg=INK, font=(FONT, 9), anchor="w", justify="left")
                words.pack(side="left", fill="x", expand=True)
                self.wrapped.append((words, 85))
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
