"""진짜 노드 없이 창을 구경한다: python tests/demo.py"""
import importlib.machinery
import importlib.util
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import config  # noqa: E402
import fake_node  # noqa: E402

config.CONFIG, config.WINDOW = (os.path.join(tempfile.mkdtemp(), n) for n in ("config.json", "window.json"))


def load_app():
    path = os.path.join(os.path.dirname(HERE), "dotcrew.pyw")
    loader = importlib.machinery.SourceFileLoader("dotcrew", path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("dotcrew", loader))
    loader.exec_module(module)
    return module


def nodes(kinds):
    fake_node.start()
    return [{"name": f"node-{kind}", "ssh": f"{kind}@127.0.0.1"} for kind in kinds]


if __name__ == "__main__":
    dotcrew = load_app()
    dotcrew.ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)
    dotcrew.App({"vms": nodes(sys.argv[1:] or ["ok", "hook", "slow", "cut", "down"])}).root.mainloop()
