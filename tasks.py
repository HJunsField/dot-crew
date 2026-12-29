"""작업 창의 지시를 그 컴퓨터의 Claude Code나 Codex에 화면 없이 시킨다.

지시 하나에 프로세스 하나(claude -p, codex exec)이고, 같은 대화 번호로 이어 간다. 지시는 stdin으로만 넘긴다.
"""
import json
import os
import re
import shlex
import signal
import subprocess
import threading

import connect
import sessions

# 권한: 화면 없이 도는 도구는 허락을 물을 수 없어서, 시작할 때 정한다
MODES = {
    "claude": {
        "읽기만": (["--permission-mode", "plan"], "파일을 바꾸지 않고 읽고 계획만 해요."),
        "파일 수정": (["--permission-mode", "acceptEdits"], "파일은 고치고, 허락이 필요한 명령은 거절돼요."),
        "명령까지": (["--permission-mode", "acceptEdits", "--allowedTools=Bash,WebFetch,WebSearch"],
                 "명령 실행과 인터넷 접속까지 묻지 않고 해요."),
    },
    "codex": {
        "읽기만": (["-s", "read-only"], "파일을 바꾸지 않고 읽기만 해요."),
        "파일 수정": (["-s", "workspace-write"], "작업 폴더 안에서 고치고 명령해요. 밖과 인터넷은 막혀요."),
        "명령까지": (["-s", "danger-full-access"], "샌드박스 없이 무엇이든 묻지 않고 해요."),
    },
}
DEFAULT_MODE = "파일 수정"
ID = re.compile(r"[0-9A-Za-z][0-9A-Za-z-]*")
MISSING, NO_FOLDER = "@dot-crew:missing", "@dot-crew:nofolder"
# 노드에서 도는 스크립트. $1 = 지시의 바이트 수, $2 = 폴더, $3 = 도구, 나머지 = 도구에 줄 인자.
# 이쪽에서 stdin을 닫으면([중지], 창 끄기, 연결 끊김) 도구와 그것이 켠 명령까지 끝낸다.
REMOTE = r'''PATH="$HOME/.local/bin:$HOME/.npm-global/bin:/usr/local/bin:$PATH"
size=$1 folder=$2 tool=$3; shift 3
command -v "$tool" >/dev/null 2>&1 || { echo @dot-crew:missing; exit 127; }
case "$folder" in "~") folder=$HOME ;; "~/"*) folder=$HOME/${folder#??} ;; esac
cd -- "$folder" 2>/dev/null || { echo @dot-crew:nofolder; exit 1; }
prompt=$(mktemp) || exit 1
trap 'rm -f "$prompt"' EXIT
head -c "$size" >"$prompt"
exec 3<&0
if command -v setsid >/dev/null 2>&1; then setsid "$tool" "$@" <"$prompt" & else "$tool" "$@" <"$prompt" & fi
pid=$!
(cat <&3; kill -TERM "-$pid" || kill "$pid") >/dev/null 2>&1 &
watch=$!
wait "$pid"; code=$?
kill "$watch" 2>/dev/null
exit $code'''


def arguments(tool, mode, session=""):
    flags = MODES[tool][mode][0]
    if session and not ID.fullmatch(session):
        session = ""
    if tool == "claude":
        return ["-p", "--output-format", "stream-json", "--verbose", *flags,
                *(["--resume", session] if session else [])]
    return ["exec", "--json", "--skip-git-repo-check", *flags, *(["resume", session] if session else []), "-"]


def read(tool, event):
    """도구가 낸 JSON 한 줄 → (대화 번호 또는 "", 보여 줄 [(종류, 글)])."""
    kind, out = event.get("type"), []
    if tool == "claude":
        if kind == "assistant":
            for part in event.get("message", {}).get("content", []):
                if part.get("type") == "text" and part.get("text", "").strip():
                    out.append(("answer", part["text"].strip()))
                elif part.get("type") == "tool_use":
                    given = part.get("input", {})
                    what = given.get("command") or given.get("file_path") or given.get("pattern") or ""
                    out.append(("tool", f"{part.get('name', '')} {what}".strip()))
        elif kind == "result":
            if event.get("is_error"):
                out.append(("error", str(event.get("result") or event.get("subtype") or "실패했어요")))
            denied = sorted({d.get("tool_name", "") for d in event.get("permission_denials") or []})
            if denied:
                out.append(("error", f"권한이 없어 못 한 일이 있어요 ({', '.join(denied)}). "
                                     "필요하면 권한을 바꾸고 다시 시키세요."))
        return event.get("session_id", ""), out
    item = event.get("item", {})
    if kind == "item.completed" and item.get("type") == "agent_message":
        out.append(("answer", item.get("text", "").strip()))
    elif kind == "item.started" and item.get("type") == "command_execution":
        out.append(("tool", item.get("command", "")))
    elif kind == "item.completed" and item.get("type") == "file_change":
        out.extend(("tool", f"{c.get('kind', '')} {c.get('path', '')}") for c in item.get("changes", []))
    elif kind == "turn.failed":
        out.append(("error", event.get("error", {}).get("message", "실패했어요")))
    return event.get("thread_id", ""), out


