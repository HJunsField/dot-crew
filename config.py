"""config.json을 읽고 살핀다. 틀렸으면 어디가 틀렸는지 한국어로 알린다. 창 자리는 window.json에 적는다."""
import json
import os
import re
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG, WINDOW = os.path.join(HERE, "config.json"), os.path.join(HERE, "window.json")
ADDRESS = re.compile(r"([\w.][\w.+-]*@)?\w[\w.:-]*")   # 사용자이름@주소, 또는 ~/.ssh/config에 적은 이름


class ConfigError(Exception):
    pass


def load(path=None):
    """설정. 파일이 없으면 이 PC만 본다."""
    try:
        with open(path or CONFIG, encoding="utf-8-sig") as f:
            config = json.load(f)
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as error:
        raise ConfigError(f"{error.lineno}번째 줄 근처의 쉼표나 따옴표를 살펴보세요.")
    except UnicodeDecodeError:
        raise ConfigError("UTF-8로 다시 저장하세요.")
    except (OSError, RecursionError):
        raise ConfigError("파일을 읽지 못했어요.")
    check(config)
    return config


def check(config):
    if not isinstance(config, dict):
        raise ConfigError("전체를 { }로 감싸야 해요.")
    local, vms = config.get("local", {}), config.get("vms", [])
    if not isinstance(local, dict):
        raise ConfigError('"local"은 { "name": "내 PC" } 모양이어야 해요.')
    if not isinstance(vms, list):
        raise ConfigError('"vms"는 [ ]로 감싼 목록이어야 해요.')
    if not isinstance(config.get("always_on_top", True), bool):
        raise ConfigError('"always_on_top"은 true나 false여야 해요.')
    if not isinstance(local.get("folder", ""), str):
        raise ConfigError('"local"의 "folder"는 글이어야 해요.')
    names = [local.get("name", "내 PC")]
    for number, vm in enumerate(vms, 1):
        if not isinstance(vm, dict) or not isinstance(vm.get("name"), str) or not isinstance(vm.get("ssh"), str):
            raise ConfigError(f'{number}번째 노드는 {{ "name": "이름", "ssh": "사용자@주소" }} 모양이어야 해요.')
        if not ADDRESS.fullmatch(vm["ssh"]):
            raise ConfigError(f"{number}번째 노드의 주소가 이상해요: {vm['ssh']}")
        if not isinstance(vm.get("folder", ""), str):
            raise ConfigError(f'{number}번째 노드의 "folder"는 글이어야 해요.')
        names.append(vm["name"])
    for one in [local, *vms]:
        every = one.get("every", 1)
        if type(every) not in (int, float) or not 1 <= every <= 45:  # 60초 동안 묻지 않으면 노드의 셸이 끝난다
            raise ConfigError(f"\"every\"는 1에서 45 사이의 숫자(초)여야 해요: {every}")
    for name in names:
        if not isinstance(name, str) or not name.strip():
            raise ConfigError("이름이 빈 노드가 있어요.")
        if names.count(name) > 1:
            raise ConfigError(f"이름이 겹쳐요: {name}")


def add_node(name, address, path=None):
    """노드 한 줄을 더한다. 나머지 설정은 그대로 둔다."""
    path = path or CONFIG
    config = load(path)
    config.setdefault("vms", []).append({"name": name, "ssh": address})
    check(config)
    save(path, config)


def update_local(new, path=None):
    """이 PC의 이름과 작업 폴더."""
    path = path or CONFIG
    config = load(path)
    old = config.get("local", {}).get("name", "내 PC")
    config["local"] = dict(config.get("local", {}), **new)
    if config["local"].get("name", "내 PC") != old:
        _move_jobs(config, old, config["local"]["name"])
    check(config)
    save(path, config)


def load_jobs(machine, path=None):
    """그 PC의 작업 아바타들. {번호: {"name": 이름, "folder": 폴더}}. 1번은 늘 있다."""
    jobs = {1: {}}
    try:
        for number, job in load(path or CONFIG).get("jobs", {}).get(machine, {}).items():
            jobs[int(number)] = {k: v for k, v in job.items() if k in ("name", "folder", "role") and isinstance(v, str)}
            if isinstance(job.get("tabs"), list):  # 세션 탭 [도구, 번호, 이름]
                jobs[int(number)]["tabs"] = job["tabs"]
    except (ConfigError, AttributeError, ValueError):
        pass  # 손으로 고치다 틀렸으면 1번만
    return dict(sorted(jobs.items()))


def save_job(machine, number, data, path=None):
    """작업 아바타 하나를 적는다. data가 None이면 지운다."""
    path = path or CONFIG
    config = load(path)
    jobs = config.setdefault("jobs", {}).setdefault(machine, {})
    if data is None:
        jobs.pop(str(number), None)
    else:
        jobs[str(number)] = dict(jobs.get(str(number), {}), **data)
    save(path, config)


def _move_jobs(config, old, new):
    """PC 이름이 바뀌거나(new) 지워질 때(None) 작업 아바타도 따라간다."""
    jobs = config.get("jobs", {}).pop(old, None)
    if jobs and new:
        config["jobs"][new] = jobs


def update_node(old, new, path=None):
    """이름이 old인 노드를 new로 바꾼다. new가 None이면 지운다. new에 없는 설정("every" 등)은 남긴다."""
    path = path or CONFIG
    config = load(path)
    vms = config.get("vms", [])
    spot = next((i for i, vm in enumerate(vms) if vm["name"] == old), None)
    if spot is None:
        raise ConfigError(f"{old} 노드가 config.json에 없어요.")
    if new is None:
        del vms[spot]
        _move_jobs(config, old, None)
    else:
        vms[spot] = dict(vms[spot], **new)
        if vms[spot]["name"] != old:
            _move_jobs(config, old, vms[spot]["name"])
    check(config)
    save(path, config)


def save(path, data):
    """반쯤 쓴 파일이 생기지 않게 옆에 다 쓴 뒤 한 번에 바꾼다."""
    handle, temp = tempfile.mkstemp(dir=os.path.dirname(path))
    with open(handle, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(temp, path)


def load_window(path=None):
    """지난번 창 자리. 없거나 망가졌으면 빈 것으로 친다."""
    try:
        with open(path or WINDOW, encoding="utf-8") as f:
            place = json.load(f)
        good = isinstance(place, dict) and all(type(place.get(k)) is int for k in ("x", "y", "width"))
        return place if good else {}
    except (OSError, ValueError, RecursionError):
        return {}
