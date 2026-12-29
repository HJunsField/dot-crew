"""캐릭터 시트(assets/crew.png)와 아이콘을 다시 굽는다:  pip install pillow  →  python tools/build_sprites.py

바탕은 HJunsField 프로필의 캐릭터 시트(assets/base.png)다. 시트에 없는 것(손 들기, 감은 눈, 웃는 얼굴,
노트북, 머리 위 표시)만 여기서 덧그린다. 창을 켜는 데는 Pillow가 필요 없다. 구운 그림만 읽는다.
"""
import os
import sys

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from sprites import HEIGHT, ROLES, STATES, WIDTH  # noqa: E402

CELL_W, CELL_H = 148, 136           # 바탕 시트의 한 칸
LEFT, HEADROOM = 8, HEIGHT - 134    # 바탕 칸의 왼쪽에서 버리는 폭, 머리 위 표시를 그릴 자리
ROWS = ["dev", "network", "windows", "security", "linux", "aws"]    # 바탕 시트의 줄 차례
WORK = {"dev": 2, "network": 2, "windows": 2, "security": 3, "linux": 2, "aws": 2}  # 일하는 포즈의 칸
CHEER = {"dev": 3, "windows": 3, "linux": 3}                        # 엄지를 든 포즈가 있는 직무
EYES = {"dev": (55, 73, 40), "network": (56, 74, 39), "linux": (55, 73, 40), "aws": (56, 74, 39),
        "windows": (58, 76, 41)}    # 왼쪽 눈 x, 오른쪽 눈 x, 위 y. security는 선글라스라 없다
SLEEVE = {"dev": ("#3b3d4a", "#5a5e6b"), "network": ("#8f98a3", "#b6bec8"), "windows": ("#a5cdf5", "#c4e0fb"),
          "security": ("#842535", "#ab3f52"), "linux": ("#343844", "#5a6170"), "aws": ("#ed8a30", "#f5b04a")}
INK, SKIN, SHADE = "#141620", "#fdcfae", "#c99a83"
ICONS = {  # 머리 위 표시. 글자 하나가 2x2 점
    "!": ("#e8930c", ["##", "##", "##", "##", "..", "##"]),
    "?": ("#5c6b8c", [".###.", "#...#", "...#.", "..#..", ".....", "..#.."]),
    "z": ("#5c6b8c", ["####", "..#.", ".#..", "####"]),
    "x": ("#d9534f", ["#...#", ".#.#.", "..#..", ".#.#.", "#...#"]),
    "*": ("#f5b301", [".#.", "###", ".#."]),
    ".": ("#f5b301", ["#"]),
    "drop": ("#5aa9e6", [".#.", "###", "###", ".#."]),
}

base = Image.open(os.path.join(ROOT, "assets", "base.png")).convert("RGBA")


def pose(role, column):
    x, y = column * CELL_W, ROWS.index(role) * CELL_H
    return base.crop((x, y, x + CELL_W, y + CELL_H))


def icon(im, name, x, y):
    color, rows = ICONS[name]
    d = ImageDraw.Draw(im)
    for j, row in enumerate(rows):
        for i, dot in enumerate(row):
            if dot == "#":
                d.rectangle((x + i * 2, y + j * 2, x + i * 2 + 1, y + j * 2 + 1), fill=color)


def face(im, role, eyes, smile=False):
    """눈을 지우고 감은 눈이나 웃는 눈을 그린다."""
    d = ImageDraw.Draw(im)
    if role in EYES:
        left, right, top = EYES[role]
        glasses = role == "windows"
        for x in left, right:
            width = 4 if glasses else 10 if x == left else 9
            d.rectangle((x, top, x + width - 1, top + (6 if glasses else 8)), fill=SKIN)
            if eyes == "shut":
                d.rectangle((x + (0 if glasses else 1), top + 4, x + width - (1 if glasses else 2), top + 5), fill=INK)
            else:  # ^ 모양
                for dx, dy in (1, 5), (2, 4), (3, 3), (4, 3), (5, 4), (6, 5):
                    d.rectangle((x + dx, top + dy, x + dx, top + dy + 1), fill=INK)
    if smile:
        d.rectangle((65, 56, 74, 58), fill=SKIN)
        d.rectangle((66, 57, 73, 58), fill="#8a5a4c")
        d.point([(65, 56), (74, 56)], fill="#8a5a4c")


def raise_hand(im, role, high):
    """내린 먼 쪽 팔을 지우고, 몸 뒤로 든 팔을 그린다."""
    for y in range(74, 104):
        edge = 82 if y < 88 else 80
        if y < 98 and im.getpixel((edge, y))[3]:
            im.putpixel((edge, y), (20, 22, 32, 255))
            im.putpixel((edge + 1, y), (20, 22, 32, 255))
            edge += 2
        for x in range(edge, 100):
            im.putpixel((x, y), (0, 0, 0, 0))
    behind = Image.new("RGBA", im.size)
    d = ImageDraw.Draw(behind)
    hx, hy = (98, 46) if high else (102, 53)                # 손의 가운데
    middle, light = SLEEVE[role]
    shoulder, wrist = (81, 74), (hx - 1, hy + 9)
    for grow, color in (6, INK), (4, middle):
        steps = 24
        for i in range(steps + 1):
            x = round(shoulder[0] + (wrist[0] - shoulder[0]) * i / steps)
            y = round(shoulder[1] + (wrist[1] - shoulder[1]) * i / steps)
            d.rectangle((x - grow, y - grow, x + grow, y + grow), fill=color)
    for i in range(6, 22):
        x = round(shoulder[0] + (wrist[0] - shoulder[0]) * i / 24)
        y = round(shoulder[1] + (wrist[1] - shoulder[1]) * i / 24)
        d.rectangle((x - 3, y - 3, x - 2, y - 2), fill=light)
    d.rectangle((hx - 6, hy - 4, hx + 6, hy + 6), fill=INK)  # 손바닥
    for x in range(hx - 5, hx + 5, 3):                      # 손가락 넷
        d.rectangle((x - 1, hy - 9, x + 3, hy), fill=INK)
    for i, x in enumerate(range(hx - 5, hx + 5, 3)):
        d.rectangle((x, hy - (7 if i in (0, 3) else 8), x + 1, hy), fill=SKIN)
    d.rectangle((hx - 5, hy - 2, hx + 5, hy + 5), fill=SKIN)
    d.rectangle((hx - 5, hy + 4, hx + 5, hy + 5), fill=SHADE)
    behind.alpha_composite(im)
    return behind


