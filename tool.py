"""exe 묶음의 dot-crew-tool: 도우미를 골라 돌린다.  dot-crew-tool 이름 [값…]"""
import runpy
import sys

NAMES = ("setup_node", "win_send", "realwindow", "shortcut")

def check():
    """묶음에 빠진 것이 없는지 본다. build.py가 만든 뒤 바로 부른다."""
    import ssl  # noqa: F401
    import tkinter  # noqa: F401

    import remote  # noqa: F401  (asyncssh와 그것이 쓰는 암호 부품)
    print("OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        sys.exit(check())
    if len(sys.argv) < 2 or sys.argv[1] not in NAMES:
        sys.exit("쓰는 법: dot-crew-tool " + "|".join(NAMES))
    name = sys.argv.pop(1)
    runpy.run_module(name, run_name="__main__", alter_sys=True)
