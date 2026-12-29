"""모든 창이 같이 쓰는 색과 단추. 색은 캐릭터 그림의 크림색 바탕에 맞춘다."""
import tkinter as tk

PAPER, INK, FAINT = "#f6f1e7", "#3b3038", "#8a7f86"
CARD, LINE, CODE = "#fffdf8", "#e3dac8", "#efe8d9"
ACCENT, GREEN = "#ffd166", "#b7e4c7"  # "답 기다려요"와 "다 했어요" 말풍선의 색
FONT, CODE_FONT = "Malgun Gothic", "Consolas"


def button(parent, text, command, primary=False, size=9, **more):
    """평평한 단추. primary는 지금 누를 만한 것에만 쓴다."""
    more.setdefault("padx", 8)
    return tk.Button(parent, text=text, command=command, bg=ACCENT if primary else CODE, fg=INK, font=(FONT, size),
                     relief="flat", bd=0, highlightthickness=0, activebackground=ACCENT, activeforeground=INK,
                     disabledforeground="#b9aeb2", cursor="hand2", **more)
