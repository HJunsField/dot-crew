"""파이썬 없이 켜는 dot-crew를 만든다:  python build.py   →  dist/dot-crew/ 와 dist/dot-crew-<OS>.zip

Windows exe는 Windows에서 만든다. 먼저:  python -m pip install -r requirements.txt pyinstaller
"""
import os
import shutil
import subprocess
import sys

import bundle

HERE = os.path.dirname(os.path.abspath(__file__))
# 안 쓰는 부품. SSH는 cryptography가 맡아서 ssl은 필요 없다
UNUSED = ["ssl", "_ssl", "lzma", "_lzma", "bz2", "_bz2", "decimal", "_decimal", "_pydecimal"]
# Tcl/Tk에 딸려 오는 것 중 창을 그리는 데 쓰지 않는 것: 시간대, Tcl 자체의 번역문, 견본 그림
UNUSED_DATA = ["_tcl_data/tzdata", "_tcl_data/msgs", "_tk_data/msgs", "_tk_data/images"]


def prune(folder):
    """묶음에서 UNUSED_DATA를 지운다."""
    for name in UNUSED_DATA:
        shutil.rmtree(os.path.join(folder, "_internal", *name.split("/")), ignore_errors=True)


def build():
    os.chdir(HERE)
    icon = os.path.join("assets", "dotcrew.ico")
    spec = f"""
import os
from PyInstaller.utils.hooks import collect_submodules
ssh = collect_submodules("asyncssh")  # 실행 중에 이름으로 불러와서, 알려 줘야 들어간다
datas = [("assets", "assets"), ("codex.py", ".")]  # codex.py는 노드에 글 그대로 보낸다
app = Analysis(["dotcrew.py"], pathex=[{HERE!r}, {os.path.join(HERE, "libs")!r}], datas=datas, hiddenimports=ssh, excludes={UNUSED})
tool = Analysis(["tool.py"], pathex=app.pathex, hiddenimports=ssh + ["setup_node", "shortcut", "remote"], excludes={UNUSED})
first = EXE(PYZ(app.pure), app.scripts, exclude_binaries=True, name="dot-crew", console=False, icon={icon!r})
second = EXE(PYZ(tool.pure), tool.scripts, exclude_binaries=True, name="dot-crew-tool", console=True, icon={icon!r})
COLLECT(first, app.binaries, app.datas, second, tool.binaries, tool.datas, name="dot-crew")
"""
    os.makedirs("build", exist_ok=True)
    shutil.copy("dotcrew.pyw", "dotcrew.py")  # .pyw는 모듈로 읽히지 않는다
    try:
        with open("dot-crew.spec", "w", encoding="utf-8") as f:
            f.write(spec)
        # 코드가 같으면 같은 파일이 나오게. 그래야 git에 바뀌지 않은 exe가 다시 쌓이지 않는다
        same = dict(os.environ, PYTHONHASHSEED="0", SOURCE_DATE_EPOCH="315532800")
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "dot-crew.spec"],
                       env=same, check=True)
    finally:
        for made in "dotcrew.py", "dot-crew.spec":
            if os.path.exists(made):
                os.remove(made)
    out = os.path.join("dist", "dot-crew")
    prune(out)
    # 빠진 DLL이 있어도 PyInstaller는 경고만 하고 만든다. 켜 보고 안 되면 여기서 멈춘다.
    if subprocess.run([os.path.join(out, bundle.TOOL), "check"]).returncode:
        sys.exit("만든 exe에 빠진 부품이 있어요. 위의 오류와 'Library not found' 경고를 보세요.")
    for name in "LICENSE", "NOTICE", "README.md":
        shutil.copy(name, out)
    if os.name == "nt":
        with open(os.path.join(out, "바탕화면에 아이콘 만들기.cmd"), "w", encoding="ascii", newline="\r\n") as f:
            f.write('@"%~dp0dot-crew-tool.exe" shortcut\n@pause\n')
    archive = os.path.join("dist", "dot-crew-" + ("windows" if os.name == "nt" else sys.platform))
    print("만들었어요:", shutil.make_archive(archive, "zip", "dist", "dot-crew"))


if __name__ == "__main__":
    build()
