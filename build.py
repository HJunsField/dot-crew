"""파이썬 없이 켜는 dot-crew를 만든다:  python build.py   →  dist/dot-crew/ 와 dist/dot-crew-<OS>.zip

Windows exe는 Windows에서 만든다. 먼저:  python -m pip install -r requirements.txt pyinstaller
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def build():
    import PyInstaller.__main__

    os.chdir(HERE)
    icon = os.path.join("assets", "dotcrew.ico")
    spec = f"""
import os
datas = [("assets", "assets"), ("codex.py", ".")]  # codex.py는 노드에 글 그대로 보낸다
app = Analysis(["dotcrew.py"], pathex=[{HERE!r}, {os.path.join(HERE, "libs")!r}], datas=datas)
tool = Analysis(["tool.py"], pathex=app.pathex, hiddenimports=["setup_node", "win_send", "realwindow", "shortcut"])
first = EXE(PYZ(app.pure), app.scripts, exclude_binaries=True, name="dot-crew", console=False, icon={icon!r})
second = EXE(PYZ(tool.pure), tool.scripts, exclude_binaries=True, name="dot-crew-tool", console=True, icon={icon!r})
COLLECT(first, app.binaries, app.datas, second, tool.binaries, tool.datas, name="dot-crew")
"""
    os.makedirs("build", exist_ok=True)
    shutil.copy("dotcrew.pyw", "dotcrew.py")  # .pyw는 모듈로 읽히지 않는다
    try:
        with open("dot-crew.spec", "w", encoding="utf-8") as f:
            f.write(spec)
        PyInstaller.__main__.run(["--noconfirm", "--clean", "dot-crew.spec"])
    finally:
        for made in "dotcrew.py", "dot-crew.spec":
            if os.path.exists(made):
                os.remove(made)
    out = os.path.join("dist", "dot-crew")
    for name in "LICENSE", "NOTICE", "README.md":
        shutil.copy(name, out)
    if os.name == "nt":
        with open(os.path.join(out, "바탕화면에 아이콘 만들기.cmd"), "w", encoding="ascii", newline="\r\n") as f:
            f.write('@"%~dp0dot-crew-tool.exe" shortcut\n@pause\n')
    archive = os.path.join("dist", "dot-crew-" + ("windows" if os.name == "nt" else sys.platform))
    print("만들었어요:", shutil.make_archive(archive, "zip", "dist", "dot-crew"))


if __name__ == "__main__":
    build()
