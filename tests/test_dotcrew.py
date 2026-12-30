"""python -m unittest discover tests"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import unittest
import realwindow
import connect
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import answers  # noqa: E402
import appsessions  # noqa: E402
import catwindow  # noqa: E402
import codex  # noqa: E402
import config  # noqa: E402
import connect  # noqa: E402
import tasks  # noqa: E402
import style  # noqa: E402
import fake_node  # noqa: E402
import helpwindow  # noqa: E402
import hooks  # noqa: E402
import realwindow  # noqa: E402
import remote  # noqa: E402
import sender  # noqa: E402
import sessions  # noqa: E402
import setup_node  # noqa: E402
import sprites  # noqa: E402
from sessions import ProbeError, Session, Tracker  # noqa: E402

fake_node.start()


def cat(state, key="1", cwd="/w/api", pid=1, turn=()):
    return Session("vm", key, state, cwd, pid, turn=turn)


class TrackerTest(unittest.TestCase):
    def setUp(self):
        self.tracker = Tracker("vm")

    def see(self, state, **more):
        """상태 하나를 보여 주고 (화면의 상태, 알림 수)를 받는다."""
        news = self.tracker.update([cat(state, **more)])
        return self.tracker.cats["1"].state, len(news)

    def test_done_only_after_seeing_work(self):
        self.assertEqual(self.see("idle"), ("idle", 0))   # 처음부터 쉬고 있었으면 "다 했어요"가 아니다
        self.assertEqual(self.see("busy"), ("busy", 0))
        self.assertEqual(self.see("idle"), ("done", 1))
        self.assertEqual(self.see("idle"), ("done", 0))   # 되풀이해서 알리지 않는다
        self.assertEqual(self.see("busy"), ("busy", 0))
        self.assertEqual(self.see("idle"), ("done", 1))

    def test_work_then_disconnect_is_not_done(self):
        self.see("busy")
        self.tracker.fail(ProbeError("lost", ""))
        self.assertEqual(self.tracker.cats["1"].state, "lost")
        self.assertEqual(self.see("idle"), ("idle", 0))

    def test_unknown_or_waiting_then_idle_is_not_done(self):
        for state in "unknown", "waiting":
            self.see("busy")
            self.see(state)
            self.assertEqual(self.see("idle")[0], "idle")

    def test_disconnect_does_not_repeat_or_lose_news(self):
        self.assertEqual(self.see("waiting"), ("waiting", 1))
        self.tracker.fail(ProbeError("lost", ""))
        self.assertEqual(self.see("waiting"), ("waiting", 0))
        self.see("busy")
        self.see("idle")
        self.tracker.fail(ProbeError("unknown", ""))
        self.assertEqual(self.see("idle"), ("done", 0))

    def test_new_reason_is_news(self):
        def ask(why):
            return len(self.tracker.update([Session("vm", "1", "waiting", "/w", 1, detail=why)]))
        self.assertEqual([ask("허락"), ask("허락"), ask("질문")], [1, 0, 1])

    def test_click_puts_done_to_rest(self):
        self.see("busy")
        self.see("idle")
        self.tracker.seen("1")
        self.assertEqual(self.see("idle"), ("idle", 0))

    def test_never_connected_shows_one_cat(self):
        self.tracker.fail(ProbeError("lost", "x"))
        self.tracker.fail(ProbeError("lost", "x"))
        self.assertEqual([c.state for c in self.tracker.cats.values()], ["lost"])
        self.tracker.update([])
        self.assertEqual(self.tracker.cats, {})

    def test_old_finished_background_session_is_hidden(self):
        self.tracker.update([cat("idle", pid=0)])
        self.assertEqual(self.tracker.cats, {})
        self.see("busy")
        self.assertEqual(self.see("idle", pid=0), ("done", 1))


class HookTest(unittest.TestCase):
    """훅이 있는 세션. turn은 훅이 적은 (상태, 시각)."""

    def setUp(self):
        self.tracker = Tracker("vm")

    def see(self, state, *turn):
        news = self.tracker.update([cat(state, turn=turn)])
        c = self.tracker.cats["1"]
        return c.state, c.detail, len(news)

    def test_done_while_server_runs_behind(self):
        self.assertEqual(self.see("busy", "busy", "10"), ("busy", "", 0))
        self.assertEqual(self.see("busy", "done-bg", "20"), ("done", sessions.BEHIND, 1))
        self.assertEqual(self.see("busy", "done-bg", "20"), ("done", sessions.BEHIND, 0))
        self.assertEqual(self.see("idle", "done-bg", "20"), ("done", "", 0))   # 뒤 명령만 끝났다
        self.assertEqual(self.see("idle", "done", "30"), ("done", "", 1))      # Claude가 한 번 더 답했다

    def test_old_record_is_not_news(self):
        self.assertEqual(self.see("idle", "done-bg", "10"), ("idle", "", 0))
        self.assertEqual(self.see("busy", "done-bg", "10"), ("idle", sessions.BEHIND, 0))

    def test_short_turn_between_polls_is_seen(self):
        self.see("idle", "done", "10")
        self.assertEqual(self.see("idle", "done", "12"), ("done", "", 1))
        self.assertEqual(self.tracker.worked["1"], 1)

    def test_escape_is_not_done(self):
        self.see("busy", "busy", "10")
        self.assertEqual(self.see("idle", "idle", "11"), ("idle", "", 0))
        self.see("busy", "busy", "12")
        self.assertEqual(self.see("idle", "busy", "12"), ("idle", "", 0))      # Interrupt 훅이 없는 옛 버전

    def test_waiting_wins(self):
        self.see("busy", "done-bg", "10")
        self.assertEqual(self.see("waiting", "busy", "20")[0], "waiting")

    def test_finished_during_disconnect_is_told_after(self):
        self.see("busy", "busy", "10")
        self.tracker.fail(ProbeError("lost", ""))
        self.assertEqual(self.see("idle", "done", "20"), ("done", "", 1))

    def test_other_stop_hook_keeps_claude_working(self):
        self.see("busy", "busy", "10")
        self.assertEqual(self.see("busy", "done", "20"), ("busy", "", 0))
        self.assertEqual(self.see("busy", "done", "30"), ("busy", "", 0))
        self.assertEqual(self.see("idle", "done", "30"), ("done", "", 1))

    def test_claude_works_again_by_itself(self):
        self.see("busy", "busy", "10")
        self.see("busy", "done-bg", "20")
        self.assertEqual(self.see("busy", "busy", "25"), ("busy", "", 0))      # 도구를 썼다
        self.assertEqual(self.see("idle", "done", "30"), ("done", "", 1))

    def test_api_error(self):
        self.see("busy", "busy", "10")
        self.assertEqual(self.see("busy", "failed", "11"), ("busy", "", 0))
        self.assertEqual(self.see("idle", "failed", "11"), ("stopped", "오류로 끝났어요", 1))
        self.tracker.seen("1")
        self.assertEqual(self.see("idle", "failed", "11"), ("idle", "", 0))

    def test_clear_does_not_make_done(self):
        self.see("busy", "done-bg", "10")
        self.tracker.seen("1")
        self.assertEqual(self.see("busy"), ("busy", "", 0))                    # /clear: 기록이 사라졌다
        self.assertEqual(self.see("idle"), ("idle", "", 0))


    def test_other_talk_in_same_window_is_not_done(self):
        """/resume로 옮겨 간 세션의 옛 기록을 방금 끝난 일로 보면 안 된다."""
        def see(state, talk, *turn):
            news = self.tracker.update([Session("vm", "1", state, "/w", 1, turn=turn, talk=talk)])
            return self.tracker.cats["1"].state, len(news), self.tracker.worked["1"]
        see("idle", "a", "done", "20")
        self.assertEqual(see("idle", "b", "done", "10"), ("idle", 0, 0))
        self.assertEqual(see("idle", "b", "done", "30"), ("done", 1, 1))       # 옮긴 뒤에 끝난 일은 알린다
        see("busy", "c")
        self.assertEqual(see("idle", "d")[:2], ("idle", 0))


class HookInstallTest(unittest.TestCase):
    MINE = {"model": "opus", "hooks": {
        "Stop": [{"hooks": [{"type": "command", "command": "my-stop"}]}],
        "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "x"}]}]}}

    def test_merge_and_remove(self):
        for mine in {}, {"model": "opus"}, self.MINE:
            added = hooks.with_ours(mine, (2, 1, 358))
            self.assertIn("Interrupt", added["hooks"])
            self.assertEqual(added, hooks.with_ours(added, (2, 1, 358)))       # 두 번 넣어도 하나
            self.assertEqual(hooks.without_ours(added), mine)
        self.assertEqual(hooks.with_ours(self.MINE, (2, 1, 358))["hooks"]["Stop"][0], self.MINE["hooks"]["Stop"][0])

    def test_shared_group_keeps_the_other_hook(self):
        added = hooks.with_ours({}, (0,))
        added["hooks"]["Stop"][0]["hooks"].append({"type": "command", "command": "my-stop"})
        self.assertEqual(hooks.without_ours(added), {"hooks": {"Stop": [
            {"hooks": [{"type": "command", "command": "my-stop"}]}]}})

    def test_someone_elses_dot_cat_is_kept(self):
        theirs = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "sh ~/src/dot-cat/hook.sh"}]}]}}
        self.assertEqual(hooks.without_ours(theirs), theirs)
        with tempfile.TemporaryDirectory() as home:
            os.mkdir(os.path.join(home, "state"))
            for name in "hook.sh", "my-notes.txt":
                open(os.path.join(home, name), "w").close()
            hooks.clear(home)
            self.assertEqual(os.listdir(home), ["my-notes.txt"])

    def test_old_version_gets_no_unknown_hook(self):
        self.assertNotIn("Interrupt", hooks.with_ours({}, (2, 1, 300))["hooks"])


class ParseTest(unittest.TestCase):
    def state(self, **entry):
        return sessions.parse("vm", json.dumps([dict(pid=1, cwd="/a", **entry)]))[0].state

    def test_states(self):
        self.assertEqual(self.state(status="busy"), "busy")
        self.assertEqual(self.state(status="idle"), "idle")
        self.assertEqual(self.state(status="waiting", waitingFor="input needed"), "waiting")
        self.assertEqual(self.state(), "unknown")
        self.assertEqual(self.state(status="something-new"), "unknown")

    def test_background_state_wins(self):
        self.assertEqual(self.state(status="idle", state="working"), "busy")
        self.assertEqual(self.state(status="idle", state="blocked"), "waiting")
        self.assertEqual(self.state(status="idle", state="failed"), "stopped")

    def test_garbage(self):
        entry = '[{"pid": 1, "status": "busy", "cwd": "/a"}]'
        broken = [entry.replace(a, b) for a, b in (
            ("1", '"1"'), ("1", "true"), ('"/a"', "7"), ('"busy"', "[]"), ("}]", ""), ("[{", "{"))]
        for text in "Welcome!", "", "{}x", "3", '["a"]', "null", "[" * 100000, *broken:
            with self.assertRaises(ProbeError) as caught:
                sessions.parse("vm", text)
            self.assertEqual(caught.exception.state, "unknown")


class NamesTest(unittest.TestCase):
    def test_same_folder_names(self):
        cats = [cat("idle", "a", "/work/api"), cat("idle", "b", "/lab/api"), cat("idle", "c", "/blog"),
                cat("idle", "d", "/blog"), Session("pc", "e", "idle", "C:\\x\\api")]
        self.assertEqual(list(sessions.folder_names(cats).values()),
                         ["work/api", "lab/api", "blog #1", "blog #2", "api"])

    def test_waiting_comes_first(self):
        cats = [cat(s, s) for s in ("idle", "lost", "busy", "done", "waiting")]
        self.assertEqual([c.state for c in sessions.in_order(cats)], ["waiting", "done", "busy", "lost", "idle"])


class NodeTest(unittest.TestCase):
    """이 PC 안의 가짜 노드(진짜 SSH 서버)에 접속 하나를 열어 두고 묻는다."""

    def node(self, kind):
        node = remote.Node("vm", f"{kind}@127.0.0.1")
        self.addCleanup(node.close)
        return node

    def quick(self):
        self.addCleanup(setattr, remote, "TIMEOUT", remote.TIMEOUT)
        remote.TIMEOUT = 2

    def refused(self, node):
        with self.assertRaises(ProbeError) as caught:
            node.ask()
        return caught.exception.state

    def test_one_link_answers_many_times(self):
        node = self.node("ok")
        for _ in range(3):
            self.assertEqual([s.state for s in node.ask()], ["waiting", "busy", "idle", "unknown"])
        connection = node.connection
        node.ask()
        self.assertIs(node.connection, connection)

    def test_reconnects_after_cut(self):
        node = self.node("cut")
        node.ask()
        node.ask()
        self.assertIn(self.refused(node), ("lost", "unknown"))
        self.assertEqual(len(node.ask()), 1)

    def test_notes_are_read(self):
        self.assertEqual(self.node("hook").ask()[0].turn, ("busy", "1700000000"))
        self.assertEqual([s.block for s in self.node("ok").ask()], ["", "no-tmux", "", ""])

    def test_failures(self):
        self.quick()
        for kind, state in dict(down="lost", nokey="lost", hang="unknown", noclaude="unknown",
                                garbage="unknown").items():
            with self.subTest(kind):
                self.assertEqual(self.refused(self.node(kind)), state)

    def test_unknown_computer_is_never_trusted(self):
        for known in b"", "C:/없는/파일":
            old = remote.CONNECT["known_hosts"]
            self.addCleanup(remote.CONNECT.update, known_hosts=old)
            remote.CONNECT["known_hosts"] = known
            self.assertEqual(self.refused(self.node("ok")), "lost")

    def test_send_never_claims_success(self):
        self.quick()
        for kind, why in dict(ok="", down="lost", nokey="lost", noanswer="no-answer").items():
            with self.subTest(kind):
                self.assertEqual(sender.send(self.node(kind), 1, "안녕"), why)


class SendTest(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(sender.clean(" 안녕\r\n\x1b[201~캐릭터\x00🐱\x9b\t끝 "), "안녕\n[201~캐릭터🐱\t끝")

    def test_only_numbers_reach_the_command_line(self):
        with self.assertRaises(ValueError):
            sender.send(None, "1; rm -rf /", "x")

    def test_why_not_is_known_before_clicking(self):
        self.assertEqual([sender.why_not(cat(s)) for s in ("idle", "done", "busy", "waiting", "unknown", "lost")],
                         ["", "", "busy", "waiting", "unknown", "lost"])
        self.assertEqual(sender.why_not(cat("idle", pid=0)), "ended")
        self.assertEqual(sender.why_not(Session("vm", "1", "idle", "/a", 1, block="no-tmux")), "no-tmux")


class AnswerTest(unittest.TestCase):
    @staticmethod
    def line(kind, *blocks, id="m1", stop="end_turn", when="2026-12-28T10:00:00.000Z", **more):
        return json.dumps(dict(type=kind, timestamp=when, message=dict(
            id=id, role=kind, content=list(blocks), stop_reason=stop), **more), ensure_ascii=False)

    def text(self, words, **more):
        return self.line("assistant", {"type": "text", "text": words}, **more)

    def test_last_finished_answer(self):
        user = self.line("user", {"type": "text", "text": "물음"})
        found = answers.parse([user, self.text("앞"), user, self.text("도구를 쓰기 전 말", id="m2", stop="tool_use"),
                               self.text("한 답이", id="m3"), self.text("두 줄로", id="m3"),
                               self.text("하위 에이전트", id="m4", isSidechain=True)])
        self.assertEqual([a[0] for a in found.answers], ["앞", "한 답이\n\n두 줄로"])
        self.assertFalse(found.unanswered)

    def test_new_prompt_without_answer_is_noticed(self):
        found = answers.parse([self.text("앞"), self.line("user", {"type": "text", "text": "새 물음"})])
        self.assertTrue(found.unanswered)

    def test_answer_before_unfinished_work_is_old(self):
        """훅이 시킨 일은 user 줄이 isMeta라서 건너뛴다. 그래도 그 뒤에 더 일했으면 앞의 답이다."""
        asks = {"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}
        found = answers.parse([self.text("앞"), self.line("user", {"type": "text", "text": "훅"}, isMeta=True),
                               self.line("assistant", asks, id="m2", stop="tool_use")], {"t1"})
        self.assertTrue(found.unanswered)

    def test_cut_off_reading_is_not_shown(self):
        """접속이 도중에 끊겨 앞부분만 왔는데 그것을 마지막 답이라고 하면 안 된다."""
        class Cut:
            said = f"어서 오세요\n=== dot-cat\n1700000000.5\n\n{self.text('답')}\n"

            def run(self, *_):
                return self.said
        with self.assertRaises(answers.Unreadable):
            answers.read("s1", Cut())
        Cut.said += "=== end\n"
        self.assertEqual(answers.read("s1", Cut()).answers[0][0], "답")

    def test_shown_text_equals_source(self):
        """화면의 글을 골라 복사해도 원문과 같아야 한다. 맞추려고 넣은 빈칸은 글자가 아니다."""
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        view = catwindow.AnswerView(tk.Frame(root), None, 1)
        for source in (fake_node.SAMPLE, "", "\n\n끝\n", "| a | b |\n| - | - |\n| x | C:\\\n| 한글 \\| 🐱 | 👩‍💻 |",
                       "```\n닫히지 않은 블록\t탭", "~~~\n┌─┐\n│냥│\n~~~\n1. 가\n   ```sh\n   ls\n   ```"):
            with self.subTest(source[:20]):
                view.fill(source)
                self.assertEqual(view.text.get("1.0", "end-1c"), source)
        view.fill(fake_node.SAMPLE)
        root.update_idletasks()
        view.text.destroy()
        view.forget()  # 창을 닫을 때처럼. 빈 그림이 남으면 여닫을 때마다 쌓인다
        self.assertFalse([name for name in root.image_names() if name.startswith("pyimage")])

    def test_pending_question(self):
        asks = {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "rm x"}}
        lines = [self.line("assistant", asks, stop="tool_use")]
        self.assertEqual(answers.parse(lines).question, "Bash: rm x")
        self.assertEqual(answers.parse(lines, {"t1"}).question, "")

    def test_unknown_shape_is_not_guessed(self):
        good = self.text("답")
        self.assertEqual(len(answers.parse([good[9:], good]).answers), 1)  # 앞이 잘린 첫 줄
        for bad in good[:-5], good.replace('"content"', '"parts"'), good.replace("2026-", "이천-"), "[1]":
            with self.subTest(bad[-30:]), self.assertRaises(answers.Unreadable):
                answers.parse([good, bad])


class ConfigTest(unittest.TestCase):
    def load(self, text, encoding="utf-8"):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.json")
            with open(path, "w", encoding=encoding) as f:
                f.write(text)
            return config.load(path)

    def test_mistakes_are_explained(self):
        node = '{"name": "a", "ssh": "u@h"}'
        for bad in ("", "{", "[]", '{"vms": {}}', '{"local": 3}', '{"always_on_top": "네"}', '{"vms": [{"name": "a"}]}',
                    f'{{"vms": [{node}, {node}]}}', '{"vms": [{"name": "내 PC", "ssh": "h"}]}',
                    '{"vms": [{"name": "a", "ssh": "-oProxyCommand=calc"}]}', '{"vms": [{"name": "a", "ssh": "u h"}]}',
                    '{"vms": [{"name": "a", "ssh": "h", "every": 60}]}', '{"local": {"every": 0}}', '{"local": {"every": "2"}}', '{"local": {"every": NaN}}'):
            with self.subTest(bad), self.assertRaises(config.ConfigError):
                self.load(bad)
        with self.assertRaises(config.ConfigError):
            self.load('{"local": {"name": "내 컴퓨터"}}', "cp949")

    def test_add_node_keeps_the_rest(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.json")
            config.add_node("a", "u@h", path)
            config.save(path, dict(config.load(path), always_on_top=False))
            config.add_node("b", "u@h2", path)
            with self.assertRaises(config.ConfigError):
                config.add_node("b", "u@h3", path)
            self.assertEqual(config.load(path), {"always_on_top": False, "vms": [
                {"name": "a", "ssh": "u@h"}, {"name": "b", "ssh": "u@h2"}]})
            self.assertEqual(os.listdir(folder), ["config.json"])

    def test_default_path_is_looked_up_each_time(self):
        """기본 경로가 함수를 만들 때 굳으면, 시험이 진짜 config.json에 적는다 (정말 그런 적이 있다)."""
        with tempfile.TemporaryDirectory() as folder:
            self.addCleanup(setattr, config, "CONFIG", config.CONFIG)
            config.CONFIG = os.path.join(folder, "config.json")
            config.add_node("a", "u@h")
            self.assertEqual(config.load()["vms"], [{"name": "a", "ssh": "u@h"}])
            self.assertEqual(os.listdir(folder), ["config.json"])

    def test_broken_window_place_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "window.json")
            for text in "", "[]", '{"x": 1}', '{"x": 1, "y": "2", "width": 3}':
                with open(path, "w") as f:
                    f.write(text)
                self.assertEqual(config.load_window(path), {})


class ConnectTest(unittest.TestCase):
    def test_install_uses_the_official_command(self):
        for windows, piece in (True, "install.ps1 | iex"), (False, "install.sh |"):
            with mock.patch.object(connect.sessions, "WINDOWS", windows):
                for tool in "claude", "codex":
                    self.assertIn(piece, connect.command(tool, install=True)[-1])

    def test_folder_is_quoted(self):
        with mock.patch.object(connect, "found", lambda _: ["claude"]), \
                mock.patch.object(connect.shutil, "which", lambda _: None):
            with mock.patch.object(connect.sessions, "WINDOWS", False):
                self.assertIn("cd -- '/w/a; rm -rf b' && claude", connect.command("claude", "/w/a; rm -rf b")[-1])
            with mock.patch.object(connect.sessions, "WINDOWS", True):
                self.assertEqual(connect.command("claude", "C:\\a'b")[-1],
                                 "Set-Location -LiteralPath 'C:\\a''b'; & 'claude'")

    def test_each_folder_gets_its_own_tmux_session(self):
        with mock.patch.object(connect, "found", lambda _: ["claude"]), \
                mock.patch.object(connect.shutil, "which", lambda _: "tmux"), \
                mock.patch.object(connect.sessions, "WINDOWS", False):
            self.assertIn("-s claude-api claude", connect.command("claude", "/w/api")[-1])
            self.assertIn("-s claude-my-lab claude", connect.command("claude", "/w/my lab")[-1])

    def test_ssh_hosts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config")
            with open(path, "w") as f:
                f.write("Host web db\n  HostName 10.0.0.1\nHost *\nhost=web lab\n")
            self.assertEqual(connect.ssh_hosts(path), ["web", "db", "lab"])
            self.assertEqual(connect.ssh_hosts(path + "x"), [])

    def test_my_address(self):
        address = connect.my_address()
        self.assertTrue(address == "" or config.ADDRESS.fullmatch(address) or "@" in address)
        with mock.patch.object(connect.socket, "socket", side_effect=OSError):
            self.assertEqual(connect.my_address(), "")

    def test_this_pc_settings_are_saved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.json")
            config.update_local({"name": "집", "folder": "~/lab"}, path)
            self.assertEqual(config.load(path)["local"], {"name": "집", "folder": "~/lab"})


class NodeSettingsTest(unittest.TestCase):
    def test_change_and_delete_keep_other_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.json")
            config.save(path, {"vms": [{"name": "a", "ssh": "me@a", "every": 5}, {"name": "b", "ssh": "me@b"}]})
            config.update_node("a", {"name": "c", "ssh": "me@c", "folder": "~/my lab"}, path)
            self.assertEqual(config.load(path)["vms"][0], {"name": "c", "ssh": "me@c", "every": 5, "folder": "~/my lab"})
            for bad in {"name": "b"}, {"ssh": "-oProxyCommand=x"}, {"name": " "}:
                with self.assertRaises(config.ConfigError):
                    config.update_node("c", bad, path)
            config.update_node("c", None, path)
            self.assertEqual([vm["name"] for vm in config.load(path)["vms"]], ["b"])

    def test_folder_goes_as_an_argument(self):
        with mock.patch.object(realwindow, "_terminal") as terminal:
            realwindow.open_node("me@a", "~/x; rm -rf y")
        command = terminal.call_args.args[0]
        self.assertEqual(command[:4], ["ssh", "-t", "--", "me@a"])
        with mock.patch.object(realwindow, "_terminal", lambda made: made):  # 노드 Codex 로그인이 이 PC 브라우저에서 끝난다
            self.assertEqual(realwindow.open_node("me@a", "~", "codex")[2:4], ["-L", "1455:127.0.0.1:1455"])
        words = shlex.split(command[4])
        self.assertEqual(words[2:], [realwindow.START, "dot-cat", "~/x; rm -rf y", "dot-x-rm--rf-y", "claude"])


@unittest.skipUnless(os.name != "nt" and shutil.which("sh"), "노드의 sh 스크립트")
class NodeStartTest(unittest.TestCase):
    """노드에서 돌릴 스크립트를 가짜 curl, tmux와 함께 진짜 sh로 돌린다."""

    def run_start(self, answer):
        with tempfile.TemporaryDirectory() as home:
            fake = os.path.join(home, "fake")
            os.makedirs(fake)
            tools = {"curl": "echo \"mkdir -p $HOME/.local/bin; printf '#!/bin/sh\\n' > $HOME/.local/bin/claude; "
                             "chmod +x $HOME/.local/bin/claude\"",
                     "tmux": 'echo "TMUX $@"', "bash": "exec /bin/sh"}
            for name, body in tools.items():
                with open(os.path.join(fake, name), "w") as f:
                    f.write("#!/bin/sh\n" + body + "\n")
                os.chmod(os.path.join(fake, name), 0o755)
            script = realwindow.START.replace("/usr/local/bin:", "")  # 이 PC의 진짜 curl이 앞서지 않게
            done = subprocess.run(["sh", "-c", script, "x", "~", "dot-home", "claude"], input=answer,
                                  capture_output=True, text=True, timeout=20,
                                  env={"HOME": home, "PATH": fake + ":/usr/bin:/bin"})
            return done.stdout

    def test_installs_after_yes_then_starts_in_tmux(self):
        self.assertIn("TMUX new-session -A -s dot-home", self.run_start("\n"))

    def test_no_means_no(self):
        out = self.run_start("n\n")
        self.assertIn("설치할까요", out)
        self.assertNotIn("TMUX", out)


class NoteTest(unittest.TestCase):
    def test_empty_note_takes_no_space_and_comes_back_in_place(self):
        root = tk.Tk()
        try:
            note = style.Note(root, text="")
            note.pack(fill="x")
            below = tk.Label(root, text="아래")
            below.pack()
            root.update()
            empty = below.winfo_y()
            for _ in range(2):
                note.config(text="알림")
                root.update()
                self.assertGreater(below.winfo_y(), empty + 5)
                note.config(text="")
                root.update()
                self.assertLessEqual(below.winfo_y(), empty + 1)
        finally:
            root.destroy()


class TaskTest(unittest.TestCase):
    def driver(self, tool, mode="파일 수정", session=""):
        made = tasks.DRIVERS[tool](mode, session, "go", "/w")
        made.start()
        return made

    def test_claude_asks_and_takes_the_answer(self):
        claude = self.driver("claude", session="ab-1")
        self.assertEqual(claude.args[-2:], ["--resume", "ab-1"])
        self.assertNotIn("dangerously", " ".join(claude.args))
        claude.read({"type": "control_request", "request_id": "r1", "request": {
            "subtype": "can_use_tool", "tool_name": "Bash", "input": {"command": "make"}}})
        what, answer = claude.asks[0]
        self.assertEqual(what, "Bash make")
        self.assertEqual(answer(True)["response"]["response"], {"behavior": "allow", "updatedInput": {"command": "make"}})
        self.assertEqual(answer(False)["response"]["response"]["behavior"], "deny")

    def test_read_only_refuses_without_asking(self):
        claude = self.driver("claude", "읽기만")
        claude.read({"type": "control_request", "request_id": "r1", "request": {
            "subtype": "can_use_tool", "tool_name": "ExitPlanMode", "input": {}}})
        self.assertEqual(claude.asks, [])
        self.assertEqual(claude.send[-1]["response"]["response"]["behavior"], "deny")

    def test_codex_talks_through_the_app_server(self):
        codex = self.driver("codex")
        codex.read({"id": 1, "result": {}})
        self.assertEqual(codex.send[-1]["method"], "account/read")
        out = tasks.Codex("읽기만", "", "hi", "")  # 로그인이 없으면 대화를 만들지 않는다
        out.read({"id": 2, "result": {"account": None, "requiresOpenaiAuth": True}})
        self.assertEqual((out.done, out.send, out.out[0][0]), (True, [], "error"))
        codex.read({"id": 2, "result": {"account": {"type": "apiKey"}, "requiresOpenaiAuth": True}})
        self.assertEqual(codex.send[-1]["method"], "thread/start")
        self.assertEqual(codex.send[-1]["params"]["approvalPolicy"], "on-request")
        codex.read({"id": 3, "result": {"thread": {"id": "t1"}}})
        self.assertEqual((codex.session, codex.send[-1]["method"]), ("t1", "turn/start"))
        codex.read({"id": 0, "method": "item/commandExecution/requestApproval", "params": {"command": "curl x"}})
        what, answer = codex.asks[0]
        self.assertEqual((what, answer(False)), ("curl x", {"id": 0, "result": {"decision": "decline"}}))
        codex.read({"method": "turn/completed", "params": {"turn": {"status": "completed"}}})
        self.assertTrue(codex.done)


@unittest.skipUnless(os.name != "nt" and shutil.which("sh"), "노드의 sh 스크립트")
class NodeTaskTest(unittest.TestCase):
    """노드의 스크립트를 가짜 claude와 함께 ssh 없이 sh로 돌린다."""

    def talk(self, home, body):
        fake = os.path.join(home, ".local", "bin")
        os.makedirs(fake)
        if body:
            with open(os.path.join(fake, "claude"), "w") as f:
                f.write("#!/bin/sh\n" + body + "\n")
            os.chmod(os.path.join(fake, "claude"), 0o755)
        real = subprocess.Popen

        def popen(command, **options):
            self.assertEqual(command[0], "ssh")
            return real(["sh", "-c", command[-1]], env={"HOME": home, "PATH": "/usr/bin:/bin"}, **options)
        patch = mock.patch.object(tasks.subprocess, "Popen", popen)
        patch.start()
        self.addCleanup(patch.stop)
        return tasks.Talk("claude", "me@node")

    def wait(self, check, seconds=10):
        end = time.time() + seconds
        while not check() and time.time() < end:
            time.sleep(0.05)
        self.assertTrue(check())

    def test_asks_in_the_middle_and_continues_the_conversation(self):
        ask = json.dumps({"type": "control_request", "request_id": "r1", "request": {
            "subtype": "can_use_tool", "tool_name": "Bash", "input": {"command": "make"}}})
        end = json.dumps({"type": "result", "session_id": "s1"})
        body = ('read -r prompt\necho "$prompt $*" >>got\necho ' + shlex.quote(ask) +
                '\nread -r reply\necho "$reply" >>got\necho ' + shlex.quote(end))
        with tempfile.TemporaryDirectory() as home:
            talk = self.talk(home, body)
            for yes in True, False:
                self.assertTrue(talk.send("hello; rm -rf x", "~", "파일 수정"))
                self.wait(lambda: talk.asks)
                talk.answer(yes)
                self.wait(lambda: not talk.running)
                self.assertEqual(talk.lines[-1], ("info", "끝났어요."))
            with open(os.path.join(home, "got"), encoding="utf-8") as f:
                prompt, first, again, second = f.read().splitlines()
            self.assertIn("hello; rm -rf x", prompt)
            self.assertNotIn("--resume", prompt)
            self.assertIn("--resume s1", again)
            self.assertIn('"allow"', first)
            self.assertIn('"deny"', second)

    def test_stop_kills_the_tool_and_what_it_started(self):
        with tempfile.TemporaryDirectory() as home:
            mark = os.path.join(home, "late")
            talk = self.talk(home, f"echo started\n(sleep 4; touch {mark}) &\nsleep 30")
            talk.send("x", "~", "읽기만")
            time.sleep(0.7)
            talk.stop()
            self.wait(lambda: not talk.running)
            time.sleep(4)
            self.assertFalse(os.path.exists(mark))
            self.assertEqual(talk.lines[-1], ("info", "중지했어요."))

    def test_missing_tool_and_folder_are_said(self):
        with tempfile.TemporaryDirectory() as home:
            talk = self.talk(home, "")
            talk.send("x", "~", "읽기만")
            self.wait(lambda: not talk.running)
            self.assertTrue(talk.missing)
            self.assertEqual(talk.lines[-1][0], "error")


@unittest.skipUnless(os.name != "nt" and shutil.which("sh"), "sh가 가짜 도구를 맡는다")
class LocalTaskTest(unittest.TestCase):
    def test_runs_in_the_folder_and_stop_ends_it(self):
        line = '{"type":"result","session_id":"s9","result":"ok"}'
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(tasks.sessions, "WINDOWS", False):
            for body, stop in (("read -r p; printf '%%s' \"$p\" >got; echo '%s'" % line, False), ("echo go; sleep 30", True)):
                with mock.patch.object(tasks.connect, "found", lambda _: ["sh", "-c", body, "x"]):
                    talk = tasks.Talk("claude")
                    self.assertTrue(talk.send("안녕; 'x'", folder, "읽기만"))
                    if stop:
                        time.sleep(0.5)
                        talk.stop()
                    end = time.time() + 10
                    while talk.running and time.time() < end:
                        time.sleep(0.05)
                    self.assertFalse(talk.running)
                    self.assertEqual(talk.lines[-1], ("info", "중지했어요." if stop else "끝났어요."))
            with open(os.path.join(folder, "got"), encoding="utf-8") as f:
                self.assertEqual(json.loads(f.read())["message"]["content"], "안녕; 'x'")


class JobTest(unittest.TestCase):
    def test_avatars_are_saved_and_follow_their_pc(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.json")
            config.save(path, {"vms": [{"name": "a", "ssh": "me@h"}]})
            self.assertEqual(config.load_jobs("a", path), {1: {}})
            config.save_job("a", 2, {"name": "웹"}, path)
            config.save_job("a", 2, {"folder": "~/w"}, path)
            self.assertEqual(config.load_jobs("a", path)[2], {"name": "웹", "folder": "~/w"})
            config.update_node("a", {"name": "b"}, path)
            self.assertEqual(config.load_jobs("b", path)[2]["name"], "웹")
            config.save_job("b", 2, None, path)
            self.assertEqual(config.load_jobs("b", path), {1: {}})
            config.save_job("b", 3, {"name": "x"}, path)
            config.update_node("b", None, path)
            self.assertNotIn("b", config.load(path).get("jobs", {}))


class BundleTest(unittest.TestCase):
    def test_exe_runs_helpers_with_the_tool_and_keeps_settings_outside(self):
        import bundle
        with mock.patch.object(bundle, "FROZEN", True), tempfile.TemporaryDirectory() as home, \
                mock.patch.dict(os.environ, {"LOCALAPPDATA": home, "HOME": home, "USERPROFILE": home}):
            self.assertEqual(bundle.helper("win_send", "7")[1:], ["win_send", "7"])
            self.assertTrue(bundle.helper("win_send", "7")[0].endswith(bundle.TOOL))
            self.assertTrue(bundle.data_dir().startswith(home) and os.path.isdir(bundle.data_dir()))
        self.assertTrue(bundle.helper("setup_node", "a@b")[1].endswith("setup_node.py"))


class AppTest(unittest.TestCase):
    """본 창을 진짜로 띄운다. 세션 읽기와 알림은 막는다."""

    def test_terminal_sessions_never_add_characters(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import demo
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(config, "CONFIG", os.path.join(folder, "c.json")), \
                mock.patch.object(config, "WINDOW", os.path.join(folder, "w.json")), \
                mock.patch.object(sessions, "ask_here", lambda machine: []):
            config.save(config.CONFIG, {})
            app = demo.load_app().App({"vms": []})
            try:
                app.root.update()
                tracker = app.trackers["내 PC"]

                def shown():
                    app.redraw()
                    return [app.canvas.itemcget(i, "text") for i in app.canvas.find_all() if app.canvas.type(i) == "text"]

                def cards():
                    return sum(text.startswith(("✎", "✕")) for text in shown())
                tracker.update([Session("내 PC", "1", "idle", "/home/guru", pid=5)])
                self.assertEqual((cards(), "시켜 주세요" in shown()), (1, True))
                app.open_work("내 PC")
                window, = app.work
                tracker.update([Session("내 PC", "1", "busy", "/home/guru", pid=5),
                                Session("내 PC", "2", "waiting", "/home/web", pid=6, detail="명령 허락")])
                self.assertEqual((cards(), "답 기다려요!" in shown(), "web · 명령 허락" in shown()), (1, True, True))
                tracker.fail(ProbeError("lost", "컴퓨터에 닿지 않아요"))
                self.assertEqual(cards(), 1)  # 못 읽은 까닭도 PC 캐릭터가 말한다
                self.assertTrue(any("컴퓨터에 닿지 않아요" in text for text in shown()))
            finally:
                app.quit()

    def test_close_button_hides_to_the_tray_and_keeps_running(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import demo
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(config, "CONFIG", os.path.join(folder, "c.json")), \
                mock.patch.object(config, "WINDOW", os.path.join(folder, "w.json")), \
                mock.patch.object(sessions, "ask_here", lambda machine: []):
            config.save(config.CONFIG, {})
            app = demo.load_app().App({"vms": []})
            try:
                app.open_work("내 PC")
                app.root.update()
                app.toaster.tray = True
                app.hide()
                app.root.update()
                self.assertEqual({app.root.state(), app.work[0].root.state()}, {"withdrawn"})
                app.toaster.events.put("open")
                app.watch_tray()
                app.root.update()
                self.assertEqual(app.work[0].root.state(), "normal")
                self.assertNotEqual(app.root.state(), "withdrawn")
            finally:
                app.quit()

    def test_window_opens_with_an_avatar_for_each_job(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import demo
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(config, "CONFIG", os.path.join(folder, "c.json")), \
                mock.patch.object(config, "WINDOW", os.path.join(folder, "w.json")), \
                mock.patch.object(sessions, "ask_here", lambda machine: []):
            config.save(config.CONFIG, {})
            config.save_job("내 PC", 2, {"name": "웹"})
            app = demo.load_app().App({"vms": []})
            try:
                app.root.update()
                text = [app.canvas.itemcget(i, "text") for i in app.canvas.find_all() if app.canvas.type(i) == "text"]
                self.assertIn("웹", text)
                self.assertEqual(text.count("✎ 작업 시키기"), 2)
                app.open_work("내 PC", 2)
                window, = app.work
                window.add_tab("claude")  # 창이 아니라 탭이 는다
                self.assertEqual(len(app.work), 1)
                self.assertEqual(window.root.title(), "내 PC · 웹 · 세션 3 · Claude")
                first, third = ("claude", 1), ("claude", 2)
                self.assertIsNot(window.talk, app.talk_of("내 PC", 2, first))
                window.talk.asks.append(("Bash make", None))
                window.pick(first)
                window.update()
                self.assertEqual(window.tab_widgets[third][1].cget("text"), "세션 3 · Claude !")
                app.rename_session("내 PC", 2, third, "서버")
                app.root.update()
                # 첫 탭의 앞쪽에 놓으면 그 앞으로 밀고 들어간다
                target = window.tab_widgets[first][0]
                window.put(third, target.winfo_rootx() + 3, target.winfo_rooty() + 3)
                self.assertEqual(app.sessions_of("내 PC", 2), [third, first, ("codex", 1)])
                self.assertEqual(config.load_jobs("내 PC")[2]["tabs"][0], ["claude", 2, "서버"])
                window.put(third, -900, -900)  # 창 밖에 놓으면 그 세션만 따로 뜬다
                popped = app.work[1]
                self.assertEqual((window.own(), popped.own()), ([first, ("codex", 1)], [third]))
                popped.root.update()
                popped.put(third, -900, -900)  # 탭이 하나뿐인 창은 더 늘지 않는다
                self.assertEqual(len(app.work), 2)
                popped.close()  # 닫으면 탭은 남은 창으로 돌아간다
                self.assertEqual(window.own(), [third, first, ("codex", 1)])
                window.put(third, -900, -900)
                popped = app.work[1]
                popped.root.geometry("+0+0")
                window.root.geometry("+560+0")
                popped.root.update()
                # 두 창이 겹치는 화면에서도 되게, 끌던 창에 가리지 않는 오른쪽 끝에 놓는다
                x = window.root.winfo_rootx() + window.root.winfo_width() - 40
                popped.put(third, x, window.root.winfo_rooty() + 40)  # 다시 합치기
                self.assertEqual((app.work, window.own()), ([window], [first, ("codex", 1), third]))  # 놓은 쪽 끝에 들어간다
                window.root.iconify()
                app.open_work("내 PC", 2)  # 아바타를 누르면 최소화한 창이 다시 올라온다
                window.root.update()
                self.assertEqual(window.root.state(), "normal")
                app.remove_session("내 PC", 2, third)
                app.remove_session("내 PC", 2, ("codex", 1))
                app.remove_session("내 PC", 2, first)  # 마지막 하나는 남는다
                self.assertEqual((app.sessions_of("내 PC", 2), window.own()), ([first], [first]))
                with mock.patch.object(sys.modules["workwindow"], "ask_avatar", lambda *a: ("서버", "linux")):
                    window.edit()
                app.root.update()
                self.assertEqual(config.load_jobs("내 PC")[2]["role"], "linux")
                self.assertIn("서버", window.root.title())
            finally:
                app.quit()


class SetupNodeTest(unittest.TestCase):
    def test_makes_a_key_and_sends_only_the_public_one(self):
        with tempfile.TemporaryDirectory() as home:
            calls = []

            def run(command, **more):
                calls.append((command, more.get("input")))
                if command[0] == "ssh-keygen":
                    for suffix, text in ("", "SECRET"), (".pub", "ssh-ed25519 PUBLIC me"):
                        with open(command[-1] + suffix, "w") as f:
                            f.write(text)
                return mock.Mock(returncode=0)

            with mock.patch.object(setup_node.os.path, "expanduser", lambda _: home), mock.patch("builtins.print"):
                self.assertTrue(setup_node.setup("me@10.0.0.5", run))
                self.assertFalse(setup_node.setup("-oProxyCommand=x", run))
            self.assertEqual([c[0] for c, _ in calls], ["ssh-keygen", "ssh", "ssh"])
            self.assertEqual(calls[1][0][:3], ["ssh", "--", "me@10.0.0.5"])
            self.assertEqual(calls[1][1], b"\nssh-ed25519 PUBLIC me\n")


class AppSessionTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        patch = mock.patch.object(appsessions.os.path, "expanduser", lambda _: self.folder.name)
        patch.start()
        self.addCleanup(patch.stop)
        appsessions._seen.clear()

    def write(self, talk, where, *messages):
        day = os.path.join(self.folder.name, ".claude", "projects", "-w-app")
        os.makedirs(day, exist_ok=True)
        with open(os.path.join(day, talk + ".jsonl"), "a", encoding="utf-8") as f:
            for kind, message in messages:
                f.write(json.dumps({"type": kind, "cwd": "/w/app", "entrypoint": where,
                                    "timestamp": f"2026-01-02T03:04:0{len(message)}.000Z", "message": message}) + "\n")

    def test_states_until_done(self):
        tracker = Tracker("pc")
        self.write("abc", "claude-desktop", ("user", {"content": "해 줘"}))
        tracker.update(appsessions.look("pc", set(), True))
        self.assertEqual(tracker.cats["app:abc"].state, "busy")
        self.write("abc", "claude-desktop", ("assistant", {"content": [{"type": "text", "text": "끝"}],
                                                           "stop_reason": "end_turn", "id": "m"}))
        news = tracker.update(appsessions.look("pc", set(), True))
        self.assertEqual([s.state for s in news], ["done"])
        self.assertEqual(sender.why_not(tracker.cats["app:abc"]), "app")

    def test_what_is_left_out(self):
        for talk, where in ("t", "cli"), ("s", "sdk-cli"), ("a", "claude-desktop"):
            self.write(talk, where, ("user", {"content": "x"}))
        talks = lambda *args: sorted(s.talk for s in appsessions.look("pc", *args))
        self.assertEqual(talks(set(), True), ["a"])
        self.assertEqual(talks(set(), False), ["a", "t"])
        self.assertEqual(talks({"a"}, True), [])


class CodexSendTest(unittest.TestCase):
    def run_send(self, text, code=0, found=("codex",)):
        with mock.patch.object(codex, "command", lambda: found and list(found)), \
                mock.patch.object(codex.subprocess, "run", return_value=mock.Mock(returncode=code)) as run:
            return sender.send(None, 0, text, "codex:abc"), run

    def test_text_goes_as_one_argument_without_a_shell(self):
        why, run = self.run_send('-x "q" & del *\n$HOME')
        self.assertEqual(why, "")
        self.assertEqual(run.call_args.args[0], ["codex", "queue", "--thread", "abc", '--message=-x "q" & del *\n$HOME'])
        self.assertNotIn("shell", run.call_args.kwargs)

    def test_failures(self):
        self.assertEqual(self.run_send("a", code=1)[0], "queue-failed")
        self.assertEqual(self.run_send("a", found=None)[0], "no-codex")
        why, run = self.run_send("가" * 20000)
        self.assertEqual((why, run.called), ("too-long", False))
        for why in "queue-failed", "no-codex", "too-long", "codex-queued":
            self.assertIn(why, sender.WHY_NOT)

    def test_windows_npm_shim_is_not_run_through_cmd(self):
        with tempfile.TemporaryDirectory() as folder:
            script = os.path.join(folder, "node_modules", "@openai", "codex", "bin", "codex.js")
            os.makedirs(os.path.dirname(script))
            open(script, "w").close()
            paths = {"codex": os.path.join(folder, "codex.CMD"), "node": os.path.join(folder, "node.exe")}
            with mock.patch.object(codex.shutil, "which", lambda name, path=None: paths.get(name)):
                self.assertEqual(codex.command(), [paths["node"], script])
                os.remove(script)
                self.assertIsNone(codex.command())


class CodexNodeTest(unittest.TestCase):
    """노드에 보내는 것과 같은 방법(python3 -c)으로 이 파일을 돌려 본다."""

    class Node:
        def __init__(self, folder):
            self.folder, self.calls = folder, []

        def run(self, script, source, verb, talk, data=b""):
            self.calls.append((script, verb, talk, data))
            done = subprocess.run([sys.executable, "-c", source, verb, talk], input=data, stdout=subprocess.PIPE,
                                  env=dict(os.environ, CODEX_HOME=self.folder, PATH=""), timeout=20)
            return done.stdout.decode("utf-8")

    def test_look_read_and_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            day = os.path.join(folder, "sessions", "2026", "01", "02")
            os.makedirs(day)
            lines = [{"type": "session_meta", "payload": {"id": "abc", "cwd": "/w/app", "source": "cli"}},
                     {"type": "event_msg", "timestamp": "2026-01-02T03:04:05.000Z",
                      "payload": {"type": "task_complete", "last_agent_message": "끝 🙂"}}]
            with open(os.path.join(day, "rollout-x-abc.jsonl"), "w", encoding="utf-8") as f:
                f.write("".join(json.dumps(x) + "\n" for x in lines))
            node = self.Node(folder)
            (session,) = codex.look("vm", node)
            self.assertEqual((session.machine, session.state, session.cwd, session.talk, session.block),
                             ("vm", "idle", "/w/app", "codex:abc", "codex-solo"))
            self.assertEqual([text for text, _ in answers.read(session.talk, node).answers], ["끝 🙂"])
            self.assertEqual(sender.send(node, 0, "해 줘; rm -rf /", session.talk), "no-codex")
            self.assertEqual(node.calls[-1][1:], ("queue", "abc", "해 줘; rm -rf /".encode()))
            self.assertNotIn("rm -rf", node.calls[-1][0])

    def test_waiting_blocks_sending_and_real_window_takes_only_ids(self):
        waiting = Session("pc", "codex:abc", "waiting", "/w", block="codex", talk="codex:abc")
        self.assertEqual(sender.why_not(waiting), "waiting")
        with self.assertRaises(OSError):
            realwindow.open_codex(None, "codex:--last; x")


class CodexTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        old = os.environ.get("CODEX_HOME")
        os.environ["CODEX_HOME"] = self.folder.name
        self.addCleanup(lambda: os.environ.pop("CODEX_HOME") if old is None else os.environ.update(CODEX_HOME=old))
        codex._seen.clear()
        day = os.path.join(self.folder.name, "sessions", "2026", "12", "29")
        os.makedirs(day)
        self.path = os.path.join(day, "rollout-2026-12-29T10-00-00-abc.jsonl")
        self.tracker = Tracker("pc")

    def write(self, kind, payload):
        with open(self.path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"timestamp": "2026-12-29T10:00:00.000Z", "type": kind, "payload": payload}) + "\n")

    def see(self):
        news = self.tracker.update(codex.look("pc"))
        return [s.state for s in self.tracker.cats.values()], len(news)

    def test_work_done_abort_and_error(self):
        self.write("session_meta", {"id": "abc", "cwd": "/w/api", "source": "cli"})
        self.assertEqual(self.see(), (["idle"], 0))
        self.write("event_msg", {"type": "task_started"})
        self.assertEqual(self.see(), (["busy"], 0))
        self.write("event_msg", {"type": "task_complete", "last_agent_message": "끝"})
        self.assertEqual(self.see(), (["done"], 1))
        self.tracker.seen("codex:abc")
        self.assertEqual(self.see(), (["idle"], 0))
        self.write("event_msg", {"type": "task_started"})
        self.see()
        self.write("event_msg", {"type": "turn_aborted", "reason": "interrupted"})
        self.assertEqual(self.see(), (["idle"], 0))
        self.write("event_msg", {"type": "task_started"})
        self.see()
        self.write("event_msg", {"type": "task_complete", "last_agent_message": None, "error": {"message": "x"}})
        self.assertEqual(self.see(), (["stopped"], 1))
        reading = answers.read("codex:abc")
        self.assertEqual([text for text, _ in reading.answers], ["끝"])
        self.assertTrue(reading.unanswered)
        self.assertEqual(sender.why_not(self.tracker.cats["codex:abc"]), "")

    def test_skips_subagents_old_files_and_unknown_shapes(self):
        self.write("session_meta", {"id": "abc", "cwd": "/w", "source": {"subagent": "review"}})
        self.assertEqual(codex.look("pc"), [])
        codex._seen.clear()
        os.remove(self.path)
        self.write("session_meta", {"id": "abc", "cwd": "/w"})
        os.utime(self.path, (0, 0))
        self.assertEqual(codex.look("pc"), [])
        os.remove(self.path)
        codex._seen.clear()
        self.write("other", {})
        self.assertEqual(codex.look("pc"), [])


class ResumeTest(unittest.TestCase):
    def test_commands_resume_the_tabs_conversation(self):
        with mock.patch.object(connect, "found", lambda tool: [tool]):
            self.assertIn("claude", connect.resume_command("claude", "~", "abc-1")[-1])
            self.assertIn("--resume", connect.resume_command("claude", "~", "abc-1")[-1])
            self.assertIn("abc-1", connect.resume_command("codex", "~", "abc-1")[-1])
        self.assertEqual(connect.resume_args("claude", ""), ["--resume"])
        self.assertEqual(connect.resume_args("codex", ""), ["resume", "--include-non-interactive"])
        opened = []
        with mock.patch.object(realwindow, "_terminal", opened.append):
            realwindow.open_resume("me@host", "~/my lab", "codex", ["resume", "abc-1"])
        self.assertEqual(opened[0][:4], ["ssh", "-t", "--", "me@host"])
        self.assertEqual(shlex.split(opened[0][4])[-4:], ["~/my lab", "codex", "resume", "abc-1"])


class HelpTest(unittest.TestCase):
    def test_starts_folded_and_fills_both_systems(self):
        root = tk.Tk()
        try:
            window = helpwindow.HelpWindow(root, round)
            self.assertEqual((window.opened, window.buttons), (set(), []))
            typed = dict(address="me@10.0.0.5", name="study", work="~/my lab")
            for system, folder in (("windows", "C:\\my apps\\dot-crew"), ("linux", "~/my apps/dot-crew")):
                window.choose(system)
                for key, value in dict(typed, folder=folder).items():
                    window.typed[key].set(value)
                cards = helpwindow.commands(system, folder=folder, **typed)
                for index in range(1, len(cards) + 1):
                    if index not in window.opened:
                        window.toggle(index)
                wanted = [c for _, _, steps in cards for _, c in steps if c]
                self.assertEqual(len(window.buttons), len(wanted))
                for button, command in zip(window.buttons, wanted):
                    button.invoke()
                    self.assertEqual(root.clipboard_get(), command)
                self.assertIn("ssh-keygen -R 10.0.0.5", wanted)
                self.assertIn("tmux new -s work -c ~/'my lab' claude", wanted)
                self.assertFalse([c for c in wanted if "{folder}" in c or "{address}" in c or "{name}" in c])
                join = {"windows": "cd 'C:\\my apps\\dot-crew'; python hooks.py install 'study'",
                        "linux": "cd ~/'my apps/dot-crew' && python3 hooks.py install study"}[system]
                self.assertIn(join, wanted)
            window.toggle(1)
            self.assertNotIn(1, window.opened)
        finally:
            root.destroy()

    def test_bad_address_and_empty_fields_use_the_examples(self):
        self.assertEqual(helpwindow.commands(address="a b; rm"), helpwindow.commands())
        for system in "windows", "linux":
            steps = {title: steps for title, _, steps in helpwindow.commands(system)}
            node = [command for _, command in steps["노드 준비"] if command]
            self.assertFalse([c for c in node if "claude" in c or "codex" in c])  # 설치는 연결 카드에만
        self.assertEqual(helpwindow.numbers(steps["노드 준비"]), ["1-1", "1-2", "2-1", "2-2", "3", "4", "5"])

    def test_quotes_in_folders_cannot_break_out(self):
        self.assertEqual(helpwindow.powershell("a'b $x \u2019"), "'a''b $x \u2019\u2019'")
        self.assertEqual(helpwindow.shell("/w/x; rm -rf y"), "'/w/x; rm -rf y'")


class SpriteTest(unittest.TestCase):
    def test_every_state_and_role_has_a_picture(self):
        self.assertEqual(set(sprites.STATES), set(sessions.ORDER))
        root = tk.Tk()
        try:
            sheet = tk.PhotoImage(master=root, file=sprites.SHEET)
            self.assertEqual((sheet.width(), sheet.height()),
                             (sprites.WIDTH * len(sprites.STATES) * 2, sprites.HEIGHT * len(sprites.ROLES)))
            for role in sprites.ROLES:
                for state in sprites.STATES:
                    for frame in 0, 1:
                        made = sprites.cut(sheet, state, frame, role, 2)
                        self.assertEqual((made.width(), made.height()), (sprites.WIDTH * 2, sprites.HEIGHT * 2))
                        self.assertFalse(made.transparency_get(sprites.WIDTH, sprites.HEIGHT), (role, state, frame))
        finally:
            root.destroy()

    def test_role_comes_from_folder_then_machine_then_hash(self):
        for machine, cwd, role in [("pc", "C:\\x\\my-aws-lab", "aws"), ("docker", "/home/me/blog", "linux"),
                                   ("docker", "/home/me/TAC", "network"), ("pc", "/w/Portfolio-Site/", "dev"),
                                   ("node1", "/w/shadow", sprites.role_for("node1", "/w/shadow"))]:
            self.assertEqual(sprites.role_for(machine, cwd), role)
        self.assertIn(sprites.role_for("", ""), sprites.ROLES)


if __name__ == "__main__":
    unittest.main()
