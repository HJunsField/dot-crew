"""Claude 앱(데스크톱)의 Code 탭 세션을 읽는다. `claude` 명령을 따로 깔지 않은 PC에서도 보인다.

대화 기록 파일(~/.claude/projects/*/세션번호.jsonl)의 끝만 읽는다. 아무것도 켜거나 고치지 않는다.
보기만 된다: 상태, 마지막 답. 허락을 기다리는 것은 기록으로 알 수 없어 "일하는 중"이다.
claude.ai의 채팅은 이 PC에 파일이 없어 나오지 않는다. 기록의 모양은 약속된 것이 아니다.
"""
import glob
import json
import os
import time

import sessions

KEEP = 3600       # 초. 마지막으로 적힌 지 이보다 오래되면 보여 주지 않는다
QUIET = 600       # 초. 일하는 중인데 이만큼 조용하면 "모름"
TAIL = 4_000_000  # 파일 끝에서 읽는 크기
ASKS = {"AskUserQuestion": "답을 기다려요", "ExitPlanMode": "계획을 봐 달래요"}

_seen = {}  # 경로 -> ((바뀐 시각, 크기), 읽은 것)


def _last(path, size):
    """(cwd, 켠 곳, 상태, 까닭, 시각 글). 대화가 없거나 모르는 모양이면 None."""
    with open(path, "rb") as f:
        f.seek(max(0, size - TAIL))
        lines = f.read().split(b"\n")
    for line in reversed(lines):
        if b'"user"' not in line and b'"assistant"' not in line:
            continue
        try:
            entry = json.loads(line.decode("utf-8"))
            if entry["type"] not in ("user", "assistant") or entry.get("isSidechain") or entry.get("isMeta"):
                continue
            message = entry["message"]
            content = message["content"]
            blocks = content if isinstance(content, list) else [{"type": "text", "text": content}]
            words = "".join(str(b.get("text", "")) for b in blocks if b.get("type") == "text")
            state, detail = "busy", ""
            if entry["type"] == "user":
                if words.startswith(("<command-", "<local-command")):
                    continue  # 앱 안의 명령. 일을 시킨 것이 아니다
                if words.startswith("[Request interrupted"):
                    state = "idle"
            else:
                asks = [ASKS[b["name"]] for b in blocks if b.get("type") == "tool_use" and b.get("name") in ASKS]
                if asks:
                    state, detail = "waiting", asks[0]
                elif message.get("stop_reason") not in (None, "tool_use"):
                    state = "done"
            return str(entry["cwd"]), str(entry.get("entrypoint", "")), state, detail, str(entry["timestamp"])
        except (ValueError, KeyError, TypeError, AttributeError):
            continue  # 잘린 줄이거나 다른 줄
    return None


def look(machine, known, cli):
    """최근에 움직인 앱 세션들. known은 claude agents가 이미 알려 준 세션 번호들.

    cli(claude 명령이 있음)면 터미널에서 켠 것은 claude agents에 맡기고 다른 곳에서 켠 것만 본다.
    """
    found, now = [], time.time()
    for path in glob.glob(os.path.join(os.path.expanduser("~"), ".claude", "projects", "*", "*.jsonl")):
        talk = os.path.basename(path)[:-6]
        if talk in known or talk.startswith("agent-"):
            continue
        try:
            info = os.stat(path)
            age = now - info.st_mtime
            if age > KEEP:
                continue
            stamp = info.st_mtime_ns, info.st_size
            if _seen.get(path, (None,))[0] != stamp:
                _seen[path] = stamp, _last(path, info.st_size)
        except OSError:
            continue
        last = _seen[path][1]
        if not last:
            continue
        cwd, where, state, detail, when = last
        if where.startswith("sdk") or (cli and where in ("", "cli")):
            continue  # 프로그램이 부른 것과, 끝난 터미널 세션은 빼고
        turn = (("done" if state == "done" else "idle" if state == "idle" else "busy"), when)
        if state == "done":
            state = "idle"
        if state == "busy" and age > QUIET:
            state, detail = "unknown", "앱이 오래 조용해요"
        found.append(sessions.Session(machine, "app:" + talk, state, cwd, detail=detail, turn=turn, block="app",
                                      talk=talk))
    return found
