"""Codex 세션을 읽고 글을 맡긴다. 이 PC와 노드가 이 파일 하나를 같이 쓴다.

- 상태와 답: Codex가 남기는 기록 파일(~/.codex/sessions/**/rollout-*.jsonl)을 읽는다.
- 허락이나 답을 기다리는지: Codex의 백그라운드 서버(app-server)에 묻기만 한다. 서버를 켜지는 않는다.
- 글 넣기: `codex queue` 명령에 맡긴다. 설정은 고치지 않는다.

노드에서는 이 파일의 글을 SSH로 보내 `python3 -c`로 돌린다. 그래서 표준 라이브러리만 쓰고,
오래된 python3(3.6)에서도 돌게 적는다. 이 PC에서만 쓰는 것은 함수 안에서 불러온다.
기록 파일의 모양과 app-server는 약속된 것이 아니다. 모르는 모양이면 건너뛴다.
"""
import base64
import glob
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time

KEEP = 3600       # 초. 마지막으로 적힌 지 이보다 오래되면 보여 주지 않는다
WAIT_KEEP = 86400  # 초. 허락을 기다리는 세션은 이만큼까지 남긴다
QUIET = 600       # 초. 일하는 중인데 이만큼 조용하면 "모름"
TAIL = 4_000_000  # 처음 볼 때 파일 끝에서 읽는 크기
LONGEST = 30_000  # 바이트. 한 번에 넣을 수 있는 글. Windows의 명령줄 한도 안
ASK = 4           # 초. 백그라운드 서버의 답을 기다리는 시간
LIMIT = 30        # 초. codex queue를 기다리는 시간
MARK = "codex:"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
WAITS = {"waitingOnApproval": "허락을 기다려요", "waitingOnUserInput": "답을 기다려요"}
# 기록의 이름 -> 훅의 상태 이름 (sessions.Tracker가 같은 규칙으로 "다 했어요"를 정한다)
TURNS = {"task_started": "busy", "turn_started": "busy", "task_complete": "done", "turn_complete": "done",
         "turn_aborted": "idle"}

_seen = {}  # 경로 -> [머리말, 읽은 크기, 마지막 턴 (상태, 시각)]


def home():
    return os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")


def command():
    """codex를 켜는 명령 (목록). 못 찾으면 None.

    Windows에 npm으로 깔면 codex.cmd인데, .cmd에 글을 넘기면 cmd.exe가 &나 |를 명령으로 읽는다.
    그래서 그 안에서 부르는 node와 codex.js를 직접 켠다.
    """
    more = ""
    # 앱 메뉴나 SSH로 켜면, 또는 깐 직후에는 PATH에 없을 수 있는 자리
    places = ["~/.local/bin", "~/.npm-global/bin"]
    if os.name == "nt":
        places = [os.path.join(os.environ.get("APPDATA", "~"), "npm"),  # npm으로 깐 것, 공식 설치로 깐 것
                  os.path.join(os.environ.get("LOCALAPPDATA", "~"), "Programs", "OpenAI", "Codex", "bin")]
    more = "".join(os.pathsep + os.path.expanduser(p) for p in places)
    found = shutil.which("codex", path=os.environ.get("PATH", os.defpath) + more)
    if not found or not found.lower().endswith((".cmd", ".bat", ".ps1")):
        return [found] if found else None
    folder = os.path.dirname(found)
    script = os.path.join(folder, "node_modules", "@openai", "codex", "bin", "codex.js")
    node = shutil.which("node", path=folder + os.pathsep + os.environ.get("PATH", os.defpath))
    if node and node.lower().endswith(".exe") and os.path.isfile(script):
        return [node, script]
    return None


