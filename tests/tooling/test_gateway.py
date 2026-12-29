"""The load balancer, Compose and the runtime scripts have to agree on which API processes exist."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
NGINX = ROOT / "infra" / "nginx"


def _api_services() -> list[str]:
    services = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
    return sorted(name for name in services if name.startswith("api-"))


@pytest.mark.parametrize("mode", ["bridge", "host"])
def test_gateway_balances_every_api_process_by_least_connections(mode):
    upstream = (NGINX / mode / "upstream.conf").read_text()
    servers = re.findall(r"^\s*server\s+(\S+)", upstream, re.MULTILINE)
    assert "least_conn;" in upstream
    assert len(_api_services()) >= 2
    assert len(set(servers)) == len(_api_services())


def test_every_api_process_shares_state_through_redis():
    services = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
    for name in _api_services():
        environment = services[name]["environment"]
        assert "redis" in environment["MEETMIND_REDIS_URL"]
        assert environment["MEETMIND_NODE_ID"] == name


def test_access_log_leaves_out_the_socket_token():
    config = (NGINX / "nginx.conf").read_text()
    log_format = re.search(r"log_format\s+balanced(.*?);", config, re.DOTALL).group(1)
    for variable in ("$request ", '$request"', "$request_uri", "$args", "$query_string"):
        assert variable not in log_format
