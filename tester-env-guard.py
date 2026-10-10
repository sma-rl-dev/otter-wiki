#!/usr/bin/env python3
"""Check this run's Docker identities before any destructive Compose operation."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def require(condition, message):
    if not condition:
        raise SystemExit("tester-env guard: " + message)


def docker(*args):
    result = subprocess.run(["docker", *args], capture_output=True, text=True)
    if result.returncode:
        sys.stderr.write(result.stderr)
        raise SystemExit(result.returncode)
    return result.stdout


mode = sys.argv[1]
require(mode in {"scope", "absent", "normalize"}, "unknown guard mode")
env = os.environ
run_id, port = env["RUN_ID"], env["PORT"]
require(re.fullmatch(r"[a-z0-9_.-]+", run_id), "invalid run id")
require(port.isdigit() and 1 <= int(port) <= 65535, "invalid port")
require(env.get("TESTER_ENV_RUN_ID", run_id) == run_id, "run-id flag/env collision")
labels = {"tester-env.project": env["TESTER_ENV_PROJECT"],
          "tester-env.app": env["TESTER_ENV_APP"],
          "tester-env.scenario": env["TESTER_ENV_SCENARIO"],
          "tester-env.run_id": run_id}
require(all(re.fullmatch(r"[A-Za-z0-9_.-]+", v) for v in labels.values()),
        "invalid ownership label")
require(labels["tester-env.app"] == "otter-wiki", "app scope collision")
suffix = "" if run_id == "default" else "-" + run_id
name = "tester-env-otter-wiki" + suffix
normalizer = name + "-normalizer"
require(env["CONTAINER_NAME"] == name and env["PROJECT"] == name,
        "container/Compose project collision")
require(env["NORMALIZER_NAME"] == normalizer, "normalizer name collision")
root, data = Path(env["SCRIPT_DIR"]), Path(env["DATA_DIR"])
require(root.is_absolute() and root.resolve() == root, "nonphysical source path")
require((root / ".git").is_file() or (root / ".git").is_dir(),
        "source root has no Git file/directory marker")
require(data == root / ".tester-env" / ("app-data" + suffix)
        and data.resolve() == data, "data path escaped or symlinked")
require(not data.exists() or data.is_dir(), "data path is not a directory")
for directory in (root, data.parent):
    if directory.exists():
        require(directory.stat().st_uid == int(env["HOST_UID"])
                and not directory.stat().st_mode & 0o022, "nonprivate data parent")
image_name = env["IMAGE_NAME"]
protected = r"(?:^|/)alevern/chromium-browser(?::|@|$)"
require(not re.search(protected, image_name), "protected browser image")
filters = [["label=com.docker.compose.project=" + name],
           ["label=" + key + "=" + value for key, value in labels.items()],
           ["name=^/(" + re.escape(name) + "|" + re.escape(normalizer) + ")$"]]
ids = set()
for group in filters:
    args = ["ps", "-aq", "--no-trunc"]
    for value in group:
        args.extend(["--filter", value])
    found = docker(*args).splitlines()
    require(all(re.fullmatch(r"[0-9a-f]{64}", value) for value in found),
            "malformed container listing")
    ids.update(found)
image = None
if ids or mode == "normalize":
    images = json.loads(docker("image", "inspect", image_name))
    require(isinstance(images, list) and len(images) == 1, "ambiguous image")
    image = images[0]
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", image["Id"]), "invalid image ID")
    require(image["Config"].get("Entrypoint") == ["/entrypoint.sh"],
            "unexpected ownership-normalization entrypoint")
if ids:
    containers = json.loads(docker("inspect", *sorted(ids)))
    require(isinstance(containers, list) and len(containers) == len(ids)
            and {c["Id"] for c in containers} == ids, "inspect/list mismatch")
    for container in containers:
        config, host = container["Config"], container["HostConfig"]
        actual_name = container["Name"].removeprefix("/")
        require(not actual_name.startswith("chromium-ls")
                and not re.search(protected, config["Image"]), "protected browser")
        require(actual_name in {name, normalizer}, "unexpected project container")
        actual_labels = config.get("Labels") or {}
        require(all(actual_labels.get(k) == v for k, v in labels.items()),
                "ownership label mismatch")
        require(actual_labels.get("com.docker.compose.project") == name
                and actual_labels.get("com.docker.compose.service") == "web",
                "Compose project/service mismatch")
        oneoff = actual_name == normalizer
        require(actual_labels.get("com.docker.compose.oneoff", "").lower()
                == str(oneoff).lower(), "unexpected one-off identity")
        require(config["Image"] == image_name and container["Image"] == image["Id"],
                "image name/ID mismatch")
        mounts = container["Mounts"]
        require(len(mounts) == 1 and mounts[0].get("Type") == "bind"
                and mounts[0].get("Source") == str(data)
                and mounts[0].get("Destination") == "/app-data"
                and mounts[0].get("RW") is True, "app-data mount mismatch")
        require(host.get("NetworkMode") == "bridge"
                and set(container["NetworkSettings"].get("Networks", {})) <= {"bridge"},
                "unexpected network")
        bindings = host.get("PortBindings") or {}
        if oneoff:
            require(not bindings and config.get("Cmd") == ["true"],
                    "unexpected normalizer command/ports")
        else:
            require(set(bindings) == {"80/tcp"} and len(bindings["80/tcp"]) == 1,
                    "unexpected published ports")
            binding = bindings["80/tcp"][0]
            require(binding.get("HostPort") == port
                    and binding.get("HostIp") in {"", "0.0.0.0"}, "port mismatch")
        values = dict(value.split("=", 1) for value in config.get("Env", []))
        require(values.get("PUID") == env["HOST_UID"]
                and values.get("PGID") == env["HOST_GID"], "UID/GID mismatch")
if mode in {"absent", "normalize"}:
    require(not ids, "owned containers remain; refuse data removal/normalization")
