"""이 PC의 Codex 세션을 읽는다. Codex가 남기는 기록 파일(~/.codex/sessions/**/rollout-*.jsonl)만 읽는다.

프로세스를 새로 켜지도, 설정을 고치지도, 글을 넣지도 않는다.
기록에는 턴의 시작, 끝, 중단이 남고 허락을 기다리는 것은 남지 않는다. 그래서 그때도 "일하는 중"이다.
창을 닫은 것도 알 수 없어서, 기록이 KEEP초 동안 그대로면 목록에서 뺀다.
이 파일의 모양은 약속된 것이 아니다. 모르는 모양이면 그 세션을 건너뛴다.
"""
import glob
import json
import os
import time
from datetime import datetime

import answers
import sessions

KEEP = 3600       # 초. 마지막으로 적힌 지 이보다 오래되면 보여 주지 않는다
QUIET = 600       # 초. 일하는 중인데 이만큼 조용하면 "모름"
TAIL = 4_000_000  # 처음 볼 때 파일 끝에서 읽는 크기
MARK = "codex:"
# 기록의 이름 -> 훅의 상태 이름 (sessions.Tracker가 같은 규칙으로 "다 했어요"를 정한다)
TURNS = {"task_started": "busy", "turn_started": "busy", "task_complete": "done", "turn_complete": "done",
         "turn_aborted": "idle"}

_seen = {}  # 경로 -> [머리말, 읽은 크기, 마지막 턴 (상태, 시각)]


def home():
    return os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")


def _files():
    return glob.glob(os.path.join(glob.escape(home()), "sessions", "*", "*", "*", "rollout-*.jsonl"))


def _head(path):
    """첫 줄의 (세션 번호, 폴더). 하위 작업자나 모르는 모양이면 None."""
    with open(path, "rb") as f:
        first = f.readline(TAIL)
    if not first.endswith(b"\n"):
        raise OSError("아직 적는 중")
    try:
        line = json.loads(first)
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
            entry = json.loads(line)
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


def look(machine):
    """최근에 움직인 Codex 세션들."""
    found, now = {}, time.time()
    for path in _files():
        try:
            info = os.stat(path)
            age = now - info.st_mtime
            if age > KEEP:
                continue
            known = _seen.get(path)
            if known is None:
                known = _seen[path] = [_head(path), 0, ()]
            if known[0] is None:
                continue
            _turn(path, known, info.st_size)
        except OSError:
            continue  # 막 지워지거나 적는 중이면 다음에 읽는다
        (talk, cwd), turn = known[0], known[2]
        state, detail = "idle", ""
        if turn[:1] == ("busy",):
            state = "busy"
            if age > QUIET:
                state, detail = "unknown", "Codex가 오래 조용해요"
        key = MARK + talk
        if key not in found or info.st_mtime > found[key][0]:  # 되돌린 대화는 파일이 여럿이다
            found[key] = info.st_mtime, sessions.Session(machine, key, state, cwd, detail=detail, turn=turn,
                                                         block="codex", talk=key)
    return [s for _, s in found.values()]


def read(talk):
    """끝난 답들. 사용자가 캐릭터를 누를 때만 부른다."""
    want = talk.removeprefix(MARK)
    mine = []
    for path in _files():
        try:
            head = _head(path)
            if head and head[0] == want:
                mine.append((os.path.getmtime(path), path))
        except OSError:
            continue
    if not mine:
        raise answers.Unreadable("Codex 기록 파일이 없어요")
    path = max(mine)[1]
    with open(path, "rb") as f:
        f.seek(max(0, os.path.getsize(path) - TAIL))
        data = f.read()
    reading = answers.Reading(now=time.time())
    for state, when, event in _events(data):
        text = event.get("last_agent_message")
        reading.unanswered = True
        if state in ("done", "failed") and isinstance(text, str) and text:
            try:
                reading.answers.append((text, datetime.fromisoformat(when.replace("Z", "+00:00")).timestamp()))
            except ValueError:
                raise answers.Unreadable("모르는 모양의 기록이에요")
            reading.unanswered = False
    return reading
