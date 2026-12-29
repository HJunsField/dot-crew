"""exe 묶음의 dot-crew-tool: 도우미를 골라 돌린다.  dot-crew-tool 이름 [값…]"""
import runpy
import sys

NAMES = ("setup_node", "win_send", "realwindow", "shortcut")

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in NAMES:
        sys.exit("쓰는 법: dot-crew-tool " + "|".join(NAMES))
    name = sys.argv.pop(1)
    runpy.run_module(name, run_name="__main__", alter_sys=True)