def queue_text(talk, text):
    """그 대화에 글을 맡긴다. 성공하면 "", 못 했으면 sender.WHY_NOT의 이름.

    글은 셸을 거치지 않고 인자 하나로 간다. 성공은 "맡겼다"는 뜻이다.
    """
    start = command()
    if not start:
        return "no-codex"
    if len(text.encode("utf-8")) > LONGEST:
        return "too-long"  # 명령줄에 담을 수 있는 길이가 있다
    try:
        done = subprocess.run(start + ["queue", "--thread", _plain(talk), "--message=" + text],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=LIMIT, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        return "no-answer"
    except OSError:
        return "no-codex"
    return "" if done.returncode == 0 else "queue-failed"


def _plain(talk):
    return talk[len(MARK):] if talk.startswith(MARK) else talk


# ---- 백그라운드 서버에 묻기 (웹소켓을 `codex app-server proxy`에 태운다) ----

def attention(talks):
    """{세션 번호: 기다리는 까닭 또는 ""}. 백그라운드 서버가 지금 쥐고 있는 세션만 담긴다.

    서버가 없으면 (codex --no-daemon, 옛 버전) 빈 값이다.
    """
    start = command()
    if not start or not talks:
        return {}
    try:
        server = subprocess.Popen(start + ["app-server", "proxy"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    except OSError:
        return {}
    alarm = threading.Timer(ASK, server.kill)  # 답이 없으면 끊어서 읽기를 끝낸다
    alarm.start()
    try:
        return _talk_to(server.stdin, server.stdout, talks)
    except (OSError, EOFError, ValueError, KeyError, TypeError, AttributeError):
        return {}
    finally:
        alarm.cancel()
        server.kill()
        server.wait()
        for pipe in server.stdin, server.stdout:
            try:
                pipe.close()
            except OSError:
                pass


def _talk_to(out, back, talks):
    def take(size):
        data = back.read(size)
        if len(data) != size:
            raise EOFError
        return data

    def send(message):
        data, mask = json.dumps(message).encode(), os.urandom(4)
        size = len(data)
        head = bytes([0x81, 0x80 | size]) if size < 126 else bytes([0x81, 0x80 | 126]) + struct.pack(">H", size)
        out.write(head + mask + bytes(c ^ mask[i % 4] for i, c in enumerate(data)))
        out.flush()

    def call(number, method, params):
        send({"id": number, "method": method, "params": params})
        while True:
            first, second = take(2)
            size = second & 127
            if size == 126:
                size = struct.unpack(">H", take(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", take(8))[0]
            if size > TAIL:
                raise ValueError("너무 큰 답")
            data = take(size)
            if first & 15 != 1:
                continue
            reply = json.loads(data.decode("utf-8"))
            if reply.get("id") == number and "method" not in reply:
                return reply["result"]

    key = base64.b64encode(os.urandom(16)).decode()
    out.write(("GET / HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: " + key + "\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
    out.flush()
    greeting = b""
    while not greeting.endswith(b"\r\n\r\n") and len(greeting) < 4096:
        greeting += take(1)
    if b" 101 " not in greeting.split(b"\r\n")[0]:
        raise ValueError("웹소켓이 아니다")
    call(1, "initialize", {"clientInfo": {"name": "dot-crew", "version": "1"}})
    send({"method": "initialized"})
    loaded = set(call(2, "thread/loaded/list", {})["data"])
    found = {}
    for number, talk in enumerate((t for t in talks if t in loaded), 3):
        status = call(number, "thread/read", {"threadId": talk})["thread"]["status"]
        flags = status.get("activeFlags") or []
        found[talk] = next((WAITS[f] for f in flags if f in WAITS), "")
    return found


# ---- 기록 파일 ----

def _files():
    return glob.glob(os.path.join(glob.escape(home()), "sessions", "*", "*", "*", "rollout-*.jsonl"))


def _head(path):
    """첫 줄의 (세션 번호, 폴더). 하위 작업자나 모르는 모양이면 None."""
    with open(path, "rb") as f:
        first = f.readline(TAIL)
    if not first.endswith(b"\n"):
        raise OSError("아직 적는 중")
    try:
        line = json.loads(first.decode("utf-8"))
        meta = line["payload"]
        if line["type"] != "session_meta" or isinstance(meta.get("source"), dict):
            return None
        if not isinstance(meta["id"], str) or not isinstance(meta["cwd"], str):
            return None
        return meta["id"], meta["cwd"]
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def _events(data):
    """기록 조각에서 턴의 (상태, 시각 글, 내용)을 앞에서부터."""
    for line in data.split(b"\n"):
        if b"task_" not in line and b"turn_" not in line:
            continue
        try:
            entry = json.loads(line.decode("utf-8"))
            event = entry["payload"]
            if entry["type"] != "event_msg" or event["type"] not in TURNS:
                continue
            state = TURNS[event["type"]]
            if state == "done" and event.get("error"):
                state = "failed"
            yield state, str(entry["timestamp"]), event
        except (ValueError, KeyError, TypeError, AttributeError):
            continue  # 잘린 줄이거나 다른 줄


def _turn(path, known, size):
    """새로 적힌 부분만 읽어 마지막 턴을 고친다."""
    start = known[1] if 0 < known[1] <= size else max(0, size - TAIL)
    with open(path, "rb") as f:
        f.seek(start)
        data = f.read(size - start)
    whole = data.rfind(b"\n") + 1  # 적는 중인 줄은 다음에 읽는다
    for state, when, _ in _events(data[:whole]):
        known[2] = state, when
    known[1] = start + whole


def snapshot():
    """보여 줄 세션들: id, cwd, state, detail, turn, live(백그라운드 서버가 쥐고 있어 붙을 수 있다)."""
    newest, now = {}, time.time()
    for path in _files():
        try:
            info = os.stat(path)
            age = now - info.st_mtime
            if age > WAIT_KEEP:
                continue
            known = _seen.get(path)
            if known is None:
                known = _seen[path] = [_head(path), 0, ()]
            if known[0] is None:
                continue
            _turn(path, known, info.st_size)
        except OSError:
            continue  # 막 지워지거나 적는 중이면 다음에 읽는다
        talk, cwd = known[0]
        if talk not in newest or info.st_mtime > newest[talk][0]:  # 되돌린 대화는 파일이 여럿이다
            newest[talk] = info.st_mtime, age, cwd, known[2]
    live = attention(list(newest))
    found = []
    for talk, (_, age, cwd, turn) in newest.items():
        waiting = live.get(talk, "")
        if age > KEEP and not waiting:
            continue
        state, detail = "idle", ""
        if waiting:
            state, detail = "waiting", waiting
        elif turn[:1] == ("busy",):
            state = "busy"
            if age > QUIET and talk not in live:
                state, detail = "unknown", "Codex가 오래 조용해요"
        found.append({"id": talk, "cwd": cwd, "state": state, "detail": detail, "turn": list(turn),
                      "live": talk in live})
    return found


def answers_of(talk):
    """([(답, 시각 글)], 마지막 턴에 아직 답이 없는가). 읽지 못하면 LookupError."""
    mine = []
    for path in _files():
        try:
            head = _head(path)
            if head and head[0] == _plain(talk):
                mine.append((os.path.getmtime(path), path))
        except OSError:
            continue
    if not mine:
        raise LookupError("Codex 기록 파일이 없어요")
    path = max(mine)[1]
    with open(path, "rb") as f:
        f.seek(max(0, os.path.getsize(path) - TAIL))
        data = f.read()
    done, unanswered = [], False
    for state, when, event in _events(data):
        text = event.get("last_agent_message")
        unanswered = True
        if state in ("done", "failed") and isinstance(text, str) and text:
            done.append((text, when))
            unanswered = False
    return done, unanswered


# ---- 창에서 부르는 것 ----

# 노드에서 이 파일을 돌린다. $1 = 이 파일의 글, $2 = 할 일, $3 = 세션 번호
REMOTE = ('PATH="$HOME/.local/bin:$HOME/.npm-global/bin:/usr/local/bin:$PATH"; export PYTHONIOENCODING=utf-8; '
          '[ -d "${CODEX_HOME:-$HOME/.codex}/sessions" ] || { echo "{}"; exit 0; }; '
          'exec python3 -c "$1" "$2" "$3"')


def _on(node, verb, talk="", data=b""):
    """노드에 시키고 답(dict)을 받는다. 접속을 못 하면 ProbeError, 답이 이상하면 ValueError."""
    with open(os.path.splitext(os.path.abspath(__file__))[0] + ".py", encoding="utf-8") as f:
        source = f.read()
    reply = json.loads(node.run(REMOTE, source, verb, _plain(talk), data=data))
    if not isinstance(reply, dict):
        raise ValueError("모르는 답")
    return reply


def look(machine, node=None):
    """최근에 움직인 Codex 세션들 (sessions.Session). node가 None이면 이 PC."""
    import sessions

    rows = snapshot() if node is None else _on(node, "look").get("sessions", [])
    return [sessions.Session(machine, MARK + r["id"], r["state"], r["cwd"], detail=r["detail"], turn=tuple(r["turn"]),
                             block="codex" if r["live"] else "codex-solo", talk=MARK + r["id"]) for r in rows]


def read(talk, node=None):
    """끝난 답들. 사용자가 캐릭터를 누를 때만 부른다."""
    from datetime import datetime

    import answers

    try:
        if node is None:
            done, unanswered = answers_of(talk)
        else:
            reply = _on(node, "read", talk)
            if "answers" not in reply:
                raise LookupError(reply.get("error") or "Codex 기록 파일이 없어요")
            done, unanswered = reply["answers"], reply["unanswered"]
        reading = answers.Reading(now=time.time())
        reading.unanswered = unanswered
        reading.answers = [(text, datetime.strptime(when.replace("Z", "+0000").replace("+00:00", "+0000"),
                                                    "%Y-%m-%dT%H:%M:%S.%f%z").timestamp()) for text, when in done]
    except LookupError as error:
        raise answers.Unreadable(str(error))
    except ValueError:
        raise answers.Unreadable("모르는 모양의 기록이에요")
    return reading


def queue(talk, text, node=None):
    if node is None:
        return queue_text(talk, text)
    try:
        return _on(node, "queue", talk, data=text.encode("utf-8")).get("why", "no-codex")
    except ValueError:
        return "no-answer"


def _main(verb, talk):
    """노드에서. 답은 JSON 한 덩어리다."""
    if verb == "look":
        reply = {"sessions": snapshot()}
    elif verb == "read":
        try:
            done, unanswered = answers_of(talk)
            reply = {"answers": done, "unanswered": unanswered}
        except (LookupError, OSError) as error:
            reply = {"error": str(error)}
    else:
        reply = {"why": queue_text(talk, sys.stdin.buffer.read().decode("utf-8", "replace"))}
    sys.stdout.write(json.dumps(reply))


if __name__ == "__main__":
    _main(sys.argv[1], sys.argv[2])
