"""파이썬으로 켰을 때와 exe(PyInstaller)로 켰을 때 달라지는 것 모음."""
import os
import sys

FROZEN = getattr(sys, "frozen", False)
HERE = os.path.dirname(os.path.abspath(__file__))  # 그림 같은 딸린 파일이 있는 곳
TOOL = "dot-crew-tool" + (".exe" if os.name == "nt" else "")  # exe 묶음의 글자 창용 실행 파일


def data_dir():
    """설정을 적는 곳. exe는 프로그램 폴더를 바꾸거나 새로 받아도 남게 사용자 폴더에 적는다."""
    if not FROZEN:
        return HERE
    base = os.environ.get("LOCALAPPDATA") if os.name == "nt" else None
    path = os.path.join(base or os.path.expanduser("~/.config"), "dot-crew")
    os.makedirs(path, exist_ok=True)
    return path


def helper(name, *args, console=False):
    """따로 도는 도우미(name.py)를 켜는 명령. console이면 글을 주고받는 창에서 돌 것."""
    if FROZEN:
        return [os.path.join(os.path.dirname(sys.executable), TOOL), name, *args]
    python = sys.executable
    if console and os.path.basename(python).lower() == "pythonw.exe":  # pythonw는 창에 글을 쓰지 못한다
        python = os.path.join(os.path.dirname(python), "python.exe")
    return [python, os.path.join(HERE, name + ".py"), *args]
