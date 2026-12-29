"""작업 창: PC 하나에 Claude 칸과 Codex 칸. 지시를 쓰면 그 PC에서 하고 답이 여기 나온다."""
import tkinter as tk
from tkinter import messagebox, simpledialog

import config
import connect
import realwindow
import style
import tasks
from style import ACCENT, CARD, CODE, FAINT, FONT, INK, PAPER

LOOK = {"me": ("나", "me"), "answer": ("", "answer"), "tool": ("  · ", "tool"), "error": ("! ", "error"),
        "info": ("— ", "info")}


class WorkWindow:
    def __init__(self, app, machine, number=1):
        self.app, self.machine, self.number = app, machine, number
        self.job = config.load_jobs(machine).get(number, {})
        self.address = app.watchers[machine].address
        self.tool, self.shown, self.round, self.confirmed = "claude", 0, 0, set()
        self.drafts, self.modes = {}, {tool: tasks.DEFAULT_MODE for tool in tasks.MODES}
        self.root = tk.Toplevel(app.root, bg=PAPER, padx=8, pady=6)
        self.title()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind("<Escape>", lambda _: self.close())

        top = self.row()
        self.tabs = {}
        for tool in tasks.MODES:
            made = self.tabs[tool] = style.button(top, tool.capitalize(), lambda tool=tool: self.show(tool))
            made.pack(side="left", padx=(0, 2))
        style.button(top, "새 대화", self.clear, size=8).pack(side="right")
        if number > 1:
            style.button(top, "삭제", self.remove, size=8).pack(side="right", padx=4)
        style.button(top, "이름", self.rename, size=8).pack(side="right", padx=(4, 0) if number == 1 else 0)
        style.button(top, "+ 아바타", self.add, size=8).pack(side="right", padx=4)

        line = self.row()
        tk.Label(line, text="폴더", bg=PAPER, fg=INK, font=(FONT, 9)).pack(side="left")
        self.mode = tk.StringVar(value=tasks.DEFAULT_MODE)
        menu = tk.OptionMenu(line, self.mode, *tasks.MODES["claude"], command=self.pick_mode)
        menu.config(bg=CODE, fg=INK, font=(FONT, 8), relief="flat", highlightthickness=0, activebackground=ACCENT)
        menu.pack(side="right")
        tk.Label(line, text="권한", bg=PAPER, fg=INK, font=(FONT, 9)).pack(side="right", padx=(6, 2))
        self.folder = tk.Entry(line, font=(FONT, 9))
        self.folder.pack(side="left", fill="x", expand=True, padx=(4, 0))
        self.folder.insert(0, self.first_folder())
        self.about = tk.Label(self.root, bg=PAPER, fg=FAINT, font=(FONT, 8), anchor="w")
        self.about.pack(fill="x")

        bottom = self.row(side="bottom")
        self.send_button = style.button(bottom, "보내기 (Ctrl+Enter)", self.send, primary=True)
        self.send_button.pack(side="left")
        self.stop_button = style.button(bottom, "중지", self.stop)
        self.stop_button.pack(side="left", padx=4)
        self.setup_button = style.button(bottom, "설치·로그인 (터미널)", self.setup)
        self.state = tk.Label(bottom, bg=PAPER, fg=FAINT, font=(FONT, 8))
        self.state.pack(side="right")
        self.input = tk.Text(self.root, height=4, width=10, font=(FONT, 10), wrap="word", undo=True)
        self.input.pack(side="bottom", fill="x", pady=(4, 0))
        self.input.bind("<Control-Return>", lambda _: self.send() or "break")

        # 허락을 물을 때만 보인다
        self.asking = tk.Frame(self.root, bg=ACCENT, padx=8, pady=6)
        self.question = tk.Label(self.asking, bg=ACCENT, fg=INK, font=(FONT, 9), anchor="w", justify="left")
        self.question.pack(fill="x")
        for text, yes in ("허락", True), ("거절", False):
            style.button(self.asking, text, lambda yes=yes: self.answer(yes), size=9).pack(side="left", padx=(0, 6))
        self.asked = None

        box = self.box = tk.Frame(self.root, bg=PAPER)
        box.pack(fill="both", expand=True)
        scroll = tk.Scrollbar(box)
        scroll.pack(side="right", fill="y")
        self.view = tk.Text(box, width=10, height=6, font=(FONT, 10), bg=CARD, fg=INK, wrap="word", relief="flat",
                            padx=8, pady=6, yscrollcommand=scroll.set, state="disabled")
        self.view.pack(side="left", fill="both", expand=True)
        scroll.config(command=self.view.yview)
        self.view.tag_config("me", background=CODE, spacing1=8, spacing3=4)
        self.view.tag_config("tool", foreground=FAINT, font=(FONT, 8))
        self.view.tag_config("info", foreground=FAINT, font=(FONT, 8), spacing3=6)
        self.view.tag_config("error", foreground="#a33a2a")

        px = app.px
        width, height = px(520), px(600)
        left, top_, right, bottom_ = app.work_area()
        x = max(left, min(app.root.winfo_x() - width - px(12), right - width))
        y = max(top_, min(app.root.winfo_y(), bottom_ - height - px(40)))
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(px(380), px(360))
        busy = [t for t in tasks.MODES if (m := app.talks.get((machine, self.address, t, number))) and (m.asks or m.running)]
        self.show(busy[0] if busy else "claude")
        style.front(self.root)
        self.input.focus_set()
        self.tick()

    def title(self):
        name = self.job.get("name") or (f"작업 {self.number}" if self.number > 1 else "작업")
        self.root.title(f"{self.machine} · {name}")

    def ask_name(self, question, start=""):
        name = simpledialog.askstring("dot-crew", question, initialvalue=start, parent=self.root)
        return None if name is None else name.strip()[:20]

    def add(self):
        name = self.ask_name("새 아바타의 이름 (예: 웹, 테스트)", f"작업 {max(config.load_jobs(self.machine)) + 1}")
        if name is not None:
            self.save(lambda: self.app.add_job(self.machine, name))

    def rename(self):
        name = self.ask_name("이 아바타의 이름", self.job.get("name", ""))
        if name is not None and self.save(lambda: config.save_job(self.machine, self.number, {"name": name})):
            self.job["name"] = name
            self.title()
            self.app.layout = None

    def remove(self):
        if messagebox.askyesno("dot-crew", "이 아바타를 지울까요? 대화도 사라지고, 하던 일은 멈춰요.", parent=self.root):
            self.save(lambda: self.app.remove_job(self.machine, self.number))

    def save(self, write):
        """config.json에 적는다. 못 적으면 알린다."""
        try:
            write()
            return True
        except (config.ConfigError, OSError) as error:
            messagebox.showerror("dot-crew", str(error), parent=self.root)
            return False

    def row(self, side="top"):
        made = tk.Frame(self.root, bg=PAPER)
        made.pack(fill="x", side=side, pady=2)
        return made

    def first_folder(self):
        if self.job.get("folder"):
            return self.job["folder"]
        if not self.address:
            return self.app.local_folder() or self.app.auto_folder()
        try:
            nodes = config.load().get("vms", [])
        except config.ConfigError:
            nodes = []
        return next((vm.get("folder", "") for vm in nodes if vm["name"] == self.machine), "") or "~"

    @property
    def talk(self):
        key = self.machine, self.address, self.tool, self.number
        if key not in self.app.talks:
            self.app.talks[key] = tasks.Talk(self.tool, self.address)
        return self.app.talks[key]

    def show(self, tool):
        self.drafts[self.tool] = self.input.get("1.0", "end-1c")
        self.tool = tool
        for name, button in self.tabs.items():
            button.config(bg=ACCENT if name == tool else CODE)
        self.input.delete("1.0", "end")
        self.input.insert("1.0", self.drafts.get(tool, ""))
        self.mode.set(self.modes[tool])
        self.about.config(text=tasks.MODES[tool][self.mode.get()][1])
        self.redraw()

    def pick_mode(self, mode):
        if mode == "명령까지" and self.tool not in self.confirmed:
            if not messagebox.askyesno(
                    "dot-crew", f"{self.machine}에서 {self.tool.capitalize()}가 묻지 않고 명령을 실행해요.\n"
                                f"{tasks.MODES[self.tool][mode][1]}\n이 창에서 그렇게 할까요?", parent=self.root):
                mode = self.modes[self.tool]
                self.mode.set(mode)
            else:
                self.confirmed.add(self.tool)
        self.modes[self.tool] = mode
        self.about.config(text=tasks.MODES[self.tool][mode][1])

    def redraw(self):
        self.view.config(state="normal")
        self.view.delete("1.0", "end")
        if not self.talk.lines:
            self.view.insert("end", f"{self.machine}의 {self.tool.capitalize()}에게 시킬 일을 아래에 쓰세요.\n", "info")
        self.view.config(state="disabled")
        self.shown, self.round = 0, self.talk.round
        self.update()

    def update(self):
        talk = self.talk
        if talk.round != self.round:
            self.redraw()
            return
        new = talk.lines[self.shown:]
        if new:
            self.view.config(state="normal")
            if not self.shown:
                self.view.delete("1.0", "end")
            for kind, text in new:
                mark, tag = LOOK[kind]
                self.view.insert("end", (f"{mark}  " if kind == "me" else mark) + text + "\n", tag)
            self.view.config(state="disabled")
            self.view.see("end")
            self.shown += len(new)
        self.send_button.config(state="disabled" if talk.running else "normal")
        self.stop_button.config(state="normal" if talk.running else "disabled")
        ask = talk.asks[0] if talk.asks else None
        if ask is not self.asked:
            self.asked = ask
            if ask:
                text = ask[0] if len(ask[0]) < 600 else ask[0][:600] + " …"
                self.question.config(text=f"{self.tool.capitalize()}가 허락을 기다려요:\n{text}",
                                     wraplength=max(self.app.px(340), self.root.winfo_width() - self.app.px(40)))
                self.asking.pack(side="bottom", fill="x", pady=(4, 0), before=self.box)
            else:
                self.asking.pack_forget()
        self.state.config(text="허락을 기다려요" if ask else "일하는 중…" if talk.running else "")
        failed = not talk.running and bool(talk.lines) and talk.lines[-1][0] == "error"
        if failed and not self.setup_button.winfo_manager():
            self.setup_button.pack(side="left")
        elif not failed and self.setup_button.winfo_manager():
            self.setup_button.pack_forget()

    def tick(self):
        if self.root.winfo_exists():
            self.update()
            self.root.after(200, self.tick)

    def send(self):
        if self.talk.send(self.input.get("1.0", "end-1c"), self.folder.get(), self.mode.get()):
            self.input.delete("1.0", "end")
            self.update()
            folder = self.folder.get().strip()
            if folder != self.job.get("folder"):  # 아바타마다 폴더를 기억한다
                self.job["folder"] = folder
                self.save(lambda: config.save_job(self.machine, self.number, {"folder": folder}))

    def answer(self, yes):
        self.talk.answer(yes)
        self.update()

    def stop(self):
        self.talk.stop()

    def clear(self):
        if not self.talk.running:
            self.talk.clear()
            self.redraw()

    def setup(self):
        """설치와 로그인은 화면에서 직접 해야 해서 터미널을 연다."""
        if not self.address:
            self.app.connect(self.tool, self.folder.get().strip())
            return
        try:
            realwindow.open_node(self.address, self.folder.get(), self.tool)
        except OSError:
            messagebox.showerror("dot-crew", "ssh나 터미널을 찾지 못해 열 수 없어요.", parent=self.root)

    def close(self):
        self.app.work.pop((self.machine, self.number), None)
        self.root.destroy()
