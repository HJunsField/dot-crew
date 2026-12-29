"""두 번 눌러 켜는 바로가기를 바탕 화면에 만든다:  python shortcut.py  (다른 폴더에 만들려면 폴더를 뒤에 적는다)

바로가기 파일 하나만 만든다. 자동 시작은 넣지 않고, 레지스트리도 건드리지 않는다.
"""
import os
import subprocess
import sys

import bundle
import sprites

HERE = os.path.dirname(os.path.abspath(__file__))
# 경로는 환경 변수로 넘긴다. 명령 글에 끼워 넣으면 따옴표가 든 폴더 이름에서 깨진다.
MAKE = r"""
$folder = if ($env:DOTCREW_FOLDER) { $env:DOTCREW_FOLDER } else { [Environment]::GetFolderPath('Desktop') }
$link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $folder 'dot-crew.lnk'))
$link.TargetPath = $env:DOTCREW_PYTHON
if ($env:DOTCREW_APP) { $link.Arguments = '"' + $env:DOTCREW_APP + '"' }
$link.WorkingDirectory = Split-Path $(if ($env:DOTCREW_APP) { $env:DOTCREW_APP } else { $env:DOTCREW_PYTHON })
$link.IconLocation = $env:DOTCREW_ICON
$link.Save()
"""


def start():
    """바로가기가 켤 것. exe 묶음이면 dot-crew 하나, 아니면 파이썬과 dotcrew.pyw."""
    if bundle.FROZEN:
        return [os.path.join(os.path.dirname(sys.executable), "dot-crew" + (".exe" if os.name == "nt" else ""))]
    python = os.path.join(sys.base_prefix, "pythonw.exe") if os.name == "nt" else sys.executable
    return [python, os.path.join(HERE, "dotcrew.pyw")]


def desktop_entry(folder=""):
    """리눅스: 앱 목록(과 적은 폴더)에 .desktop 파일을 만든다."""
    def quoted(path):
        for mark in "\\", '"', "`", "$":
            path = path.replace(mark, "\\" + mark)
        return '"' + path.replace("\\", "\\\\").replace("%", "%%") + '"'
    text = ("[Desktop Entry]\nType=Application\nName=dot-crew\nTerminal=false\n"
            f"Exec={' '.join(quoted(part) for part in start())}\n"
            f"Path={os.path.dirname(start()[-1])}\nIcon={sprites.ICON}\n")
    folder = folder or os.path.expanduser("~/.local/share/applications")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "dot-crew.desktop")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path, 0o755)
    print("앱 목록에 dot-crew를 만들었어요:", path)


def main(folder=""):
    if os.name != "nt":
        return desktop_entry(folder)
    # 가상 환경이나 WindowsApps의 pythonw.exe는 진짜를 한 번 더 켜는 껍데기라 메모리를 15MB 더 쓴다.
    python, *app = start()
    if not os.path.exists(python):
        sys.exit(f"pythonw.exe를 찾지 못했어요: {python}")
    done = subprocess.run(["powershell", "-NoProfile", "-Command", MAKE], env=dict(
        os.environ, DOTCREW_FOLDER=os.path.abspath(folder) if folder else "", DOTCREW_PYTHON=python,
        DOTCREW_APP="".join(app), DOTCREW_ICON=sprites.ICO))
    sys.exit(done.returncode or print("dot-crew 바로가기를 만들었어요."))


if __name__ == "__main__":
    main(*sys.argv[1:2])
