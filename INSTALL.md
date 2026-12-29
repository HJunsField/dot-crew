# 설치 가이드

처음 설치하는 Windows PC를 기준으로, 위에서부터 순서대로 따라 하면 됩니다.
**리눅스 PC에서 관리하려면 [리눅스에서 관리하기](#리눅스에서-관리하기)**, **Windows 컴퓨터를 노드로 쓰려면 [Windows 노드](#windows-노드-wsl)** 를 보세요.

| 하고 싶은 것 | 필요한 단계 |
| :- | :- |
| 화면만 구경하기 | 1, 2, 3 |
| 이 PC의 Claude Code 세션 보기 | 1, 2, 4, 5 |
| 창에서 지시해 작업시키기 | 1, 2, 4, 5 (노드는 6까지) |
| 다른 컴퓨터(노드)의 세션도 보기 | 1~7 |

명령은 모두 **PowerShell**에서 칩니다. "노드에서"라고 적힌 것만 노드의 터미널에서 칩니다.
`사용자이름`과 `192.168.0.10`은 자기 것으로 바꿔 넣으세요.

- [1. 필요한 것](#1-필요한-것)
- [2. 내려받기](#2-내려받기)
- [3. 구경해 보기](#3-구경해-보기)
- [4. Claude Code 준비](#4-claude-code-준비)
- [5. 켜기](#5-켜기)
- [6. 노드 연결](#6-노드-연결)
- [7. 훅 넣기 (선택)](#7-훅-넣기-선택)
- [업데이트](#업데이트) · [지우기](#지우기) · [문제 해결](#문제-해결)

## 1. 필요한 것

| 것 | 버전 | 언제 |
| :- | :- | :- |
| Windows | 10(1809 이상) 또는 11 | 항상 |
| Python | 3.10 이상, tkinter 포함 | 항상 |
| Git | 아무 버전 | 내려받기(ZIP으로 받으면 없어도 됨), 이 PC에 훅 넣기 |
| Claude Code | 2.1.247 이상 | 세션 보기와 글 넣기 |

먼저 있는지 확인합니다.

```powershell
python --version
python -c "import tkinter; print('tkinter OK')"
git --version
```

없으면 설치합니다.

```powershell
winget install Python.Python.3.13
winget install Git.Git
```

설치한 뒤에는 **PowerShell 창을 닫고 새로 열어야** 명령이 잡힙니다.

- `python`을 쳤는데 Microsoft Store가 열리면 [python.org](https://www.python.org/downloads/windows/)에서 받아 설치하고, 첫 화면의 **Add python.exe to PATH**를 켭니다.
- `tkinter`에서 오류가 나면 Python 설치 프로그램을 다시 켜고 **Modify → tcl/tk and IDLE**을 켭니다.

## 2. 내려받기

설치할 폴더를 먼저 정하세요. 바로가기가 이 폴더를 가리키므로, 나중에 옮기면 바로가기를 다시 만들어야 합니다.

```powershell
cd $env:USERPROFILE
git clone https://github.com/HJunsField/dot-crew.git
cd dot-crew
```

Git이 없으면 GitHub 페이지의 **Code → Download ZIP**으로 받아 압축을 풀고, 그 폴더에서 PowerShell을 엽니다.

이어서 SSH 라이브러리를 이 폴더의 `libs`에 깝니다. 다른 Python 프로그램에는 영향이 없습니다.

```powershell
python -m pip install --target libs -r requirements.txt
```

마지막 줄에 `Successfully installed ...`가 보이면 됩니다. 이 PC의 세션만 볼 거면 건너뛰어도 되지만, 3단계(구경)에는 필요합니다.

## 3. 구경해 보기

진짜 세션이나 노드 없이, 가짜 세션으로 창을 띄워 봅니다. 설정 파일은 건드리지 않습니다.

```powershell
python tests/demo.py
```

캐릭터 여러 명이 뜨면 Python과 라이브러리는 준비된 것입니다. 창을 닫으면 끝납니다.
("시켜 주세요" 캐릭터는 PC마다 하나씩 있는 작업용입니다. 누르면 작업 창이 열립니다.)

## 4. Claude Code 준비

```powershell
claude --version
```

버전이 안 나오면 설치합니다. ([공식 설치 문서](https://code.claude.com/docs/en/setup))

```powershell
irm https://claude.ai/install.ps1 | iex
```

새 PowerShell 창을 열고 `claude`를 한 번 켜서 로그인합니다. Claude Code를 쓸 수 있는 유료 계정(Pro, Max, Team, Enterprise 또는 Console)이 필요합니다.

`claude`를 찾을 수 없다고 나오면 `%USERPROFILE%\.local\bin`이 PATH에 있는지 확인하세요.

마지막으로 dot-crew가 쓰는 명령이 되는지 봅니다. 오류 없이 목록(`[ ... ]`)이 나오면 됩니다.

```powershell
claude agents --json
```

### Claude 데스크톱 앱만 쓴다면

4단계를 건너뛰어도 됩니다. 앱의 Code 탭에서 일하면 `· 앱` 캐릭터가 나타납니다(보기만). [README](README.md#claude-앱-claude-명령-설치-없이)를 보세요.

### Codex도 쓴다면

설치할 것이 더 없습니다. 이 PC나 노드에서 [Codex CLI](https://github.com/openai/codex)를 켜고 말을 걸면 `· Codex` 캐릭터가 나타납니다.
Codex만 쓰는 PC라면 4단계의 Claude Code 설치는 건너뛰어도 됩니다. 되는 것과 안 되는 것은 [README의 Codex](README.md#codex)를 보세요.

## 5. 켜기

바탕 화면에 바로가기를 만듭니다.

```powershell
python shortcut.py
```

**dot-crew** 바로가기를 두 번 누르면 켜집니다. 자동 시작은 넣지 않습니다.

- 바로가기 없이 켜기: `Start-Process pythonw dotcrew.pyw`
- 확인: 아무 폴더에서 `claude`를 켜고 말을 걸면, 몇 초 안에 캐릭터가 나타나 "일하는 중"이 됩니다.
- 처음 여는 폴더라면 "이 폴더를 믿나요?"에 답해야 캐릭터가 나타납니다.

**창에서 바로 시키기:** **내 PC** 캐릭터를 누르고 지시를 쓴 뒤 Ctrl+Enter. 탭, 아바타, 권한은 [README의 작업 시키기](README.md#작업-시키기)를 보세요.

이 PC만 쓸 거면 여기서 끝입니다.

## 6. 노드 연결

노드(다른 리눅스 컴퓨터나 VM)마다 한 번씩 합니다.

### 6-1. 노드에서: SSH, tmux, Claude Code

Ubuntu / Debian:

```bash
sudo apt update
sudo apt install -y openssh-server tmux curl python3
sudo systemctl enable --now ssh
```

Rocky / RHEL 계열:

```bash
sudo dnf install -y openssh-server tmux curl python3
sudo systemctl enable --now sshd
```

SSH가 **이미 깔려 있으면 켜기만** 하면 됩니다. (Ubuntu / Debian은 `ssh`, Rocky / RHEL은 `sshd`)

```bash
sudo systemctl enable --now ssh
```

Claude Code를 깔고, `claude`를 한 번 켜서 로그인합니다. **이미 깔려 있으면** 설치 명령은 건너뛰고 켜기만 합니다.

```bash
claude
```

설치 명령은 이렇습니다.

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

Codex를 노드에서 로그인할 때 브라우저가 `127.0.0.1:1455`에 연결할 수 없다고 하면, 관리하는 PC에서 아래처럼 들어가 `codex`를 다시 켜세요. (앱의 **[설치·로그인]** 으로 켜면 저절로 이어집니다.)

```bash
ssh -L 1455:127.0.0.1:1455 사용자이름@192.168.0.10
```

노드의 주소와 지문을 적어 둡니다. 6-2에서 씁니다.

```bash
hostname -I
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

방화벽(ufw)을 쓰면 `sudo ufw allow ssh`로 열고, 아래 한 줄로 [+]에 넣을 주소를 볼 수 있습니다.

```bash
echo "$(whoami)@$(hostname -I | cut -d' ' -f1)"
```

VM이라면 네트워크가 이 PC에서 닿는 방식(브리지 또는 호스트 전용)이어야 합니다. 방화벽이 있으면 22번 포트를 열어 주세요.

### 6-2. 이 PC에서: [+]

창의 **[+]** 를 눌러 `사용자이름@192.168.0.10`을 넣고 **[연결]** 을 누릅니다.

처음 연결하는 컴퓨터면 터미널 창이 뜹니다.

1. 지문이 6-1에서 적은 것과 **같을 때만** `yes`를 칩니다.
2. 노드의 비밀번호를 칩니다. (글자가 안 보입니다. dot-crew는 비밀번호를 보지 않습니다.)

SSH 열쇠가 없으면 만들어 노드에 넣고, 끝나면 노드가 더해집니다. 다음부터는 켤 때 자동으로 연결됩니다.
이 열쇠에는 암호(passphrase)가 없어서, 이 PC에 들어온 사람은 노드에도 들어갈 수 있습니다.

이름은 주소로 붙습니다. [+] 목록의 **[설정]** 에서 이름, 주소, 작업 폴더를 바꾸거나 지웁니다.
이름에 `linux`, `aws`, `network` 같은 낱말을 넣으면 그 직무 옷을 입을 수 있습니다. (폴더 이름에 든 낱말이 먼저입니다.)

직접 고치려면 `config.example.json`을 `config.json`으로 복사해 고치고 창을 다시 켭니다. 예시의 두 번째 노드가 필요 없으면 지우세요.

```powershell
Copy-Item config.example.json config.json
notepad config.json
```

```json
{
  "local": { "name": "내 PC" },
  "vms": [
    { "name": "docker", "ssh": "사용자이름@192.168.0.10" },
    { "name": "study", "ssh": "사용자이름@192.168.0.11", "every": 10 }
  ]
}
```

`every`는 상태를 읽는 간격(초)입니다. 안 적으면 2초이고 1에서 45까지 됩니다. `config.json`은 git에 올라가지 않습니다.

### 6-3. 노드에서 직접 켠 세션은 tmux 안에서

작업 창으로 시키는 것은 tmux가 필요 없습니다. 노드의 터미널에서 직접 켠 세션에 창에서 글을 넣으려면 노드의 Claude Code를 tmux 안에서 켜야 합니다.

```bash
tmux new -s work
claude
```

- 빠져나오기: `Ctrl+B`를 누른 뒤 `D`
- 다시 붙기: `tmux attach -t work`

## 7. 훅 넣기 (선택)

Claude가 뒤에서 서버 같은 명령을 켜 두면, 답이 끝나도 계속 "일하는 중"으로 보입니다. 훅을 넣으면 답이 끝난 때를 정확히 압니다.
이름은 `config.json`에 적은 이름입니다. 이 PC는 `내 PC`입니다.

```powershell
python hooks.py install "docker"
python hooks.py install "내 PC"
```

- 노드에는 `python3`이, 이 PC에 넣으려면 Git for Windows가 있어야 합니다.
- `~/.claude/settings.json`은 백업한 뒤 합칩니다.
- 훅은 상태, 시각, 세션 번호만 `~/.local/share/dot-cat/state/`에 적습니다. 글 내용은 적지 않습니다.
- 폴더 하나에만 먼저 시험하려면 뒤에 `--folder "~/시험-폴더"`를 붙입니다.

## 리눅스에서 관리하기

화면이 있는 Ubuntu / Debian 데스크톱 기준입니다.

```bash
sudo apt update && sudo apt install -y python3-tk python3-pip git openssh-client fonts-nanum libnotify-bin
git clone https://github.com/HJunsField/dot-crew.git ~/dot-crew
cd ~/dot-crew && python3 -m pip install --target libs -r requirements.txt
cd ~/dot-crew && python3 shortcut.py
```

- 마지막 명령은 앱 목록에 dot-crew를 만듭니다. 바로 켜려면 `python3 dotcrew.pyw`입니다.
- 이 PC의 세션에 글을 넣으려면 tmux 안에서 `claude`를 켭니다.
- [터미널에서 열기]는 tmux 안의 세션만 새 터미널로 엽니다.
- 노드 연결은 6단계와 같습니다.
- 업데이트: `cd ~/dot-crew && git pull`

## Windows 노드 (WSL)

Windows 자체는 노드가 될 수 없습니다(노드는 `sh`와 tmux가 필요합니다). 그 컴퓨터의 WSL(Ubuntu)을 노드로 씁니다.
바깥에서 닿게 하는 mirrored 모드는 Windows 11 22H2 이상에서 됩니다.
([네트워크](https://learn.microsoft.com/windows/wsl/networking) · [systemd](https://learn.microsoft.com/windows/wsl/systemd))

1. 관리자 PowerShell에서 `wsl --install` 뒤 다시 시작합니다.
2. `%USERPROFILE%\.wslconfig`에 적습니다.
   ```ini
   [wsl2]
   networkingMode=mirrored
   ```
3. 관리자 PowerShell에서 22번 포트를 허락합니다.
   ```powershell
   New-NetFirewallHyperVRule -Name dot-crew-ssh -DisplayName dot-crew-ssh -Direction Inbound -VMCreatorId '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -Protocol TCP -LocalPorts 22
   ```
4. `wsl --shutdown` 뒤 `wsl`로 다시 들어가, 그 안에서 6-1의 Ubuntu 명령을 합니다. `systemctl`이 안 되면 `/etc/wsl.conf`의 `[boot]`에 `systemd=true`를 적습니다.
5. 주소는 그 Windows의 IP(`ipconfig`)입니다. WSL이 꺼지면 끊기니 WSL 창을 하나 켜 두세요.

## 업데이트

창을 닫고 설치한 폴더에서 합니다. `config.json`은 그대로 남습니다.

```powershell
git pull
python -m pip install --upgrade --target libs -r requirements.txt
```

ZIP으로 받았다면 새 ZIP을 풀고 `config.json`을 옮긴 뒤, 2단계의 라이브러리 설치와 5단계를 다시 합니다.

## 지우기

1. 훅을 넣었다면 먼저 뺍니다. 넣은 이름마다 합니다. 우리가 넣은 것만 지웁니다.
   ```powershell
   python hooks.py remove "docker"
   ```
2. 창을 닫고, 바탕 화면의 **dot-crew** 바로가기를 지웁니다.
3. 설치한 폴더를 지웁니다.

노드에 넣은 공개 열쇠까지 빼려면 노드의 `~/.ssh/authorized_keys`에서 그 줄을 지웁니다.

## 문제 해결

**바로가기를 눌러도 창이 안 뜰 때**는 설치한 폴더에서 아래처럼 켜면 오류 글이 보입니다.

```powershell
python dotcrew.pyw
```

| 보이는 말 | 할 일 |
| :- | :- |
| `No module named 'tkinter'` | 1단계의 tcl/tk 설치 |
| `pythonw.exe를 찾지 못했어요` | python.org의 Python으로 다시 설치 |
| `config.json이 이상해서 켜지 못했어요` | 함께 나온 줄 번호의 쉼표와 따옴표 확인 |
| `claude를 찾지 못했어요` | 4단계. 설치 뒤 dot-crew를 다시 켭니다 |
| `asyncssh를 깔아야 해요` | 2단계의 pip 명령. Python 버전을 바꿨다면 `libs` 폴더를 지우고 다시 깝니다 |
| `처음 보는 컴퓨터거나 지문이 바뀌었어요` | 6-2. 노드를 다시 만든 것이 맞다면 `ssh-keygen -R 192.168.0.10` 뒤에 다시 |
| `SSH 열쇠가 맞지 않아요` | 6-2의 [+]를 다시. 열쇠에 암호를 걸었는지 확인 |
| `컴퓨터에 닿지 않아요` | 노드가 켜져 있는지, `ping 192.168.0.10`, 주소가 바뀌지 않았는지 확인 |
| `tmux 밖이에요` | 그 세션에서 `/exit` 뒤, tmux 안에서 `claude --continue` |
| `시작을 못 봤어요` | Claude Code를 2.1.247 이상으로 업데이트 (`claude update`) |
