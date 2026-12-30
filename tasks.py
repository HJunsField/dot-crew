"""작업 창의 지시를 그 컴퓨터의 Claude Code나 Codex에 화면 없이 시킨다.

지시 하나에 프로세스 하나이고, 같은 대화 번호로 이어 간다. 둘 다 stdin/stdout으로 JSON을 주고받아서
(claude -p의 stream-json, codex app-server), 허락이 필요하면 도구가 물어오고 창의 [허락]/[거절]로 답한다.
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

# 권한: 어디까지를 묻지 않고 하는가. 그 밖의 일은 창에서 묻는다
MODES = {
    "claude": {
        "읽기만": (["--permission-mode", "plan"], "파일을 바꾸지 않고 읽고 계획만 해요."),
        "파일 수정": (["--permission-mode", "acceptEdits"], "파일은 바로 고치고, 허락이 필요한 명령은 여기서 물어요."),
        "명령까지": (["--permission-mode", "acceptEdits", "--allowedTools=Bash,WebFetch,WebSearch"],
                 "명령 실행과 인터넷 접속까지 묻지 않고 해요."),
    },
    "codex": {
        "읽기만": ({"sandbox": "read-only", "approvalPolicy": "never"}, "파일을 바꾸지 않고 읽기만 해요."),
        "파일 수정": ({"sandbox": "workspace-write", "approvalPolicy": "on-request"},
                  "작업 폴더 안은 바로 하고, 밖이나 인터넷이 필요하면 여기서 물어요."),
        "명령까지": ({"sandbox": "danger-full-access", "approvalPolicy": "never"}, "샌드박스 없이 무엇이든 묻지 않고 해요."),
    },
}
DEFAULT_MODE = "파일 수정"
ID = re.compile(r"[0-9A-Za-z][0-9A-Za-z-]*")
MISSING, NO_FOLDER = "@dot-crew:missing", "@dot-crew:nofolder"
# 노드에서 도는 스크립트. $1 = 폴더, $2 = 도구, 나머지 = 도구에 줄 인자. 이쪽의 stdin을 fifo로 도구에 넘긴다.
# 이쪽에서 stdin을 닫으면(끝남, [중지], 창 끄기, 연결 끊김) 잠깐 기다린 뒤 도구와 그것이 켠 명령까지 끝낸다.
REMOTE = r'''PATH="$HOME/.local/bin:$HOME/.npm-global/bin:/usr/local/bin:$PATH"
folder=$1 tool=$2; shift 2
command -v "$tool" >/dev/null 2>&1 || { echo @dot-crew:missing; exit 127; }
case "$folder" in "~") folder=$HOME ;; "~/"*) folder=$HOME/${folder#??} ;; esac
cd -- "$folder" 2>/dev/null || { echo @dot-crew:nofolder; exit 1; }
pipes=$(mktemp -d) || exit 1
trap 'rm -rf "$pipes"' EXIT
mkfifo "$pipes/in" || exit 1
exec 3<&0
if command -v setsid >/dev/null 2>&1; then setsid "$tool" "$@" <"$pipes/in" & else "$tool" "$@" <"$pipes/in" & fi
pid=$!
(cat <&3 >"$pipes/in"; sleep 2; kill -TERM "-$pid" || kill "$pid") >/dev/null 2>&1 &
watch=$!
wait "$pid"; code=$?
kill "$watch" 2>/dev/null
exit $code'''


class Claude:
    """claude -p의 stream-json. 허락은 can_use_tool로 물어온다."""

    def __init__(self, mode, session, prompt, folder):
        self.mode, self.prompt = mode, prompt
        self.args = ["-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                     "--permission-prompt-tool", "stdio", *MODES["claude"][mode][0],
                     *(["--resume", session] if ID.fullmatch(session) else [])]
        self.session, self.done = "", False
        self.out, self.send, self.asks = [], [], []  # 보여 줄 것, 도구에 보낼 것, (물음, 답 만들기)

    def start(self):
        self.send.append({"type": "user", "message": {"role": "user", "content": self.prompt}})

    def read(self, event):
        kind = event.get("type")
        self.session = event.get("session_id") or self.session
        if kind == "assistant":
            for part in event.get("message", {}).get("content", []):
                if part.get("type") == "text" and part.get("text", "").strip():
                    self.out.append(("answer", part["text"].strip()))
                elif part.get("type") == "tool_use":
                    self.out.append(("tool", describe(part.get("name", ""), part.get("input", {}))))
        elif kind == "control_request":
            self._asked(event)
        elif kind == "result":
            self.done = True
            if event.get("is_error"):
                self.out.append(("error", str(event.get("result") or event.get("subtype") or "실패했어요")))

    def _asked(self, event):
        request, number = event.get("request", {}), event.get("request_id")

        def reply(response):
            return {"type": "control_response",
                    "response": {"subtype": "success", "request_id": number, "response": response}}
        if request.get("subtype") != "can_use_tool":
            self.send.append({"type": "control_response", "response": {
                "subtype": "error", "request_id": number, "error": "dot-crew does not support this"}})
            return
        name, given = request.get("tool_name", ""), request.get("input", {})

        def answer(yes):
            return reply({"behavior": "allow", "updatedInput": given} if yes else
                         {"behavior": "deny", "message": "사용자가 거절했어요."})
        if name == "AskUserQuestion":  # 고르는 물음은 받을 곳이 없다. 글로 묻게 한다
            self.send.append(reply({"behavior": "deny", "message": "선택 창을 띄울 수 없어요. 답변에 글로 물어보세요."}))
        elif self.mode == "읽기만":
            self.send.append(answer(False))
        else:
            self.asks.append((describe(name, given), answer))


def describe(name, given):
    what = given.get("command") or given.get("file_path") or given.get("url") or given.get("pattern") or ""
    return f"{name} {what}".strip()


class Codex:
    """codex app-server의 JSON-RPC. 허락은 서버가 거꾸로 보내는 요청이다."""

    def __init__(self, mode, session, prompt, folder):
        self.settings, self.prompt, self.folder = MODES["codex"][mode][0], prompt, folder
        self.resume = session if ID.fullmatch(session) else ""
        self.args = ["app-server"]
        self.session, self.done = "", False
        self.out, self.send, self.asks = [], [], []

    def start(self):
        self.send.append({"id": 1, "method": "initialize",
                          "params": {"clientInfo": {"name": "dot-crew", "title": "dot-crew", "version": "1"}}})

    def read(self, event):
        method, number, params = event.get("method"), event.get("id"), event.get("params") or {}
        if "error" in event and number == 2 and not method:  # account/read를 모르는 옛 Codex는 그냥 시작한다
            self._begin()
        elif "error" in event and number == 3 and self.resume and "active writer" in event["error"].get("message", ""):
            self._fork()  # 터미널이나 Codex 앱이 그 대화를 붙잡고 있으면 고쳐 쓸 수 없다. 갈라 받아 잇는다
        elif method and number is not None:
            self._asked(method, number, params)
        elif method == "item/started" and params.get("item", {}).get("type") == "commandExecution":
            self.out.append(("tool", params["item"].get("command", "")))
        elif method == "item/completed":
            item = params.get("item", {})
            if item.get("type") == "agentMessage" and item.get("text", "").strip():
                self.out.append(("answer", item["text"].strip()))
            elif item.get("type") == "fileChange":
                self.out.extend(("tool", f"파일 수정 {c.get('path', '')}") for c in item.get("changes", []))
        elif method == "turn/completed":
            self.done = True
            turn = params.get("turn", {})
            if turn.get("status") == "failed":
                self.out.append(("error", (turn.get("error") or {}).get("message", "실패했어요")))
        elif "error" in event:
            self.done = True
            self.out.append(("error", event["error"].get("message", "실패했어요")))
        elif number == 1:  # 대화를 만들기 전에 로그인부터 본다. 아니면 실패한 빈 세션이 남는다
            self.send += [{"method": "initialized"},
                          {"id": 2, "method": "account/read", "params": {"refreshToken": False}}]
        elif number == 2:
            account = event["result"]
            if account.get("requiresOpenaiAuth") and not account.get("account"):
                self.done = True
                self.out.append(("error", "Codex에 로그인이 안 돼 있어요. 아래 [설치·로그인]을 눌러 로그인한 뒤 다시 보내세요."))
            else:
                self._begin()
        elif number in (3, 5):
            self.session = event["result"]["thread"]["id"]
            self.send.append({"id": 4, "method": "turn/start",
                              "params": {"threadId": self.session, "input": [{"type": "text", "text": self.prompt}]}})

    def _fork(self):
        thread = {**self.settings, "threadId": self.resume}
        if self.folder:
            thread["cwd"] = self.folder
        self.out.append(("info", "이 대화를 터미널이나 Codex 앱이 열어 두고 있어, 내용을 그대로 복사해 이어 가요."))
        self.send.append({"id": 5, "method": "thread/fork", "params": thread})

    def _begin(self):
        thread = {**self.settings}
        if self.folder:
            thread["cwd"] = self.folder
        if self.resume:
            thread["threadId"] = self.resume
        self.send.append({"id": 3, "method": "thread/resume" if self.resume else "thread/start", "params": thread})

    def _asked(self, method, number, params):
        def answer(result_yes, result_no):
            return lambda yes: {"id": number, "result": result_yes if yes else result_no}
        why = params.get("reason") or ""
        if method == "item/commandExecution/requestApproval":
            what = params.get("command") or "명령 실행"
            made = answer({"decision": "accept"}, {"decision": "decline"})
        elif method == "item/fileChange/requestApproval":
            what = f"파일 수정 {params.get('grantRoot') or ''}".strip()
            made = answer({"decision": "accept"}, {"decision": "decline"})
        elif method == "item/permissions/requestApproval":
            wanted = params.get("permissions") or {}
            what = f"권한 더 주기 {json.dumps(wanted, ensure_ascii=False)}"
            made = answer({"permissions": wanted}, {"permissions": {}})
        else:
            self.send.append({"id": number, "error": {"code": -32601, "message": "dot-crew does not support this"}})
            return
        self.asks.append((f"{what}\n{why}".strip(), made))


DRIVERS = {"claude": Claude, "codex": Codex}


class Talk:
    """컴퓨터 하나의 도구 하나와 나누는 대화. 창을 닫아도 남고, 읽는 일은 스레드가 한다."""

    def __init__(self, tool, address=None):
        self.tool, self.address = tool, address  # 주소가 None이면 이 PC
        self.lines = []     # (종류, 글). 창은 늘어난 만큼만 읽어 간다
        self.session = self.folder = ""
        self.started = set()  # 이 대화창이 만든 세션 번호들. 터미널 세션으로 또 세지 않는다
        self.process = None
        self.terminal = None  # [터미널]로 연 창의 프로세스
        self.running = self.stopping = self.missing = False
        self.round = 0      # [새 대화]를 누를 때마다 는다
        self.asks = []      # 허락을 기다리는 것 (물음, 답 만들기). 맨 앞의 것을 창이 보여 준다
        self.lock = threading.Lock()  # 도구의 stdin에는 읽는 스레드와 창이 함께 쓴다

    def clear(self):
        self.lines, self.asks, self.session, self.round = [], [], "", self.round + 1
        self.terminal = None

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
        # claude는 막지 않고 둘 다 받아 적어서, 터미널과 함께 쓰면 한쪽 말이 조용히 빠진다. 열려 있으면 갈라 받는다
        fork = bool(self.tool == "claude" and self.session and self.terminal and self.terminal.poll() is None)
        if fork:
            self.lines.append(("info", "이 대화를 터미널이 열어 두고 있어, 내용을 그대로 복사해 이어 가요."))
            self.terminal = None  # 이제 다른 대화라 다시 가를 일이 없다
        self.running, self.stopping, self.missing = True, False, False
        threading.Thread(target=self._run, args=(prompt.strip(), folder, mode, fork), daemon=True).start()
        return True

    def answer(self, yes):
        """맨 앞의 물음에 [허락] 또는 [거절]로 답한다."""
        if not self.asks:
            return
        what, made = self.asks.pop(0)
        self.lines.append(("info", f"{'허락' if yes else '거절'}: {what.splitlines()[0]}"))
        self._write([made(yes)])

    def _write(self, messages):
        process = self.process
        with self.lock:
            try:
                for message in messages:
                    process.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
                process.stdin.flush()
            except (OSError, ValueError, AttributeError):
                pass  # 이미 끝났다. 까닭은 출력에 있다

    def _close_input(self):
        with self.lock:
            try:
                if self.process and self.process.stdin:
                    self.process.stdin.close()
            except OSError:
                pass

    def _start(self, args, folder):
        options = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if sessions.WINDOWS:
            options["creationflags"] = sessions.NO_WINDOW
        if self.address:
            remote = shlex.join(["sh", "-c", REMOTE, "dot-crew", folder, self.tool, *args])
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

    def _run(self, prompt, folder, mode, fork=False):
        other, failed, code, finished = [], False, 1, False
        mine = self.round
        # 노드의 폴더는 스크립트가 들어가서 켜므로 codex에 따로 알리지 않는다
        driver = DRIVERS[self.tool](mode, self.session, prompt,
                                    "" if self.address else os.path.abspath(os.path.expanduser(folder)))
        try:
            self.process = process = self._start(driver.args + (["--fork-session"] if fork else []), folder)
            driver.start()
            self._write(driver.send)
            driver.send = []
            for raw in iter(process.stdout.readline, b""):
                line = raw.decode("utf-8", "replace").strip()
                if line == MISSING:
                    self.missing = True
                    other.append(f"{connect.NAMES[self.tool]}가 그 PC에 없어요.")
                    continue
                if line == NO_FOLDER:
                    other.append(f"폴더가 없어요: {folder}")
                    continue
                try:
                    driver.read(json.loads(line))
                except (ValueError, AttributeError, TypeError, KeyError):
                    if line:
                        other.append(line)
                    continue
                if mine == self.round:
                    self.session = driver.session or self.session
                    self.started.add(self.session)
                    self.lines.extend(driver.out)
                    self.asks.extend(driver.asks)
                failed |= any(kind == "error" for kind, _ in driver.out)
                driver.out, driver.asks = [], []
                if driver.send:
                    self._write(driver.send)
                    driver.send = []
                if driver.done and not finished:
                    finished = True
                    self._close_input()  # 할 일이 끝났다고 알린다
            code = process.wait()
        except OSError as error:
            other.append(str(error))
        finally:
            self._close_input()
            self.asks = []
            if mine == self.round:
                if self.stopping:
                    self.lines.append(("info", "중지했어요."))
                elif failed:
                    pass  # 까닭은 이미 적었다
                elif not finished:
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
                self._close_input()  # 노드의 스크립트가 도구를 끝낸다
                threading.Timer(5, process.kill).start()
            elif sessions.WINDOWS:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True,
                               creationflags=sessions.NO_WINDOW)
            else:
                os.killpg(process.pid, signal.SIGTERM)
        except OSError:
            pass  # 막 끝났다
