"""탭 끌기. 브라우저 탭처럼 움직인다.

탭 줄 안에서는 끄는 대로 자리가 밀리고, 줄을 벗어나면 그 자리에서 창이 떨어져 마우스를 따라오고,
같은 아바타의 다른 창 탭 줄에 대면 바로 그 창에 들어간다. 놓기 전까지 몇 번이고 떼고 붙일 수 있다.

마우스를 누른 탭 조각과 그 창은 놓을 때까지 없애지 않는다. 없애면 놓았다는 소식이 안 온다.
움직임은 이벤트로만 받으면 창에 합친 뒤에 끊겨서(Windows), 끄는 동안 마우스 위치를 틈틈이 읽는다.
"""
import os

AWAY = "+-4000+-4000"  # 비게 된 창을 놓을 때까지 치워 두는 곳 (투명하게 못 하는 리눅스)
POLL = 15  # ms


def show_window(window, visible, pressed):
    """비게 된 창을 없애지 않고 안 보이게 한다. 누른 창(pressed)은 숨기면 놓았다는 소식이 안 와서,
    Windows는 투명하게, 리눅스는 화면 밖으로 보낸다."""
    if not pressed:
        window.deiconify() if visible else window.withdraw()
    elif os.name == "nt":  # 화면 밖으로 옮기면 그 뒤 화면 처리가 한동안 멈춘다
        window.attributes("-alpha", 1.0 if visible else 0.0)
    elif not visible:
        window.geometry(AWAY)


class TabDrag:
    def __init__(self, window, session, x, y):
        self.app, self.session = window.app, session
        self.machine, self.number = window.machine, window.number
        self.source = self.holder = window  # 누른 창, 지금 이 세션이 있는 창
        self.spare = None  # 비어서 치워 둔 창
        self.pinned = window.tab_widgets[session]  # 누른 탭 조각
        self.start, self.last, self.moved = (x, y), None, False
        self.grab = x - window.root.winfo_x(), y - window.root.winfo_y()  # 창 안에서 잡은 곳

    def watch(self):
        """누르고 있는 동안 마우스를 따라간다."""
        if self.app.drag is self:
            try:
                self.move(*self.app.root.winfo_pointerxy())
            finally:  # 옮긴 다음에 예약한다
                self.app.root.after(POLL, self.watch)

    def move(self, x, y):
        if (x, y) == self.last:
            return
        self.last = x, y
        if not self.moved:
            if abs(x - self.start[0]) + abs(y - self.start[1]) <= self.app.px(8):
                return
            self.moved = True
        alone = len(self.holder.held) == 1  # 탭이 하나면 창이 통째로 따라온다
        if not alone and self.holder.over_strip(x, y, slack=40):  # 조금 벗어나도 떨어지지 않는다
            self.holder.reorder(self.session, x, y)
            return
        target = next((w for w in reversed(self.app.work_of(self.machine, self.number))
                       if w is not self.holder and w.held and w.over_strip(x, y)), None)
        if target:
            self.enter(target)
            target.reorder(self.session, x, y)
        elif alone:
            self.follow(x, y)
        else:
            self.tear(x, y)

    def leave(self):
        """지금 창에서 세션을 뺀다."""
        old = self.holder
        old.stash()
        old.held.discard(self.session)
        if old.held and old.session == self.session:
            old.show(old.own()[0])
        old.draw_tabs()
        return old

    def enter(self, target):
        old = self.leave()
        target.held.add(self.session)
        target.show(self.session)
        target.draw_tabs()
        self.holder = target
        if not old.held:
            show_window(old.root, False, old is self.source)
            self.spare = old
        target.root.lift()

    def tear(self, x, y):
        self.leave()
        if self.spare:  # 치워 둔 창을 다시 쓴다
            window, self.spare = self.spare, None
            show_window(window.root, True, window is self.source)
            window.held.add(self.session)
            window.show(self.session)
            window.draw_tabs()
        else:
            self.grab = self.app.px(60), self.grab[1]  # 새 창에서는 첫 탭을 잡은 셈
            window = self.app.tear_off(self.machine, self.number, self.session,
                                       (x - self.grab[0], y - self.grab[1]))
        self.holder = window
        self.grab = self.app.px(60), self.grab[1]
        self.follow(x, y)
        window.root.lift()

    def follow(self, x, y):
        self.holder.root.geometry(f"+{x - self.grab[0]}+{y - self.grab[1]}")
        self.holder.root.update_idletasks()

    def drop(self):
        self.app.drag = None
        if self.spare:
            self.spare.close()
        for window in self.app.work_of(self.machine, self.number):
            window.drawn = None  # 남겨 둔 조각까지 새로 그린다
            window.draw_tabs()
        if self.moved:
            self.holder.activate()
