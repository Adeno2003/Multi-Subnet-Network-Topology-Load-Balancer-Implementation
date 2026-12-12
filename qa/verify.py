"""Run against this local Compose demo. Briefly stops app2, then starts it again."""
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:" + os.getenv("FRONTEND_PORT", "8080")
RESULTS = {}
NODES = {"app1", "app2"}


def command(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def compose(*args):
    return command("docker", "compose", *args)


def inspect_service(name):
    return json.loads(command("docker", "inspect", compose("ps", "-q", name)))[0]


def get(path):
    with urlopen(BASE + path, timeout=5) as response:
        assert response.status == 200
        body = json.load(response)
        assert body["node"] == response.headers["X-Backend"]
        return body


def check(name, value):
    RESULTS[name] = value
    print("PASS", name, value, flush=True)


def wait_for_both():
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        try:
            batch = [get("/api/node")["node"] for _ in range(4)]
            if set(batch) == NODES:
                return
        except (URLError, TimeoutError):
            pass
        time.sleep(.4)
    raise AssertionError("Both backends did not join the pool within 25 seconds")


def ten_requests():
    return [get("/api/node")["node"] for _ in range(10)]


def balanced(samples):
    assert Counter(samples) == {"app1": 5, "app2": 5}, samples
    assert all(a != b for a, b in zip(samples, samples[1:])), samples


def test_networks():
    gw = inspect_service("gateway")
    nodes = [inspect_service(n) for n in sorted(NODES)]
    gateway_networks = gw["NetworkSettings"]["Networks"]
    assert len(gateway_networks) == 2
    networks = json.loads(command("docker", "network", "inspect", *gateway_networks))
    by_label = {net["Labels"]["com.docker.compose.network"]: net for net in networks}
    public, private = by_label["public_subnet"], by_label["private_subnet"]
    assert not public["Internal"] and private["Internal"]
    assert public["IPAM"]["Config"][0]["Subnet"] != private["IPAM"]["Config"][0]["Subnet"]
    bindings = gw["HostConfig"]["PortBindings"]
    assert set(bindings) == {"80/tcp"} and bindings["80/tcp"] == [
        {"HostIp": "127.0.0.1", "HostPort": os.getenv("FRONTEND_PORT", "8080")}
    ]
    for node in nodes:
        assert set(node["NetworkSettings"]["Networks"]) == {private["Name"]}
        assert not node["HostConfig"]["PortBindings"]
    check("subnets", {key: net["IPAM"]["Config"][0]["Subnet"] for key, net in by_label.items()})
    check("published_ports", {"gateway": bindings, "app1": [], "app2": []})

    # Use only the two fixture IPs found in this Compose project.
    addresses = [node["NetworkSettings"]["Networks"][private["Name"]]["IPAddress"] for node in nodes]
    probe = """
import json, socket, sys
from urllib.request import urlopen

with urlopen('http://gateway/healthz', timeout=3) as response:
    assert response.status == 200
    assert json.load(response)['status'] == 'ok'
for ip in sys.argv[1:]:
    try:
        connection = socket.create_connection((ip, 9000), timeout=2)
    except OSError:
        continue
    connection.close()
    raise SystemExit('A public-only client reached a private backend directly')
"""
    command("docker", "run", "--rm", "--network", public["Name"], nodes[0]["Config"]["Image"],
            "python", "-c", probe, *addresses)
    check("public_only_client", "Gateway healthy; both direct private backend connections blocked")


def test_least_connections():
    with urlopen(BASE + "/least/api/work", timeout=8) as held:
        busy = held.readline().decode().strip()
        assert busy in NODES and busy == held.headers["X-Backend"]
        short = [get("/least/api/node")["node"] for _ in range(4)]
        assert set(short) == NODES - {busy}, (busy, short)
        assert held.read() == b"done\n"
    check("least_connections", {"busy": busy, "next_four": short})


def test_failover():
    try:
        compose("stop", "-t", "1", "app2")
        samples = ten_requests()
        assert samples == ["app1"] * 10, samples
        check("with_app2_stopped", samples)
    finally:
        compose("start", "app2")
    wait_for_both()
    samples = ten_requests()
    balanced(samples)
    check("after_restart", samples)


def run():
    wait_for_both()
    health = get("/healthz")
    assert health["status"] == "ok"
    check("health", health)
    test_networks()
    seq = ten_requests()
    balanced(seq)
    check("round_robin", seq)
    test_least_connections()
    test_failover()


if __name__ == "__main__":
    run()
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_text(json.dumps(RESULTS, indent=2) + "\n")