class Talk:
    """컴퓨터 하나의 도구 하나와 나누는 대화. 창을 닫아도 남고, 읽는 일은 스레드가 한다."""

    def __init__(self, tool, address=None):
        self.tool, self.address = tool, address  # 주소가 None이면 이 PC
        self.lines = []     # (종류, 글). 창은 늘어난 만큼만 읽어 간다
        self.session = self.folder = ""
        self.process = None
        self.running = self.stopping = self.missing = False
        self.round = 0      # [새 대화]를 누를 때마다 는다

    def clear(self):
        self.lines, self.session, self.round = [], "", self.round + 1

    def send(self, prompt, folder, mode):
        """지시 하나를 시작한다. 이미 도는 중이면 False."""
        if self.running or not prompt.strip():
            return False
        folder = folder.strip() or "~"
        if self.session and folder != self.folder:  # 대화는 폴더에 묶여 있다
            self.session = ""
            self.lines.append(("info", "폴더가 바뀌어 새 대화로 시작해요."))
        self.folder = folder
        self.lines.append(("me", prompt.strip()))
        self.running, self.stopping, self.missing = True, False, False
        threading.Thread(target=self._run, args=(prompt.encode("utf-8"), folder, mode), daemon=True).start()
        return True

    def _start(self, size, folder, mode):
        args = arguments(self.tool, mode, self.session)
        options = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if sessions.WINDOWS:
            options["creationflags"] = sessions.NO_WINDOW
        if self.address:
            remote = shlex.join(["sh", "-c", REMOTE, "dot-crew", str(size), folder, self.tool, *args])
            return subprocess.Popen(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "--",
                                     self.address, remote], **options)
        base = connect.found(self.tool)
        if not base:
            self.missing = True
            raise OSError(f"{connect.NAMES[self.tool]}가 이 PC에 없어요.")
        where = os.path.expanduser(folder)
        if not os.path.isdir(where):
            raise OSError(f"폴더가 없어요: {folder}")
        if not sessions.WINDOWS:
            options["start_new_session"] = True  # [중지]가 도구가 켠 명령까지 끝내게
        return subprocess.Popen([*base, *args], cwd=where, **options)

    def _run(self, prompt, folder, mode):
        other, failed, code = [], False, 1
        mine = self.round
        try:
            self.process = process = self._start(len(prompt), folder, mode)
            try:
                process.stdin.write(prompt)
                process.stdin.flush()
                if not self.address:
                    process.stdin.close()  # 노드의 것은 [중지]를 알리려고 끝까지 열어 둔다
            except OSError:
                pass  # 시작하자마자 죽었다. 까닭은 출력에 있다
            for raw in process.stdout:
                line = raw.decode("utf-8", "replace").strip()
                if line == MISSING:
                    self.missing = True
                    other.append(f"{connect.NAMES[self.tool]}가 그 PC에 없어요.")
                    continue
                if line == NO_FOLDER:
                    other.append(f"폴더가 없어요: {folder}")
                    continue
                try:
                    event = json.loads(line)
                    session, found = read(self.tool, event)
                except (ValueError, AttributeError, TypeError):
                    if line:
                        other.append(line)
                    continue
                if mine == self.round:
                    self.session = session or self.session
                    self.lines.extend(found)
                failed |= any(kind == "error" for kind, _ in found)
            code = process.wait()
        except OSError as error:
            other.append(str(error))
        finally:
            if self.process and self.process.stdin and not self.process.stdin.closed:
                try:
                    self.process.stdin.close()
                except OSError:
                    pass
            if mine == self.round:
                if self.stopping:
                    self.lines.append(("info", "중지했어요."))
                elif code and not failed:
                    self.lines.append(("error", "\n".join(other[-6:]) or f"실패했어요 (종료 코드 {code})"))
                else:
                    self.lines.append(("info", "끝났어요."))
            self.process, self.running = None, False

    def stop(self):
        process = self.process
        if not process:
            return
        self.stopping = True
        try:
            if self.address:
                process.stdin.close()  # 노드의 스크립트가 도구를 끝낸다
                threading.Timer(3, process.kill).start()
            elif sessions.WINDOWS:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True,
                               creationflags=sessions.NO_WINDOW)
            else:
                os.killpg(process.pid, signal.SIGTERM)
        except OSError:
            pass  # 막 끝났다
