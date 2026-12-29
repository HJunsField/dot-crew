"""처음 연결하는 노드에 SSH 열쇠를 넣는다. 새 터미널 창에서 돈다: python setup_node.py 사용자이름@주소

지문 확인(yes)과 비밀번호는 ssh가 이 창에서 직접 묻는다. 이 프로그램은 비밀번호를 보지 않는다.
"""
import os
import subprocess
import sys

import config

ADD = "umask 077; mkdir -p ~/.ssh; cat >> ~/.ssh/authorized_keys"
CHECK = ('PATH="$HOME/.local/bin:$HOME/.npm-global/bin:/usr/local/bin:$PATH"; '
         'for tool in claude codex tmux python3; do command -v $tool >/dev/null && echo "  있음 $tool" '
         '|| echo "  없음 $tool"; done')


def setup(address, run=subprocess.run):
    """성공하면 True."""
    if not config.ADDRESS.fullmatch(address):
        print("주소는 사용자이름@192.168.0.10 모양이어야 해요.")
        return False
    key = os.path.join(os.path.expanduser("~"), ".ssh", "id_ed25519")
    if not os.path.exists(key):
        os.makedirs(os.path.dirname(key), mode=0o700, exist_ok=True)
        if run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key]).returncode:
            return False
    with open(key + ".pub", "rb") as f:
        public = f.read().strip()
    print("처음이면 yes를 치고, 노드의 비밀번호를 치세요. (비밀번호는 글자가 안 보여요)\n")
    if run(["ssh", "--", address, ADD], input=b"\n" + public + b"\n").returncode:
        return False
    print("\n노드에 있는 것:")
    run(["ssh", "--", address, CHECK], stdin=subprocess.DEVNULL)
    return True


if __name__ == "__main__":
    try:
        ok = setup(sys.argv[1])
    except OSError as error:
        ok = False
        print("ssh를 실행하지 못했어요:", error)
    print("\n" + ("됐어요. dot-crew가 알아서 노드를 더합니다." if ok else "연결하지 못했어요. 위의 글을 확인하세요."))
    input("Enter를 누르면 닫혀요.")
