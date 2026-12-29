"""작업 창: 아바타의 세션(Claude, Codex) 하나를 보여 준다. 지시를 쓰면 그 PC에서 하고 답이 여기 나온다.

한 아바타에 세션을 여러 개 두고 탭으로 오간다. 탭은 끌어서 자리를 바꾸고, 창 밖으로 끌어내면 따로 뜬다.
"""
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
    def __init__(self, app, machine, number, session):
        self.app, self.machine, self.number = app, machine, number
        self.job = config.load_jobs(machine).get(number, {})
        self.address = app.watchers[machine].address
        self.session, self.shown, self.round, self.confirmed = session, 0, 0, set()
        self.drafts, self.modes = {}, {}
        self.tab_widgets, self.dragged = {}, None
        self.root = tk.Toplevel(app.root, bg=PAPER, padx=8, pady=6)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind("<Escape>", lambda _: self.close())

        top = self.row()  # 아바타(작업)에 관한 것
        style.button(top, "+ 아바타", self.add, size=8).pack(side="right")
        if number > 1:
            style.button(top, "삭제", self.remove, size=8).pack(side="right", padx=4)
        style.button(top, "이름", self.rename, size=8).pack(side="right", padx=(0, 4) if number == 1 else 0)
        for tool in tasks.MODES:
            style.button(top, f"+ {tool.capitalize()}", lambda tool=tool: self.add_tab(tool),
                         size=8).pack(side="left", padx=(0, 4))
        self.tabs = self.row()  # 이 작업의 세션들
        line2 = self.row()
        style.button(line2, "새 대화", self.clear, size=8).pack(side="left")
        tk.Label(line2, text="탭: 두 번 누르면 이름 바꾸기 · 끌면 자리 바꾸기, 창 밖으로 끌면 따로 뜨기", bg=PAPER, fg=FAINT,
                 font=(FONT, 7)).pack(side="right")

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
        self.send_button.pack(side="right")
        self.stop_button = style.button(bottom, "중지", self.stop)
        self.stop_button.pack(side="right", padx=4)
        self.setup_button = style.button(bottom, "설치·로그인 (터미널)", self.setup)
        self.state = tk.Label(bottom, bg=PAPER, fg=FAINT, font=(FONT, 8))
        self.state.pack(side="right", padx=4)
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
        others = len(app.work)  # 열린 작업 창 왼쪽에 차례로. 자리가 모자라면 조금씩 비껴 놓는다
        x = app.root.winfo_x() - (width + px(12)) * (others + 1)
        x = max(left, min(x, right - width)) + (px(28) * others if x < left else 0)
        y = max(top_, min(app.root.winfo_y(), bottom_ - height - px(40)))
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(px(380), px(360))
        self.show(session)
        style.front(self.root)
        self.input.focus_set()
        self.tick()

    def title(self):
        name = self.job.get("name") or (f"작업 {self.number}" if self.number > 1 else "작업")
        self.root.title(f"{self.machine} · {name} · {self.label(self.session)}")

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
    def tool(self):
        return self.session[0]

    @property
    def talk(self):
        key = self.machine, self.address, self.tool, self.number, self.session[1]
        if key not in self.app.talks:
            self.app.talks[key] = tasks.Talk(self.tool, self.address)
        return self.app.talks[key]

    def label(self, session):
        return f"{self.app.tabs_of(self.machine, self.number)[session]} · {session[0].capitalize()}"

    def draw_tabs(self):
        """세션 탭들. 허락을 기다리면 "!", 일하는 중이면 "…"를 붙인다.

        탭 목록이 바뀔 때만 새로 만든다. 누를 때마다 새로 만들면 두 번 누르기와 끌기가 끊긴다.
        """
        if self.dragged:
            return
        sessions_ = self.app.sessions_of(self.machine, self.number)
        key = tuple(sessions_)
        if key != tuple(self.tab_widgets):
            for old in self.tabs.winfo_children():
                old.destroy()
            self.tab_widgets = {s: self.make_tab(s, i, len(sessions_) > 1) for i, s in enumerate(sessions_)}
        for session, (frame, name, cross) in self.tab_widgets.items():
            talk = self.app.talk_of(self.machine, self.number, session)
            mark = " !" if talk and talk.asks else " …" if talk and talk.running else ""
            color = ACCENT if session == self.session else CODE
            text = self.label(session) + mark
            if (name.cget("text"), name.cget("bg")) != (text, color):
                name.config(text=text, bg=color)
                for part in frame, cross:
                    if part:
                        part.config(bg=color)

    def make_tab(self, session, at, closable):
        frame = tk.Frame(self.tabs, bg=CODE, cursor="hand2")
        frame.grid(row=at // 4, column=at % 4, padx=(0, 2), pady=1, sticky="we")
        name = tk.Label(frame, bg=CODE, fg=INK, font=(FONT, 8), padx=5, pady=3)
        name.pack(side="left")
        name.bind("<ButtonPress-1>", lambda e: self.press(session, e))
        name.bind("<B1-Motion>", self.drag)
        name.bind("<ButtonRelease-1>", self.drop_tab)
        name.bind("<Double-Button-1>", lambda _: self.rename_tab(session))
        cross = None
        if closable:
            cross = tk.Label(frame, text="×", bg=CODE, fg=FAINT, font=(FONT, 10), padx=4)
            cross.pack(side="right")
            cross.bind("<Button-1>", lambda _: self.close_tab(session))
        return frame, name, cross

    def press(self, session, event):
        self.pick(session)
        self.dragged = session, event.x_root, event.y_root, False

    def drag(self, event):
        if not self.dragged:
            return
        session, x, y, moved = self.dragged
        if moved or abs(event.x_root - x) + abs(event.y_root - y) > self.app.px(8):
            self.dragged = session, x, y, True
            self.tabs.config(cursor="fleur")

    def drop_tab(self, event):
        if not self.dragged:
            return
        session, _, _, moved = self.dragged
        self.dragged = None
        self.tabs.config(cursor="")
        if moved:
            self.put(session, event.x_root, event.y_root)

    def put(self, session, x, y):
        """끌던 탭을 (x, y)에 놓았다. 다른 탭 위면 자리를 바꾸고, 창 밖이면 따로 띄운다."""
        for other, (frame, _, _) in self.tab_widgets.items():
            left, top = frame.winfo_rootx(), frame.winfo_rooty()
            if left <= x < left + frame.winfo_width() and top <= y < top + frame.winfo_height():
                if other != session:
                    self.app.swap_sessions(self.machine, self.number, session, other)
                    self.draw_tabs()
                return
        left, top = self.root.winfo_rootx(), self.root.winfo_rooty()
        if not (left <= x < left + self.root.winfo_width() and top <= y < top + self.root.winfo_height()):
            others = [s for s in self.app.sessions_of(self.machine, self.number) if s != session]
            if others and self.session == session:
                self.show(others[0])
            if others:
                self.app.pop_out(self.machine, self.number, session)

    def add_tab(self, tool):
        self.show(self.app.add_session(self.machine, self.number, tool))

    def rename_tab(self, session):
        self.dragged = None
        name = self.ask_name("이 세션의 이름", self.app.tabs_of(self.machine, self.number)[session])
        if name:
            self.app.rename_session(self.machine, self.number, session, name)
            self.title()
            self.draw_tabs()

    def close_tab(self, session):
        talk = self.app.talk_of(self.machine, self.number, session)
        if (talk and talk.lines) and not messagebox.askyesno(
                "dot-crew", f"{self.label(session)} 탭을 닫을까요? 대화가 사라지고 하던 일은 멈춰요.", parent=self.root):
            return
        self.app.remove_session(self.machine, self.number, session)
        if self.root.winfo_exists():
            self.draw_tabs()

    def pick(self, session):
        """이 창에서 그 세션을 본다. 다른 창에 떠 있으면 그 창을 앞으로."""
        for window in self.app.work_of(self.machine, self.number):
            if window is not self and window.session == session:
                style.raise_window(window.root)
                return
        if session != self.session:
            self.show(session)

    def show(self, session):
        if session not in self.app.tabs_of(self.machine, self.number):
            session = self.app.sessions_of(self.machine, self.number)[0]
        self.drafts[self.session] = self.input.get("1.0", "end-1c")
        self.session = session
        self.input.delete("1.0", "end")
        self.input.insert("1.0", self.drafts.get(session, ""))
        self.mode.set(self.modes.get(session, tasks.DEFAULT_MODE))
        self.about.config(text=tasks.MODES[self.tool][self.mode.get()][1])
        self.title()
        self.redraw()

    def pick_mode(self, mode):
        if mode == "명령까지" and self.tool not in self.confirmed:
            if not messagebox.askyesno(
                    "dot-crew", f"{self.machine}에서 {self.tool.capitalize()}가 묻지 않고 명령을 실행해요.\n"
                                f"{tasks.MODES[self.tool][mode][1]}\n이 창에서 그렇게 할까요?", parent=self.root):
                mode = self.modes.get(self.session, tasks.DEFAULT_MODE)
                self.mode.set(mode)
            else:
                self.confirmed.add(self.tool)
        self.modes[self.session] = mode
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
        self.draw_tabs()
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
        if self in self.app.work:
            self.app.work.remove(self)
        self.root.destroy()