def breathe(im, waist=84):
    """허리 위를 한 점 내린다."""
    top = im.crop((0, 0, CELL_W, waist))
    im.paste((0, 0, 0, 0), (0, 0, CELL_W, 1))
    im.paste(top, (0, 1))


def working(role, frame):
    im = pose(role, WORK[role])
    if role in ("linux", "aws"):                            # 도면을 짚어 간다
        d = ImageDraw.Draw(im)
        x, y = ((93, 74) if frame else (84, 82)) if role == "linux" else ((92, 74) if frame else (84, 82))
        d.rectangle((x, y, x + 2, y + 2), fill="#ffd166")
        if frame:
            breathe(im, 98)
    elif frame:                                             # 손만 움직인다. 제자리에 겹쳐 그려 틈이 생기지 않는다
        box = (92, 62, CELL_W, 87)
        part = im.crop(box)
        if role == "network":
            im.alpha_composite(part, (box[0] + 2, box[1]))
        else:
            im.alpha_composite(part, (box[0], box[1] - 2))
    under = Image.new("RGBA", im.size)
    d = ImageDraw.Draw(under)
    if role in ("dev", "windows", "security"):              # 옆에서 본 노트북
        y = 91 if role == "dev" else 86
        d.rectangle((90, y, 114, y + 4), fill=INK)
        d.rectangle((91, y + 1, 113, y + 2), fill="#8b97a8")
        for i in range(20):
            x = 111 + i // 5
            d.rectangle((x - 1, y - i, x + 4, y - i), fill=INK)
            d.rectangle((x, y - i, x + 1, y - i), fill="#2dd4bf" if (i + frame * 2) % 5 < 3 else "#1c6f6a")
            d.point((x + 2, y - i), fill="#8b97a8")
        d.rectangle((113, y - 21, 119, y - 20), fill=INK)
    elif role == "network":                                 # 선을 꽂는 스위치
        d.rectangle((107, 62, 119, 92), fill=INK)
        d.rectangle((109, 64, 117, 90), fill="#46546a")
        for i, y in enumerate((67, 73, 79, 85)):
            d.rectangle((110, y, 112, y + 2), fill=INK)
            d.rectangle((114, y, 116, y + 1), fill="#2dd4bf" if (i + frame) % 2 else "#f5b301")
    under.alpha_composite(im)
    return under


def grey(im):
    alpha = im.getchannel("A")
    made = im.convert("L").point(lambda v: 70 + v * 165 // 255).convert("RGBA")
    made.putalpha(alpha)
    return made


def draw(role, state, frame):
    marks = []
    if state == "busy":
        im = working(role, frame)
    elif state == "waiting":
        im = raise_hand(pose(role, 0), role, high=not frame)
        marks = [("!", 58, frame * 2)]
    elif state == "done":
        if role in CHEER:
            im = pose(role, CHEER[role])
        else:
            im = pose(role, 0)
            face(im, role, "happy", smile=True)
            im = raise_hand(im, role, high=True)
        if frame:
            breathe(im)
        marks = [[("*", 20, 12), ("*", 106, 20), (".", 32, 4)], [("*", 26, 4), ("*", 100, 10), (".", 18, 24)]][frame]
    else:
        im = pose(role, 0)
        if state != "unknown":
            face(im, role, "shut")
        if state == "idle":
            if frame:
                breathe(im)
            marks = [[("z", 88, 10)], [("z", 88, 10), ("z", 98, 0)]][frame]
        elif state == "stopped":
            marks = [("drop", 94, 30 + frame * 4)]
        elif state == "unknown":
            im, marks = grey(im), [("?", 55, 2)]
        else:
            im, marks = grey(im), [("x", 55, 3)]
    whole = Image.new("RGBA", (WIDTH, HEIGHT))
    whole.alpha_composite(im.crop((LEFT, 0, LEFT + WIDTH, 134)), (0, HEADROOM))
    for name, x, y in marks:
        icon(whole, name, x - LEFT, y)
    return whole


def main():
    sheet = Image.new("RGBA", (WIDTH * len(STATES) * 2, HEIGHT * len(ROLES)))
    for r, role in enumerate(ROLES):
        for s, state in enumerate(STATES):
            for frame in 0, 1:
                sheet.paste(draw(role, state, frame), ((s * 2 + frame) * WIDTH, r * HEIGHT))
    sheet.save(os.path.join(ROOT, "assets", "crew.png"), optimize=True)
    head = pose("dev", 0).crop((29, 2, 93, 66))
    head.save(os.path.join(ROOT, "assets", "icon.png"))
    head.resize((256, 256), Image.NEAREST).save(os.path.join(ROOT, "assets", "dotcrew.ico"),
                                                sizes=[(n, n) for n in (16, 32, 48, 64, 256)])


if __name__ == "__main__":
    main()
