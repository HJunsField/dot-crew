"""dot-crew: 여러 컴퓨터의 Claude Code 세션을 도트 캐릭터로 보여 주는 작은 창.

켜는 법 (PowerShell): Start-Process pythonw dotcrew.pyw
"""
import ctypes
import os
import queue
import threading
import time
import tkinter as tk
from ctypes import wintypes
from tkinter import filedialog, messagebox

import codex
import config
import connect
import realwindow
import sender
import sessions
import sprites
import style
from catwindow import CatWindow, NodeWindow
from helpwindow import HelpWindow
import tasks
from workwindow import WorkWindow
import toast
from toast import Toaster

TICK = 600                       # 밀리초. 그림 두 장을 번갈아 보이는 간격
PAPER, INK, FAINT = "#f6f1e7", "#3b3038", "#8a7f86"
BUBBLE = {"waiting": "#ffd166", "done": "#b7e4c7", "stopped": "#f4b6b0"}  # 말풍선을 띄우는 상태와 색
GOOD, BAD = BUBBLE["done"], BUBBLE["stopped"]
FONT = "Malgun Gothic"
EVERY = 2                        # 초. 상태를 읽는 간격
REST = 10                        # 초. 계속 닿지 않는 컴퓨터를 두드리는 간격
SETUP_WAIT = 180                 # 초. 새 노드에 열쇠를 넣는 것을 기다리는 시간
PC = "@pc"  # 세션이 아니라 PC를 나타내는 캐릭터의 key
DOTS = (1, 2, 3)                 # 고를 수 있는 캐릭터 크기
SEND_WAIT = 12                   # 초. 보낸 뒤 일하기 시작하는 것을 이만큼 기다려 본다


class Watcher(threading.Thread):
    """컴퓨터 한 대를 맡아 정해진 간격으로 상태를 읽는다. 결과는 큐로만 넘긴다.

    컴퓨터마다 스레드가 따로라서 한 대가 느리거나 꺼져도 나머지는 기다리지 않는다.
    """

    def __init__(self, name, address, every, results, nudge):
        super().__init__(daemon=True)
        self.machine, self.address, self.every, self.results, self.nudge = name, address, every, results, nudge
        self.node = None                     # SSH 접속. 이 PC면 None
        self.wake = threading.Event()
        self.stopped = False                 # 노드를 지우거나 바꾸면 참
        self.due = time.monotonic() + 60     # 이때까지 소식이 없으면 보이는 상태를 믿을 수 없다
        if address:
            try:
                import remote                # 노드가 있을 때만 SSH 라이브러리를 읽는다
                self.node = remote.Node(name, address)
            except ImportError:
                pass

    def run(self):
        source = self.node or (Missing() if self.address else sessions.Here(self.machine))
        failures = 0
        while not self.stopped:
            self.wake.clear()
            try:
                found = source.ask()
                if self.stopped:
                    break
                self.results.put((self.machine, found, None))
                failures = 0
            except Exception as error:       # 모르는 오류로 스레드가 죽으면 옛 상태가 영영 남는다
                if not isinstance(error, sessions.ProbeError):
                    error = sessions.ProbeError("unknown", f"냥이 안에서 오류가 났어요 ({type(error).__name__})")
                self.results.put((self.machine, None, error))
                failures += 1
            self.nudge()
            # 한 번 끊긴 것은 곧 다시 잇고, 계속 안 되는 컴퓨터는 자꾸 두드리지 않는다.
            pause = REST if failures > 1 else self.every
            self.due = time.monotonic() + pause + sessions.TIMEOUT + 5
            self.wake.wait(pause)
        if self.node:
            self.node.close()

    def stop(self):
        self.stopped = True
        self.wake.set()


class Missing:
    """asyncssh가 없을 때 노드의 자리를 지킨다."""

    def ask(self):
        raise sessions.ProbeError("unknown", "asyncssh를 깔아야 해요 (INSTALL.md)")


