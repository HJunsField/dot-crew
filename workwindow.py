"""작업 창: 아바타의 세션(Claude, Codex) 하나를 보여 준다. 지시를 쓰면 그 PC에서 하고 답이 여기 나온다.

한 아바타에 세션을 여러 개 두고 탭으로 오간다. 탭은 끌어서 자리를 바꾸고, 창 밖으로 끌어내면 따로 뜬다.
"""
import tkinter as tk
from tkinter import messagebox, simpledialog

import config
import connect
import realwindow
import sprites
import style
import tabdrag
import tasks
import winput
from style import ACCENT, CARD, CODE, FAINT, FONT, INK, PAPER

LOOK = {"me": ("나", "me"), "answer": ("", "answer"), "tool": ("  · ", "tool"), "error": ("! ", "error"),
        "info": ("— ", "info")}


class WorkWindow:
    def __init__(self, app, machine, number, session, held, quiet=False, place=None):
        self.app, self.machine, self.number = app, machine, number
        self.job = config.load_jobs(machine).get(number, {})
        self.address = app.watchers[machine].address
        self.session, self.shown, self.round, self.confirmed = None, 0, 0, set()  # session은 show가 정한다
        self.held = held  # 이 창의 탭에 있는 세션들. 세션 하나는 창 하나에만 있다
        self.tab_widgets, self.drawn = {}, None
        self.root = tk.Toplevel(app.root, bg=PAPER, padx=8, pady=6)
        if place:
            self.root.withdraw()  # 제자리에 놓은 다음에 보인다. 안 그러면 떴다가 옮겨 간다
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind("<Escape>", lambda _: self.close())

        top = self.row()  # 아바타(작업)에 관한 것
        style.button(top, "+ 아바타", self.add, size=8).pack(side="right")
        if number > 1:
            style.button(top, "삭제", self.remove, size=8).pack(side="right", padx=4)
        style.button(top, "꾸미기", self.edit, size=8).pack(side="right", padx=(0, 4) if number == 1 else 0)
        for tool in tasks.MODES:
            style.button(top, f"+ {tool.capitalize()}", lambda tool=tool: self.add_tab(tool),
                         size=8).pack(side="left", padx=(0, 4))
        self.tabs = self.row()  # 이 작업의 세션들
        line2 = self.row()
        style.button(line2, "새 대화", self.clear, size=8).pack(side="left")
        style.button(line2, "터미널", self.terminal, size=8).pack(side="left", padx=4)
        tk.Label(line2, text="탭: 두 번 눌러 이름 · 끌어서 이동·분리", bg=PAPER, fg=FAINT,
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
        self.send_button = style.button(bottom, "보내기 (Ctrl+Enter)", self.send_soon, primary=True)
        self.send_button.pack(side="right")
        self.stop_button = style.button(bottom, "중지", self.stop)
        self.stop_button.pack(side="right", padx=4)
        self.setup_button = style.button(bottom, "설치·로그인", self.setup)
        self.state = tk.Label(bottom, bg=PAPER, fg=FAINT, font=(FONT, 8))
        self.state.pack(side="right", padx=4)
        self.input = winput.message_box(self.root, (FONT, 10), self.send_soon)
        self.input.pack(side="bottom", fill="x", pady=(4, 0))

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
        if place:
            x, y = place
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(px(380), px(360))
        self.show(session)
        style.no_animation(self.root)  # 떼어 낸 창이 흐릿하게 떠오르지 않고 바로 보인다
        if place:
            self.root.deiconify()
        style.front(self.root, focus=not quiet)  # 끄는 중에 뜨는 창은 마우스를 가로채지 않는다
        if not quiet:
            self.input.focus_set()
        self.tick()

    def title(self):
        name = self.job.get("name") or (f"작업 {self.number}" if self.number > 1 else "작업")
        self.root.title(f"{self.machine} · {name} · {self.label(self.session)}")

    def ask_name(self, question, start=""):
        name = simpledialog.askstring("dot-crew", question, initialvalue=start, parent=self.root)
        return None if name is None else name.strip()[:20]

    def add(self):
        number = max(config.load_jobs(self.machine)) + 1
        roles = list(sprites.ROLES)
        chosen = ask_avatar(self, "새 아바타", f"작업 {number}", roles[number % len(roles)])
        if chosen:
            self.save(lambda: self.app.add_job(self.machine, *chosen))

    def edit(self):
        """이 아바타의 이름과 모습."""
        role = self.job.get("role") or sprites.role_for(self.machine, "")
        chosen = ask_avatar(self, "아바타 꾸미기", self.job.get("name", ""), role)
        if not chosen:
            return
        new = {"name": chosen[0], "role": chosen[1]}
        if self.save(lambda: config.save_job(self.machine, self.number, new)):
            for window in self.app.work_of(self.machine, self.number):
                window.job.update(new)
                window.title()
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

    def own(self):
        """이 창의 세션들, 탭 순서대로."""
        return [s for s in self.app.sessions_of(self.machine, self.number) if s in self.held]

    def release(self, session):
        """그 세션의 탭을 이 창에서 뺀다. 남는 것이 없으면 창을 닫는다."""
        self.stash()
        self.held.discard(session)
        if not self.held:
            self.close()
            return
        if self.session == session:
            self.show(self.own()[0])
        self.draw_tabs()

    def draw_tabs(self):
        """세션 탭들. 허락을 기다리면 "!", 일하는 중이면 "…"를 붙인다.

        탭 목록이 바뀔 때만 새로 만든다. 누를 때마다 새로 만들면 두 번 누르기와 끌기가 끊긴다.
        """
        mine = self.own()
        closable = len(self.app.sessions_of(self.machine, self.number)) > 1
        drag = self.app.drag
        pinned = drag.pinned if drag and drag.source is self else None  # 누른 탭 조각은 놓을 때까지 둔다
        key = tuple(mine), closable, pinned and drag.session
        if key != self.drawn:
            self.drawn = key
            # 있는 조각은 그대로 두고 자리만 옮긴다. 다시 만들면 끄는 동안 탭들이 깜빡인다
            have = {s: w for s, w in self.tab_widgets.items() if bool(w[2]) == closable}
            if pinned:
                have[drag.session] = pinned
            self.tab_widgets = {s: have.get(s) or self.make_tab(s, closable) for s in mine}
            keep = [w[0] for w in self.tab_widgets.values()] + ([pinned[0]] if pinned else [])
            for old in self.tabs.winfo_children():
                if old not in keep:
                    old.destroy()
            for at, session in enumerate(mine):
                self.place_tab(self.tab_widgets[session], at)
            if pinned and drag.session not in mine:
                self.hide_tab(pinned)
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

    def make_tab(self, session, closable):
        frame = tk.Frame(self.tabs, bg=CODE, cursor="hand2")
        name = tk.Label(frame, bg=CODE, fg=INK, font=(FONT, 8), padx=5, pady=3)
        name.pack(side="left")
        name.bind("<ButtonPress-1>", lambda e: self.press(session, e))
        name.bind("<ButtonRelease-1>", self.drop_tab)
        name.bind("<Double-Button-1>", lambda _: self.rename_tab(session))
        cross = None
        if closable:
            cross = tk.Label(frame, text="×", bg=CODE, fg=FAINT, font=(FONT, 10), padx=4)
            cross.pack(side="right")
            cross.bind("<Button-1>", lambda _: self.close_tab(session))
        return frame, name, cross

    def place_tab(self, widgets, at):
        frame, name, cross = widgets
        frame.grid(row=at // 4, column=at % 4, padx=(0, 2), pady=1, sticky="we")
        if not name.cget("padx") or str(name.cget("padx")) == "0":  # 숨겨 뒀던 조각을 되살린다
            name.config(padx=5)
            if cross:
                cross.config(text="×", padx=4)

    def hide_tab(self, widgets):
        """다른 창으로 간 탭. 끌기가 끊기지 않게 조각은 두고 안 보이게만 한다.
        첫 줄의 맨 끝에 두어 아래 칸들이 밀리지 않게 한다."""
        frame, name, cross = widgets
        frame.grid(row=0, column=9, padx=0, pady=1)
        name.config(text="", bg=PAPER, padx=0)
        for part in frame, cross:
            if part:
                part.config(bg=PAPER)
        if cross:
            cross.config(text="", padx=0)

    def press(self, session, event):
        if self.app.drag:  # 놓았다는 소식을 놓친 끌기는 여기서 끝낸다
            self.app.drag.drop()
        self.pick(session)
        self.root.update_idletasks()
        self.app.drag = tabdrag.TabDrag(self, session, event.x_root, event.y_root)
        self.app.drag.watch()

    def drop_tab(self, _=None):
        if self.app.drag:
            self.app.drag.drop()

    def over_strip(self, x, y, slack=10):
        """(x, y)가 이 창의 탭 줄(제목 줄 포함) 위인지. slack만큼 벗어난 것은 눈감는다."""
        if self.root.state() != "normal":
            return False
        slack = self.app.px(slack)
        left, width = self.tabs.winfo_rootx(), self.tabs.winfo_width()
        top, bottom = self.root.winfo_rooty() - self.app.px(30), self.tabs.winfo_rooty() + self.tabs.winfo_height()
        return left - slack <= x < left + width + slack and top - slack <= y < bottom + slack

    def reorder(self, session, x, y):
        """끌던 탭이 다른 탭의 가운데를 넘어가면 그 자리로 밀어 넣는다."""
        self.root.update_idletasks()
        order = self.app.sessions_of(self.machine, self.number)
        frames = [w[0] for w in self.tab_widgets.values()]
        # 줄 바깥으로 조금 나간 것은 가장자리에 댄 것으로 친다. 안 그러면 첫 자리·끝 자리에 못 넣는다
        x = max(min(f.winfo_rootx() for f in frames) + 1,
                min(x, max(f.winfo_rootx() + f.winfo_width() for f in frames) - 2))
        y = max(min(f.winfo_rooty() for f in frames) + 1,
                min(y, max(f.winfo_rooty() + f.winfo_height() for f in frames) - 2))
        for other, (frame, _, _) in list(self.tab_widgets.items()):
            left, up, width = frame.winfo_rootx(), frame.winfo_rooty(), frame.winfo_width()
            if other == session or not (left <= x < left + width and up <= y < up + frame.winfo_height()):
                continue
            if (x < left + width / 2) == (order.index(other) < order.index(session)):
                self.app.move_session(self.machine, self.number, session, other)
                self.draw_tabs()
            return

    def put(self, session, x, y):
        """그 탭을 잡아 (x, y)까지 끌고 가서 놓는다."""
        self.root.update_idletasks()
        frame = self.tab_widgets[session][0]
        self.app.drag = tabdrag.TabDrag(self, session, frame.winfo_rootx() + frame.winfo_width() // 2,
                                        frame.winfo_rooty() + frame.winfo_height() // 2)
        self.app.drag.move(x, y)
        self.app.drag.drop()

    def activate(self):
        style.raise_window(self.root)
        self.input.focus_set()

    def add_tab(self, tool):
        session = self.app.add_session(self.machine, self.number, tool)
        self.held.add(session)
        self.show(session)

    def rename_tab(self, session):
        self.app.drag = None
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
        if session != self.session:
            self.show(session)

    def key(self):
        return self.machine, self.number, self.session

    def stash(self):
        """지금 세션의 쓰다 만 글을 챙긴다. 다른 창으로 간 세션의 것은 건드리지 않는다."""
        if self.session in self.held and (self.input.get("1.0", "end-1c") or self.key() in self.app.work_drafts):
            self.app.work_drafts[self.key()] = self.input.get("1.0", "end-1c")

    def show(self, session):
        self.stash()
        self.session = session
        self.input.delete("1.0", "end")
        self.input.insert("1.0", self.app.work_drafts.get(self.key(), ""))
        self.mode.set(self.app.work_modes.get(self.key(), tasks.DEFAULT_MODE))
        self.about.config(text=tasks.MODES[self.tool][self.mode.get()][1])
        self.title()
        self.redraw()

    def pick_mode(self, mode):
        if mode == "명령까지" and self.tool not in self.confirmed:
            if not messagebox.askyesno(
                    "dot-crew", f"{self.machine}에서 {self.tool.capitalize()}가 묻지 않고 명령을 실행해요.\n"
                                f"{tasks.MODES[self.tool][mode][1]}\n이 창에서 그렇게 할까요?", parent=self.root):
                mode = self.app.work_modes.get(self.key(), tasks.DEFAULT_MODE)
                self.mode.set(mode)
            else:
                self.confirmed.add(self.tool)
        self.app.work_modes[self.key()] = mode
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

    def send_soon(self):
        """Enter로 끝난 한글 조합까지 칸에 들어온 다음에 보낸다."""
        self.root.after(30, lambda: self.root.winfo_exists() and self.send())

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

    def terminal(self):
        """이 탭의 대화를 진짜 터미널에서 이어 연다. /resume, /effort 같은 명령은 거기서 쓴다."""
        talk = self.talk
        if talk.running:
            messagebox.showinfo("dot-crew", "지금 하는 일이 끝난 다음에 열 수 있어요.", parent=self.root)
            return
        session = talk.session if tasks.ID.fullmatch(talk.session) else ""
        folder = talk.folder if session else self.folder.get()  # 대화는 그 폴더에서만 이어진다
        args = connect.resume_args(self.tool, session)
        try:
            if self.address:
                opened = realwindow.open_resume(self.address, folder, self.tool, args)
            elif not connect.found(self.tool):
                messagebox.showinfo("dot-crew", f"{connect.NAMES[self.tool]}가 없어요. 먼저 [설치·로그인]을 누르세요.",
                                    parent=self.root)
                self.setup_button.pack(side="left")
                return
            else:
                opened = realwindow._terminal(connect.resume_command(self.tool, folder, session))
        except OSError:
            messagebox.showerror("dot-crew", "터미널이나 ssh를 찾지 못해 열 수 없어요.", parent=self.root)
            return
        if session:
            talk.terminal = opened
        talk.lines.append(("info", "터미널에서 이어 열었어요. 거기서 나눈 말은 여기에 안 보이지만, 다음 지시는 이어져요." if session
                           else "터미널에서 지난 대화 목록을 열었어요. 거기 대화는 여기와 따로예요."))
        self.update()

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
        text = self.input.get("1.0", "end-1c")
        if self.session in self.held:
            self.app.work_drafts[self.key()] = text
        if self in self.app.work:
            self.app.work.remove(self)
            others = self.app.work_of(self.machine, self.number)
            if others:  # 닫는 창의 탭은 남은 창으로. 어디에도 없는 세션이 생기지 않게
                others[0].held |= self.held
                others[0].draw_tabs()
        self.root.destroy()


ROLE_NAMES = {"dev": "개발", "network": "네트워크", "windows": "윈도우", "security": "보안", "linux": "리눅스",
              "aws": "클라우드"}


def ask_avatar(window, title, name, role):
    """아바타의 이름과 모습을 고르는 창. (이름, 직무)를 돌려주고, 취소하면 None."""
    app = window.app
    top = tk.Toplevel(window.root, bg=PAPER, padx=10, pady=8)
    top.title(title)
    top.geometry(f"+{window.root.winfo_rootx() + app.px(30)}+{window.root.winfo_rooty() + app.px(40)}")
    tk.Label(top, text="이름 (예: 웹, 테스트)", bg=PAPER, fg=INK, font=(FONT, 9), anchor="w").pack(fill="x")
    entry = winput.name_box(top, name, (FONT, 10), lambda: done(), lambda: cancel())
    entry.pack(fill="x", pady=(0, 6))
    grid = tk.Frame(top, bg=PAPER)
    grid.pack()
    chosen, result, cards = [role], [], {}
    zoom = max(1, app.dot - 1)

    def pick(key):
        chosen[0] = key
        for other, card in cards.items():
            card.config(bg=ACCENT if other == key else PAPER)
    top.images = []  # 그림은 창이 있는 동안 붙들어 둔다
    for i, key in enumerate(sprites.ROLES):
        picture = app.image("busy", 0, key) if zoom == app.dot else sprites.cut(app.sheet, "busy", 0, key, zoom)
        top.images.append(picture)
        card = cards[key] = tk.Label(grid, image=picture, text=ROLE_NAMES.get(key, key), compound="top", bg=PAPER,
                                     fg=INK, font=(FONT, 8), cursor="hand2")
        card.grid(row=i // 3, column=i % 3, padx=2, pady=2)
        card.bind("<Button-1>", lambda _, key=key: pick(key))
    pick(role)

    def done():
        result.append((entry.get().strip()[:20], chosen[0]))
        top.destroy()
    row = tk.Frame(top, bg=PAPER)
    row.pack(fill="x", pady=(6, 0))
    style.button(row, "확인", done, primary=True).pack(side="right")
    def cancel():
        top.destroy()
    style.button(row, "취소", cancel).pack(side="right", padx=4)
    top.bind("<Return>", lambda _: done())
    top.bind("<Escape>", lambda _: cancel())
    style.front(top)
    entry.focus_set()
    top.wait_window()
    return result[0] if result else None