class App:
    def __init__(self, settings, place=None):
        self.root = tk.Tk()
        self.root.title("dot-crew")
        self.root.configure(bg=PAPER)
        self.unit = self.root.winfo_fpixels("1i") / 96   # 화면 배율 (150%면 1.5)
        place = place or {}
        self.dot = place["dot"] if place.get("dot") in DOTS else max(1, int(self.unit + 0.25))  # 캐릭터 점 크기. 정수
        self.cell_w = self.cell_width()
        self.sheet = tk.PhotoImage(master=self.root, file=sprites.SHEET)
        self.images, self.frame, self.layout, self.names = {}, 0, None, {}
        self.windows = {}      # (컴퓨터, key) -> 열린 CatWindow
        self.drafts = {}       # (컴퓨터, key) -> 쓰다 만 글. 메모리에만 둔다
        self.sending = {}      # (컴퓨터, key) -> 보내는 중인 글. 확인하는 동안은 (보내기 전 worked, 그만 볼 때, 글)
        self.marks = {}        # (컴퓨터, key) -> 캐릭터가 잠깐 할 말: (색, 큰 말, 작은 말, 그만할 때)

        local = settings.get("local", {})
        self.results = queue.Queue()   # 일꾼 스레드 -> 화면: 읽은 상태
        self.calls = queue.Queue()     # 일꾼 스레드 -> 화면: 대신 불러 줄 함수
        self.watchers, self.trackers = {}, {}

        self.place, self.moved = place, None             # 파일에 적힌 창 자리, 바로 앞 순간의 창 자리
        self.tall, self.expected = place.get("height"), None  # 사용자가 정한 높이, 우리가 정한 높이
        bar = tk.Frame(self.root, bg=PAPER)
        bar.pack(fill="x")
        self.summary = tk.Label(bar, bg=PAPER, fg=FAINT, font=(FONT, 9), anchor="w", text="캐릭터를 부르는 중…")
        style.button(bar, "+", self.show_nodes, size=8, width=2).pack(side="right")
        self.help = self.nodes = None
        self.work = []  # 열린 작업 창들
        self.talks, self.panes = {}, {}  # (PC, 주소, 도구, 번호, 세션) → 대화, (PC, 번호) → {(도구, 세션): 이름} (탭 순서대로)
        self.work_drafts, self.work_modes = {}, {}  # (PC, 번호, 세션) → 쓰던 글, 고른 권한. 창을 옮겨도 따라간다
        self.working = {}
        style.button(bar, "?", self.show_help, size=8, width=2).pack(side="right", padx=2)
        self.summary.pack(side="left", padx=6)      # 단추 뒤에 놓아야 창이 좁을 때 단추가 아니라 이 글이 잘린다
        self.shelf = tk.Frame(self.root, bg=PAPER)  # 캐릭터가 앉는 자리
        self.shelf.pack(fill="both", expand=True)
        self.scroll = tk.Scrollbar(self.shelf)
        self.canvas = tk.Canvas(self.shelf, bg=PAPER, highlightthickness=0, yscrollcommand=self.scroll.set,
                                width=self.cell_w * 3 + self.scroll.winfo_reqwidth(), height=self.px(140))
        self.scroll.config(command=self.canvas.yview)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.cats_h = self.px(140)                  # 캐릭터를 다 보이는 데 필요한 높이
        for wheel in "<MouseWheel>", "<Button-4>", "<Button-5>":  # 4와 5는 리눅스의 휠
            self.canvas.bind(wheel, self.wheel)
        self.canvas.bind("<Configure>", lambda _: self.redraw())

        for key, step in ("plus", 1), ("equal", 1), ("KP_Add", 1), ("minus", -1), ("KP_Subtract", -1):
            self.root.bind(f"<Control-{key}>", lambda _, step=step: self.zoom(step))
        self.canvas.bind("<Control-MouseWheel>", lambda e: self.zoom(1 if e.delta > 0 else -1))
        self.canvas.bind("<Control-Button-4>", lambda _: self.zoom(1))
        self.canvas.bind("<Control-Button-5>", lambda _: self.zoom(-1))

        style.front(self.root)  # 늘 다른 창 위에
        self.icon = tk.PhotoImage(master=self.root, file=sprites.ICON)
        self.root.iconphoto(True, self.icon)
        self.root.update()
        if place:
            self.root.geometry(f"{max(place['width'], self.cell_w + self.px(20))}x{self.root.winfo_height()}"
                               f"+{place['x']}+{place['y']}")
        else:
            # 주 모니터의 오른쪽 아래. 그 안에 놓아야 fit이 옆 모니터를 고르지 않는다
            self.root.geometry(f"+{self.root.winfo_screenwidth() - self.root.winfo_width() - self.px(24)}"
                               f"+{self.root.winfo_screenheight() - self.root.winfo_height()}")
        self.fit()
        self.handle = wintypes.HWND(int(self.root.wm_frame(), 16))
        self.toaster = Toaster(sprites.ICO)
        self.hidden = []  # 알림 영역으로 숨길 때 같이 숨긴 창들
        self.root.protocol("WM_DELETE_WINDOW", self.hide)
        self.local = local.get("name", "내 PC")  # 이 PC. 따로 더하지 않아도 늘 첫 노드다
        self.add_machine(self.local, None, local.get("every", EVERY))
        for vm in settings.get("vms", []):
            self.add_machine(vm["name"], vm["ssh"], vm.get("every", EVERY))
        self.watch_tray()
        self.tick()

    def cell_width(self):
        return max(self.px(116), sprites.WIDTH * self.dot + self.px(4))

    def zoom(self, step):
        """캐릭터를 한 단계 키우거나 줄이고, 한 줄에 셋이 앉게 창의 폭을 맞춘다."""
        dot = min(max(self.dot + step, DOTS[0]), DOTS[-1])
        if dot == self.dot:
            return
        self.dot, self.tall = dot, None
        self.cell_w, self.images = self.cell_width(), {}
        width = self.cell_w * 3 + self.scroll.winfo_reqwidth()
        self.canvas.config(width=width)
        self.root.geometry(f"{width}x{self.root.winfo_height()}")
        self.root.update_idletasks()
        self.redraw()
        self.fit()

    def local_folder(self):
        try:
            return config.load().get("local", {}).get("folder", "")
        except config.ConfigError:
            return ""

    def auto_folder(self):
        """폴더를 정하지 않았을 때 쓰는 값: 내 PC에서 지금 보이는 세션의 폴더, 없으면 집 폴더."""
        tracker = self.trackers.get(self.local)
        here = sorted((s for s in (tracker.cats.values() if tracker else ()) if s.cwd and os.path.isdir(s.cwd)),
                      key=lambda s: (s.turn[1:], s.cwd))
        return here[-1].cwd if here else os.path.expanduser("~")

    def connect(self, tool, folder=""):
        """깔려 있으면 folder에서(비었으면 저장한 폴더, 그것도 없으면 자동) 새 터미널에 켠다. 없으면 묻고 깐다."""
        folder = os.path.expanduser(folder or self.local_folder() or self.auto_folder())
        if not os.path.isdir(folder):
            messagebox.showerror("dot-crew", f"폴더가 없어요: {folder}", parent=self.root)
            return
        name, install = connect.NAMES[tool], not connect.found(tool)
        if install and not messagebox.askyesno(
                "dot-crew", f"{name}가 없어요. 내려받아 설치할까요?\n\n새 터미널에서 이 명령이 실행돼요:\n"
                            f"{connect.install_command(tool)}", parent=self.root):
            return
        try:
            connect.open_terminal(tool, folder, install)
        except OSError:
            messagebox.showerror("dot-crew", "터미널을 찾지 못해 열 수 없어요.", parent=self.root)
            return
        if install:
            messagebox.showinfo("dot-crew", f"설치가 끝나면 [{'Claude' if tool == 'claude' else 'Codex'} 연결]을 "
                                            "한 번 더 누르세요. 켜지면 로그인하면 돼요.", parent=self.root)

    def show_nodes(self):
        if self.nodes and self.nodes.root.winfo_exists():
            style.raise_window(self.nodes.root)
        else:
            self.nodes = NodeForm(self)

    def show_help(self, section="", system=None):
        if self.help and self.help.root.winfo_exists():
            style.raise_window(self.help.root)
        else:
            self.help = HelpWindow(self.root, self.px)
        if section:
            self.help.open_section(section, system)

    def add_machine(self, name, address, every=EVERY):
        self.trackers[name] = sessions.Tracker(name)
        self.watchers[name] = Watcher(name, address, every, self.results, self.nudge)
        self.watchers[name].start()
        self.layout = None  # 세션이 없어도 새 PC의 캐릭터가 바로 보이게

    def working_now(self):
        """작업 창에서 시킨 일이 도는 아바타들. (PC, 번호) → "busy", 허락을 기다리면 "waiting"."""
        now = {}
        for (machine, _, _, number, _), talk in self.talks.items():
            if talk.asks:
                now[machine, number] = "waiting"
            elif talk.running:
                now.setdefault((machine, number), "busy")
        return now

    def sessions_of(self, machine, number):
        """그 아바타의 세션들 [(도구, 번호)], 탭 순서대로. 처음에는 Claude와 Codex 하나씩."""
        return list(self.tabs_of(machine, number))

    def tabs_of(self, machine, number):
        """{(도구, 번호): 세션 이름}. config.json에 적어 둔 것을 처음 한 번 읽는다."""
        if (machine, number) not in self.panes:
            tabs = {}
            for tab in config.load_jobs(machine).get(number, {}).get("tabs", []):
                try:
                    tool, index, name = tab
                    if tool in tasks.MODES:
                        tabs[tool, int(index)] = str(name)
                except (TypeError, ValueError):
                    pass  # 손으로 고치다 틀린 것은 건너뛴다
            self.panes[machine, number] = tabs or {(tool, 1): f"세션 {i}" for i, tool in enumerate(tasks.MODES, 1)}
        return self.panes[machine, number]

    def save_tabs(self, machine, number):
        try:
            config.save_job(machine, number, {"tabs": [[*s, name] for s, name in self.tabs_of(machine, number).items()]})
        except (config.ConfigError, OSError):
            pass  # 다음에 켤 때 탭이 처음 모양일 뿐이다

    def rename_session(self, machine, number, session, name):
        self.tabs_of(machine, number)[session] = name
        self.save_tabs(machine, number)

    def swap_sessions(self, machine, number, one, other):
        """탭 두 개의 자리를 바꾼다."""
        tabs = self.tabs_of(machine, number)
        order = list(tabs)
        i, j = order.index(one), order.index(other)
        order[i], order[j] = order[j], order[i]
        self.panes[machine, number] = {s: tabs[s] for s in order}
        self.save_tabs(machine, number)

    def talk_of(self, machine, number, session):
        """세션의 대화. 아직 말을 걸지 않았으면 None."""
        return self.talks.get((machine, self.watchers[machine].address, session[0], number, session[1]))

    def work_of(self, machine, number):
        return [w for w in self.work if (w.machine, w.number) == (machine, number)]

    def open_work(self, machine, number=1):
        """그 아바타의 작업 창. 열려 있으면 모두 앞으로, 없으면 허락을 기다리거나 일하는 세션부터 연다."""
        for s in self.terminals(machine):  # 터미널의 "다 했어요"는 캐릭터를 누르면 본 것으로 친다
            self.trackers[machine].seen(s.key)
        self.redraw()
        for window in self.work_of(machine, number):
            style.raise_window(window.root)
        if self.work_of(machine, number):
            return
        sessions_ = self.sessions_of(machine, number)
        talks = [(s, self.talk_of(machine, number, s)) for s in sessions_]
        first = next((s for s, t in talks if t and t.asks), None) or next((s for s, t in talks if t and t.running),
                                                                          sessions_[0])
        self.work.append(WorkWindow(self, machine, number, first, set(sessions_)))

    def add_session(self, machine, number, tool):
        """세션 탭을 하나 더 만든다. 만든 세션을 돌려준다."""
        tabs = self.tabs_of(machine, number)
        session = tool, max((n for t, n in tabs if t == tool), default=0) + 1
        k = 1
        while f"세션 {k}" in tabs.values():
            k += 1
        tabs[session] = f"세션 {k}"
        self.save_tabs(machine, number)
        return session

    def pop_out(self, source, session, x, y):
        """탭을 창 밖 (x, y)에 놓으면 그 세션만 따로 띄운다. 탭이 하나뿐인 창은 옮기기만 한다."""
        place = x - self.px(60), y - self.px(12)
        if len(source.held) < 2:
            source.root.geometry(f"+{place[0]}+{place[1]}")
            return
        source.release(session)
        window = WorkWindow(self, source.machine, source.number, session, {session})
        window.root.geometry(f"+{place[0]}+{place[1]}")
        self.work.append(window)

    def merge(self, source, target, session):
        """탭을 다른 창에 끌어 넣으면 그 창의 탭이 된다. 비게 된 창은 닫는다."""
        target.held.add(session)
        target.show(session)
        source.release(session)
        style.raise_window(target.root)

    def remove_session(self, machine, number, session):
        tabs = self.tabs_of(machine, number)
        if len(tabs) < 2:
            return  # 마지막 하나는 남긴다
        talk = self.talk_of(machine, number, session)
        if talk:
            talk.stop()
            del self.talks[machine, talk.address, session[0], number, session[1]]
        del tabs[session]
        self.save_tabs(machine, number)
        for window in self.work_of(machine, number):
            if session in window.held:
                window.release(session)

    def add_job(self, machine, name, role):
        """그 PC에 작업 아바타를 하나 더 두고 작업 창을 연다."""
        number = max(config.load_jobs(machine)) + 1
        config.save_job(machine, number, {"name": name, "role": role})
        self.layout = None
        self.open_work(machine, number)

    def remove_job(self, machine, number):
        for key in [k for k in self.talks if k[0] == machine and k[3] == number]:
            self.talks.pop(key).stop()
        for window in self.work_of(machine, number):
            window.close()
        for store in self.panes, self.work_drafts, self.work_modes:
            for key in [k for k in store if k[:2] == (machine, number)]:
                del store[key]
        config.save_job(machine, number, None)
        self.layout = None

    def remove_machine(self, name):
        self.watchers.pop(name).stop()
        del self.trackers[name]
        for key in [k for k in self.talks if k[0] == name]:
            self.talks.pop(key).stop()
        for window in [w for w in self.work if w.machine == name]:
            window.close()
        for key in [k for k in self.panes if k[0] == name]:
            del self.panes[key]
        for id in [id for id in self.windows if id[0] == name]:
            self.windows[id].close()
        for kept in self.sending, self.marks, self.drafts:
            for id in [id for id in kept if id[0] == name]:
                del kept[id]
        self.redraw()

    def nudge(self):
        """창을 깨운다. 다른 스레드에서 불러도 된다.

        다른 프로그램이 이 창을 찍으면(PrintWindow) Tk의 타이머가 사라져 tick이 멈추고, 옛 상태가 그대로 남는다.
        메시지가 하나라도 오면 다시 돈다. 그래서 상태를 읽을 때마다 아무 뜻 없는 메시지(WM_NULL)를 보낸다.
        """
        if sessions.WINDOWS:
            ctypes.windll.user32.PostMessageW(self.handle, 0, 0, 0)

    def px(self, n):
        return round(n * self.unit)

    # ---- 창 자리 ----

    def work_area(self):
        """이 창이 있는 모니터에서 작업 표시줄을 뺀 자리 (왼쪽, 위, 오른쪽, 아래). 없는 자리면 가장 가까운 모니터."""
        if not sessions.WINDOWS:
            return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight() - self.px(40)

        class Monitor(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("work", wintypes.RECT),
                        ("flags", wintypes.DWORD)]
        user32, info = ctypes.WinDLL("user32"), Monitor(size=ctypes.sizeof(Monitor))
        user32.MonitorFromWindow.restype = wintypes.HMONITOR
        found = wintypes.HMONITOR(user32.MonitorFromWindow(wintypes.HWND(int(self.root.wm_frame(), 16)), 2))
        user32.GetMonitorInfoW(found, ctypes.byref(info))
        return info.work.left, info.work.top, info.work.right, info.work.bottom

    def fit(self):
        """내용에 맞게 높이를 바꾼다. 화면보다 커지면 캐릭터 자리만 줄이고 스크롤을 단다."""
        self.root.update_idletasks()
        left, top, right, bottom = self.work_area()
        title = self.root.winfo_rooty() - self.root.winfo_y()
        others = self.root.winfo_reqheight() - self.canvas.winfo_reqheight()
        room = bottom - top - title - self.px(10)
        height = min(self.tall or others + self.cats_h, room)
        shown = max(self.px(60), height - others)
        self.canvas.config(height=shown, scrollregion=(0, 0, 1, max(self.cats_h, shown)))
        if shown < self.cats_h:
            self.scroll.pack(side="right", fill="y", before=self.canvas)
        else:
            self.scroll.pack_forget()
        self.expected, width = others + shown, self.root.winfo_width()
        x = max(left, min(self.root.winfo_x(), right - width))
        y = max(top, min(self.root.winfo_y(), bottom - title - self.expected - self.px(10)))
        self.root.geometry(f"{width}x{self.expected}+{x}+{y}")

    def settle(self):
        """캐릭터 자리가 달라졌을 때. 사용자가 높이를 바꾸는 중이면 되돌리지 않고 remember에 맡긴다."""
        if self.root.winfo_height() == self.expected:
            self.fit()

    def remember(self):
        """창 자리가 바뀌어 한 순간 그대로면 window.json에 적는다."""
        if self.root.state() != "normal":
            return
        height = self.root.winfo_height()
        now = dict(x=self.root.winfo_x(), y=self.root.winfo_y(), width=self.root.winfo_width(),
                   height=self.tall, dot=self.dot)
        if now == self.moved and height != self.expected:  # 사용자가 높이를 바꿨다
            self.tall = now["height"] = height
            self.fit()
        if now == self.moved and now != self.place:
            self.place = now
            try:
                config.save(config.WINDOW, now)
            except OSError:
                pass  # 못 적으면 다음에 켤 때 기본 자리에 뜬다
        self.moved = now

    def wheel(self, event):
        if self.canvas.winfo_height() < self.cats_h:
            self.canvas.yview_scroll(-1 if event.num == 4 or event.delta > 0 else 1, "units")

    def hide(self):
        """[X]: 알림 영역으로 숨기고 계속 돈다. 숨길 곳이 없으면 끝낸다."""
        if not self.toaster.tray:
            self.quit()
            return
        windows = [self.root, *(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))]
        self.hidden = [w for w in windows if w.state() != "withdrawn"]
        for window in self.hidden:
            window.withdraw()

    def unhide(self):
        for window in self.hidden:
            if window.winfo_exists():
                window.deiconify()
        self.hidden = []
        style.raise_window(self.root)

    def watch_tray(self):
        """알림 영역 아이콘에서 온 것을 받는다."""
        while not self.toaster.events.empty():
            if self.toaster.events.get() == "quit":
                self.quit()
                return
            self.unhide()
        self.root.after(150, self.watch_tray)

    def quit(self):
        for talk in self.talks.values():
            talk.stop()  # 시킨 일이 주인 없이 남지 않게
        for watcher in self.watchers.values():
            if watcher.node:
                watcher.node.close()
        self.toaster.close()
        self.root.destroy()

    # ---- 0.6초마다: 새 소식을 받고 그림을 넘긴다 ----

    def tick(self):
        try:
            self.step()
        finally:  # 한 번 틀려도 멈추지 않는다. 멈추면 옛 상태가 그대로 보인다
            self.root.after(TICK, self.tick)

    def step(self):
        changed = False
        while not self.calls.empty():
            self.calls.get()()
        while not self.results.empty():
            machine, found, error = self.results.get()
            if machine not in self.trackers:
                continue  # 막 지운 노드의 늦은 소식
            tracker, before = self.trackers[machine], self.trackers[machine].cats
            if error:
                tracker.fail(error)
            else:
                self.notify(tracker.update(found))
            changed |= tracker.cats != before
        now = time.monotonic()
        for name, watcher in self.watchers.items():
            if now > watcher.due:  # PC가 자다 깼거나 읽는 스레드가 멈췄다. 옛 상태를 보여 주지 않는다
                before = self.trackers[name].cats
                self.trackers[name].fail(sessions.ProbeError("unknown", "소식이 끊겼어요"))
                changed |= self.trackers[name].cats != before
        self.check_sent(now)
        for id, mark in list(self.marks.items()):
            if now > mark[3]:
                del self.marks[id]
                changed = True
        if changed or self.layout is None or self.working != self.working_now():
            self.redraw()
        self.frame ^= 1
        for item, state, role in self.layout:
            self.canvas.itemconfig(item, image=self.image(state, self.frame, role))
        for window in list(self.windows.values()):
            window.refresh()
        self.remember()

    def notify(self, news):
        names = sessions.folder_names(self.cats())
        if news:
            self.canvas.yview_moveto(0)  # 소식이 있는 캐릭터는 맨 앞에 있다
        for s in news:
            self.toaster.show(f"{s.machine} · {names.get((s.machine, s.key), '')}",
                              sessions.LABEL[s.state] + (f" {s.detail}" if s.detail else ""))

    # ---- 글 넣기 ----

    def is_sending(self, id):
        return id in self.sending

    def failed(self, id):
        return id in self.marks and self.marks[id][0] == BAD

    def deliver(self, s, words):
        id = s.machine, s.key
        self.sending[id], before = words, self.trackers[s.machine].worked[s.key]
        self.say(id, PAPER, "넣는 중…", "", 60)
        node = self.watchers[s.machine].node

        def work():  # 일꾼 스레드. tkinter는 화면 스레드에서만 만져야 하므로 결과는 큐로 넘긴다
            try:
                why = sender.send(node, s.pid, words, s.talk)
            except Exception:  # 여기서 스레드가 죽으면 "넣는 중…"에 영영 멈춘다
                why = "no-answer"
            self.calls.put(lambda: self.delivered(id, why, words, before))
        threading.Thread(target=work, daemon=True).start()

    def delivered(self, id, why, words, before):
        if id[0] not in self.watchers:
            return  # 넣는 사이에 지운 노드
        if why:
            self.give_up(id, why, words)
        else:
            self.sending[id] = before, time.monotonic() + SEND_WAIT, words
            self.watchers[id[0]].wake.set()

    def check_sent(self, now):
        """보낸 세션이 정말 일하기 시작했는지 본다. 봤을 때만 "들어갔어요"라고 한다."""
        for id, waiting in list(self.sending.items()):
            if isinstance(waiting, str):
                continue
            before, until, words = waiting
            if self.trackers[id[0]].worked[id[1]] > before:
                del self.sending[id]
                self.say(id, GOOD, "들어갔어요!", "", 6)
                if self.drafts.get(id) == words:  # 보내는 동안 새로 쓰고 창을 닫았으면 그 글은 남긴다
                    del self.drafts[id]
                if id in self.windows:
                    self.windows[id].sent(words)
                    self.windows[id].note.config(text="들어갔어요. 일하기 시작했어요.")
            elif now > until:
                s = self.trackers[id[0]].cats.get(id[1])
                why = "no-answer" if s is None or s.state in ("lost", "unknown") else "no-start"
                self.give_up(id, "codex-queued" if s is not None and s.block.startswith("codex") else why, words)
            else:
                self.watchers[id[0]].wake.set()  # 확인하는 동안만 자주 읽는다

    def give_up(self, id, why, words):
        """못 넣었다. 글은 칸에 남기고 까닭을 알린다."""
        self.sending.pop(id, None)
        short, how = sender.WHY_NOT[why]
        self.say(id, BAD, "못 넣었어요", short, 600)
        if id in self.windows:
            self.windows[id].note.config(text=f"못 넣었어요 — {short}. {how}")
        else:
            newer = self.drafts.get(id, "")
            self.drafts[id] = words if newer in ("", words) else f"{words}\n\n{newer}"
            self.toaster.show(f"{id[0]} · 못 넣었어요", f"{short}. {how}")

    def say(self, id, color, big, small, seconds):
        self.marks[id] = color, big, small, time.monotonic() + seconds
        self.redraw()

    # ---- 그리기 ----

    def cats(self):
        return [s for tracker in self.trackers.values() for s in tracker.cats.values()]

    def image(self, state, frame, role):
        key = state, frame, role
        if key not in self.images:
            self.images[key] = sprites.cut(self.sheet, state, frame, role, self.dot)
        return self.images[key]

    def machine_state(self, machine, working, found):
        """PC의 첫 캐릭터가 보일 (상태, 작은 말). 급한 것이 이긴다: 답 대기 > 완료 > 오류 > 일 중 > 끊김."""
        started = {id for talk in self.talks.values() for id in talk.started if id}  # 작업 창이 만든 것은 뺀다
        ours = [s for s in found if s.machine == machine and s.talk.removeprefix(codex.MARK) not in started
                and s.key.rpartition(":")[2] not in started]
        order = "waiting", "done", "stopped", "busy", "lost", "unknown"
        best = min((s for s in ours if s.state in order), key=lambda s: order.index(s.state), default=None)
        if not best or order.index(working if working in order else "unknown") < order.index(best.state):
            return working, ""
        name = self.names.get((machine, best.key), "") if best.key else ""
        return best.state, " · ".join(part for part in (name, best.detail) if part)

    def redraw(self):
        """캐릭터 목록이 바뀌었을 때만 부른다. 평소에는 그림만 바꾼다."""
        cats, c = sessions.in_order(self.cats()), self.canvas
        # PC마다 늘 캐릭터 하나가 맨 앞에 있다(내 PC가 처음). 누르면 작업 창
        before, self.working = self.working, self.working_now()
        self.jobs = {(name, number): job for name in self.watchers for number, job in config.load_jobs(name).items()}
        for (name, number), state in self.working.items():
            if state == "waiting" and before.get((name, number)) != "waiting":
                who = self.jobs.get((name, number), {}).get("name", "")
                self.toaster.show(f"{name} · {who}" if who else f"{name} 작업", "허락을 기다려요")
        self.names = sessions.folder_names(cats)  # 세션들의 이름. 아바타의 이름은 아래에서 더한다
        # 캐릭터는 아바타를 만든 만큼만. 터미널·앱 세션의 상태는 그 PC의 첫 캐릭터가 대신 보여 준다
        mine = []
        for name, number in self.jobs:
            state, detail = self.working.get((name, number), "idle"), ""
            if number == 1:
                state, detail = self.machine_state(name, state, cats)
            mine.append(sessions.Session(name, f"{PC}{number}", state, detail=detail))
        for card, id in zip(mine, self.jobs):
            self.names[card.machine, card.key] = self.jobs[id].get("name") or (f"작업 {id[1]}" if id[1] > 1 else "")
        total = [s.state for s in cats if s.key] + [s for s in self.working.values() if s == "waiting"]
        cats = mine
        c.delete("all")
        self.layout = []
        columns = max(1, c.winfo_width() // self.cell_w)
        y = 0
        for start in range(0, len(cats), columns):  # 한 줄씩. 이름이 긴 캐릭터가 있으면 그 줄만 높아진다
            row = range(start, min(start + columns, len(cats)))
            for i in row:
                self.draw_cat(cats[i], f"cat{i}", (i - start) * self.cell_w + self.cell_w // 2)
            up = min(c.bbox(f"cat{i}")[1] for i in row)
            down = max(c.bbox(f"cat{i}")[3] for i in row)
            for i in row:
                c.move(f"cat{i}", 0, y - up + self.px(4))
            y += down - up + self.px(12)
        if max(y, self.px(140)) != self.cats_h:
            self.cats_h = max(y, self.px(140))
            self.root.after_idle(self.settle)
        count = {state: total.count(state) for state in sessions.ORDER}
        self.summary.config(text=f"답변 대기 {count['waiting']} · 완료 {count['done']} · 일 중 {count['busy']}")

    def draw_cat(self, s, tag, x):
        """캐릭터 하나를 그림의 위쪽이 0이 되게 그린다. 말은 그 위로, 이름은 그 아래로 자란다."""
        id = s.machine, s.key

        def write(y, text, color, size=9, anchor="n", tags=()):
            return self.canvas.create_text(x, y, text=text, fill=color, font=(FONT, size), anchor=anchor,
                                           justify="center", width=self.cell_w - self.px(8), tags=(tag, *tags))
        paint, big = BUBBLE.get(s.state), sessions.LABEL[s.state]
        shown = (*BUBBLE, "idle", "unknown", "lost") if s.key.startswith(PC) else (*BUBBLE, "idle", "unknown")
        small = s.detail if s.state in shown else ""  # 끊긴 까닭은 누르면 보인다
        if s.key.startswith(PC):
            big = "시켜 주세요" if s.state == "idle" else sessions.LABEL[s.state]
        if s.key == f"{PC}1":
            id = next((key for key in self.marks if key[0] == s.machine), id)
        if id in self.marks:
            paint, big, small, _ = self.marks[id]
        y, color = -self.px(9), INK if paint else FAINT
        if small:
            y = self.canvas.bbox(write(y, small, color, 7, "s", ("say",)))[1]
        write(y, big, color, 9, "s", ("say",))
        if paint:
            self.bubble(paint, tag)
        self.canvas.dtag("say")

        role = sprites.role_for(s.machine, s.cwd)
        if s.key.startswith(PC) and s.key != f"{PC}1":  # 같은 PC의 아바타끼리 옷이 다르게
            number = int(s.key[len(PC):])
            roles = list(sprites.ROLES)
            role = roles[(roles.index(sprites.role_for(s.machine, "")) + number - 1) % len(roles)]
        if s.key.startswith(PC):  # 골라 둔 모습이 있으면 그것
            chosen = self.jobs.get((s.machine, int(s.key[len(PC):])), {}).get("role")
            role = chosen if chosen in sprites.ROLES else role
        item = self.canvas.create_image(x, 0, anchor="n", image=self.image(s.state, 0, role), tags=tag)
        self.layout.append((item, s.state, role))
        y = sprites.HEIGHT * self.dot + self.px(1)
        why = sender.why_not(s)
        can = f"✕ {sender.WHY_NOT[why][0]}" if why else "✎ 글 넣기"
        if s.key.startswith(PC):
            can = "✎ 작업 시키기"
        for text, color, size in (s.machine, FAINT, 9), (self.names[id], INK, 9), (can, FAINT, 7):
            if text:
                y = self.canvas.bbox(write(y, text, color, size))[3]
        self.canvas.tag_bind(tag, "<Button-1>", lambda _: self.open(s))

    def bubble(self, color, tag):
        """"say" 꼬리표가 붙은 글을 둘러싸는 말풍선."""
        x1, y1, x2, y2 = self.canvas.bbox("say")
        p, mid = self.px(4), (x1 + x2) // 2
        box = self.canvas.create_polygon(
            x1 - p, y1, x2 + p, y1, x2 + p, y2, mid + p, y2, mid, y2 + p, mid - p, y2, x1 - p, y2,
            fill=color, outline=INK, tags=tag)
        self.canvas.tag_lower(box, "say")

    # ---- 캐릭터를 누르면 ----

    def terminals(self, machine):
        """그 PC에서 켜 둔 터미널·앱 세션들. 쉬는 것은 화면에 캐릭터가 없어서 작업 창에서 연다."""
        tracker = self.trackers.get(machine)
        return [s for s in tracker.cats.values() if s.key] if tracker else []

    def open(self, s):
        """그 세션의 창을 연다. 이미 열려 있으면 앞으로 가져와 다시 읽는다."""
        if s.key.startswith(PC):
            self.open_work(s.machine, int(s.key[len(PC):]))
            return
        id = s.machine, s.key
        if self.failed(id):
            del self.marks[id]
        if id in self.windows:
            style.raise_window(self.windows[id].root)
            self.windows[id].load()
        else:
            # key가 ""인 캐릭터는 세션이 아니라 "못 읽었다"는 자리다. 답 칸 대신 연결 단추를 보여 준다
            self.windows[id] = (CatWindow if s.key else NodeWindow)(self, s)
        self.redraw()

    def seen(self, id):
        self.trackers[id[0]].seen(id[1])
        self.redraw()


class NodeForm:
    """노드 더하기와 목록. 접속이 되는 것을 확인한 뒤에만 config.json에 적는다. 비밀번호는 묻지 않는다."""

    def __init__(self, app):
        self.app = app
        self.root = tk.Toplevel(app.root, bg=PAPER, padx=10, pady=8)
        self.root.title("노드")
        left, top, _, _ = app.work_area()
        x, y = max(left, app.root.winfo_x() - app.px(320)), max(top, app.root.winfo_y())
        self.root.geometry(f"+{x}+{y}")
        tk.Label(self.root, text="노드 주소 (사용자이름@192.168.0.10)", bg=PAPER, fg=INK, font=(FONT, 9),
                 anchor="w").pack(fill="x")
        self.field = tk.Entry(self.root, font=(FONT, 10), width=30)
        self.field.pack(fill="x", pady=(0, 6))
        self.field.bind("<Return>", lambda _: self.start())
        try:
            nodes = config.load().get("vms", [])
        except config.ConfigError:
            nodes = []
        taken = {node["ssh"] for node in nodes}
        known = [name for name in connect.ssh_hosts() if name not in taken and config.ADDRESS.fullmatch(name)][:4]
        if known:  # ~/.ssh/config에 적어 둔 컴퓨터는 누르면 채워진다
            picks = tk.Frame(self.root, bg=PAPER)
            picks.pack(fill="x", pady=(0, 6))
            for name in known:
                style.button(picks, name, lambda name=name: self.pick(name), size=8).pack(side="left", padx=(0, 4))
        self.button = style.button(self.root, "연결", self.start, primary=True)
        self.button.pack(anchor="w")
        self.note = style.Note(self.root, bg=PAPER, fg=INK, font=(FONT, 9), anchor="w", justify="left",
                             wraplength=app.px(290))
        self.note.pack(fill="x")
        self.field.focus_set()
        self.root.bind("<Escape>", lambda _: self.root.destroy())
        style.front(self.root)
        self.field.focus_set()
        guide = tk.Frame(self.root, bg=PAPER)
        guide.pack(fill="x", pady=(4, 0))
        tk.Label(guide, text="노드에서 SSH 여는 법:", bg=PAPER, fg=INK, font=(FONT, 9)).pack(side="left")
        for text, system in ("리눅스", "linux"), ("Windows", "windows"):
            style.button(guide, text, lambda system=system: self.app.show_help("노드 준비", system), size=8).pack(side="left",
                                                                                                 padx=(4, 0))
        self.list = tk.Frame(self.root, bg=PAPER)
        self.list.pack(fill="x", pady=(4, 0))
        self.show_nodes()

    def show_nodes(self):
        """더해 둔 노드들. [설정]으로 고치거나 지운다."""
        for old in self.list.winfo_children():
            old.destroy()
        try:
            nodes = config.load().get("vms", [])
        except config.ConfigError:
            return
        row = tk.Frame(self.list, bg=PAPER)  # 이 PC는 늘 첫 줄에, 설정 없이 연결돼 있다
        row.pack(fill="x", pady=1)
        style.button(row, "설정", lambda: NodeSettings(self, None), size=8).pack(side="right")
        style.button(row, "작업", lambda: self.app.open_work(self.app.local), primary=True, size=8).pack(side="right",
                                                                                                   padx=4)
        tools = "  ".join(f"{name} {'✓' if connect.found(tool) else '✗'}" for tool, name in
                          (("claude", "Claude"), ("codex", "Codex")))
        tk.Label(row, text=f"{self.app.local}  자동 연결 · {tools}", bg=PAPER, fg=INK, font=(FONT, 8),
                 anchor="w").pack(side="left")
        for node in nodes:
            row = tk.Frame(self.list, bg=PAPER)
            row.pack(fill="x", pady=1)
            style.button(row, "설정", lambda node=node: NodeSettings(self, node), size=8).pack(side="right")
            style.button(row, "작업", lambda name=node["name"]: self.app.open_work(name), primary=True,
                         size=8).pack(side="right", padx=4)
            tk.Label(row, text=f"{node['name']}  {node['ssh']}", bg=PAPER, fg=FAINT, font=(FONT, 8),
                     anchor="w").pack(side="left")

    def pick(self, name):
        self.field.delete(0, "end")
        self.field.insert(0, name)
        self.start()

    def start(self):
        if str(self.button["state"]) == "disabled":
            return
        address = self.field.get().strip()
        if not config.ADDRESS.fullmatch(address) or address.endswith("."):
            self.note.config(text="주소는 사용자이름@192.168.0.10 모양이어야 해요.")
            return
        name = self.free_name(address)
        self.button.config(state="disabled")
        self.note.config(text="접속해 보는 중…")
        threading.Thread(target=self.try_node, args=(name, address), daemon=True).start()

    def free_name(self, address):
        """주소의 컴퓨터 부분을 이름으로 쓴다. 겹치면 번호를 붙인다."""
        host = address.rpartition("@")[2][:30]
        name, number = host, 2
        while name in self.app.watchers:
            name, number = f"{host} {number}", number + 1
        return name

    def try_node(self, name, address, until=0.0):
        """접속해 본다. until은 열쇠를 넣는 터미널을 기다리는 중일 때의 마감 시각."""
        try:
            import remote
            node = remote.Node(name, address)
            try:
                node.ask()
                reached, why = True, ""
            except sessions.ProbeError as error:  # "unknown"은 접속은 됐는데 claude가 없는 것이다
                reached, why = error.state != "lost", error.detail
            node.close()
        except ImportError:
            reached, why = False, "asyncssh를 깔아야 해요 (INSTALL.md)"
            until = -1.0
        self.app.calls.put(lambda: self.finish(name, address, reached, why, until))

    def finish(self, name, address, reached, why, until=0.0):
        if not self.root.winfo_exists():
            return  # 창을 닫았으면 그만둔다
        if not reached and until == 0.0:  # 처음 실패: 터미널을 열어 열쇠를 넣게 한다
            try:
                realwindow.open_setup(address)
                self.note.config(text="터미널 창에서 yes와 비밀번호를 치세요. 끝나면 알아서 더해요.")
                until = time.monotonic() + SETUP_WAIT
            except OSError:
                until = -1.0
        if not reached and time.monotonic() < until:
            self.root.after(3000, lambda: threading.Thread(target=self.try_node, args=(name, address, until),
                                                           daemon=True).start())
            return
        self.button.config(state="normal")
        if reached:
            try:
                config.add_node(name, address)
            except (config.ConfigError, OSError) as error:
                self.note.config(text=f"config.json에 적지 못했어요: {error}")
                return
            self.app.add_machine(name, address)
            self.show_nodes()
            self.note.config(text=f"{name}을(를) 더했어요." + (f" 다만 {why}. 캐릭터를 눌러 설치하세요." if why else ""))
        else:
            self.note.config(text=f"더하지 않았어요 — {why}. 노드에 SSH가 켜져 있는지 아래에서 확인하고 [연결]을 다시 누르세요.")


class NodeSettings:
    """노드 하나의 이름, 주소, 작업 폴더. 지우기와 그 폴더에서 claude 켜기. node가 None이면 이 PC다."""

    def __init__(self, form, node):
        self.form, self.app, self.local = form, form.app, node is None
        if self.local:
            self.auto = self.app.auto_folder()
            node = {"name": self.app.local, "folder": self.app.local_folder()}
        self.old = node
        self.root = tk.Toplevel(form.root, bg=PAPER, padx=10, pady=8)
        self.root.title(f"{node['name']} 설정")
        self.root.geometry(f"+{form.root.winfo_x()}+{form.root.winfo_y()}")  # 노드 창 위에
        self.fields = {}
        where = "작업 폴더 (자동으로 채워져 있어요)" if self.local else "작업 폴더 (비우면 ~)"
        for key, label in ("name", "이름"), ("ssh", "주소"), ("folder", where):
            if self.local and key == "ssh":
                continue
            tk.Label(self.root, text=label, bg=PAPER, fg=INK, font=(FONT, 9), anchor="w").pack(fill="x")
            field = self.fields[key] = tk.Entry(self.root, font=(FONT, 10), width=30)
            field.insert(0, node.get(key, "") or (self.auto if self.local and key == "folder" else ""))
            field.pack(fill="x", pady=(0, 4))
            field.bind("<Return>", lambda _: self.save())
            if self.local and key == "folder":  # 칸 옆에 둔다. 따로 줄을 쓰지 않는다
                line = tk.Frame(self.root, bg=PAPER)
                line.pack(fill="x", pady=(0, 4), before=field)
                style.button(line, "찾기", self.browse, size=8).pack(side="right", padx=(4, 0))
                field.pack_forget()
                field.pack(in_=line, fill="x", expand=True)
                field.lift()
        if self.local:
            mine = connect.my_address()
            line = tk.Frame(self.root, bg=PAPER)
            line.pack(fill="x", pady=(0, 4))
            tk.Label(line, text=f"이 PC의 주소: {mine or '네트워크에 연결돼 있지 않아요'}", bg=PAPER, fg=FAINT,
                     font=(FONT, 8), anchor="w").pack(side="left")
            if mine:
                style.button(line, "복사", lambda: self.copy(mine), size=8).pack(side="right")
        row = tk.Frame(self.root, bg=PAPER)
        row.pack(fill="x")
        for text, command in (("저장", self.save), ("Claude 연결", lambda: self.open_tool("claude")),
                              ("Codex 연결", lambda: self.open_tool("codex"))):
            style.button(row, text, command, primary=text == "저장").pack(side="left", padx=(0, 4))
        if not self.local:
            style.button(row, "삭제", self.delete).pack(side="right")
        self.note = style.Note(self.root, bg=PAPER, fg=INK, font=(FONT, 9), anchor="w", justify="left",
                             wraplength=self.app.px(290))
        self.note.pack(fill="x")
        self.root.bind("<Escape>", lambda _: self.root.destroy())
        style.front(self.root)

    def copy(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.note.config(text="주소를 복사했어요.")

    def browse(self):
        chosen = filedialog.askdirectory(parent=self.root, initialdir=self.fields["folder"].get() or self.auto)
        if chosen:
            self.fields["folder"].delete(0, "end")
            self.fields["folder"].insert(0, os.path.normpath(chosen))

    def typed(self):
        """칸의 값. 자동으로 채운 폴더를 그대로 두었으면 저장하지 않는다. 그래야 다음에도 자동이다."""
        found = {key: field.get().strip() for key, field in self.fields.items()}
        if self.local and found["folder"] == self.auto and not self.old.get("folder"):
            found["folder"] = ""
        return found

    def save(self):
        """config.json에 적고, 이름이나 주소가 바뀌었으면 다시 연결한다. 성공하면 True."""
        new, old = self.typed(), self.old
        try:
            if self.local:
                config.update_local(new)
            else:
                config.update_node(old["name"], new)
        except (config.ConfigError, OSError) as error:
            self.note.config(text=str(error))
            return False
        if (new["name"], new.get("ssh")) != (old["name"], old.get("ssh")):
            every = self.app.watchers[old["name"]].every
            self.app.remove_machine(old["name"])
            self.app.add_machine(new["name"], new.get("ssh"), every)
            if self.local:
                self.app.local = new["name"]
        self.old = dict(old, **new)
        self.root.title(f"{new['name']} 설정")
        self.form.show_nodes()
        self.note.config(text="저장했어요.")
        return True

    def open_tool(self, tool):
        if not self.save():
            return
        if self.local:
            self.app.connect(tool, self.fields["folder"].get().strip())
            return
        try:
            realwindow.open_node(self.old["ssh"], self.old["folder"], tool)
            self.note.config(text="새 터미널에서 열고 있어요.")
        except OSError:
            self.note.config(text="ssh나 터미널을 찾지 못해 열 수 없어요.")

    def delete(self):
        if not messagebox.askyesno("dot-crew", f"{self.old['name']} 노드를 목록에서 지울까요?", parent=self.root):
            return
        try:
            config.update_node(self.old["name"], None)
        except (config.ConfigError, OSError) as error:
            self.note.config(text=str(error))
            return
        self.app.remove_machine(self.old["name"])
        self.form.show_nodes()
        self.root.destroy()


def main():
    if sessions.WINDOWS:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)  # 캐릭터가 흐려지지 않게
    try:
        settings = config.load()
    except config.ConfigError as error:
        messagebox.showerror("dot-crew", f"config.json이 이상해서 켜지 못했어요.\n{error}")
        return
    if toast.show_running():  # 알림 영역에 숨어 있으면 그것을 보여 주고 끝낸다
        return
    App(settings, config.load_window()).root.mainloop()


if __name__ == "__main__":
    main()
