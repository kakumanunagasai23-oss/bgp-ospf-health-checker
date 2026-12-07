import os

import pytest

from nethealth import parsers

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(os.path.dirname(HERE), "sample_outputs")


def read(device, name):
    with open(os.path.join(SAMPLES, device, name)) as f:
        return f.read()


@pytest.mark.parametrize("value,seconds", [
    ("18:05:11", 18 * 3600 + 5 * 60 + 11),
    ("00:04:12", 252),
    ("2d03h", 2 * 86400 + 3 * 3600),
    ("1w2d", 9 * 86400),
    ("5y12w", 5 * 365 * 86400 + 12 * 7 * 86400),
    ("never", None),
])
def test_uptime_to_seconds(value, seconds):
    assert parsers.uptime_to_seconds(value) == seconds


def test_uptime_rejects_garbage():
    with pytest.raises(ValueError):
        parsers.uptime_to_seconds("soon")


def test_bgp_summary_core():
    data = parsers.parse_bgp_summary(read("core-rtr-01", "show_ip_bgp_summary.txt"))
    assert data["router_id"] == "10.255.0.1"
    assert data["local_as"] == "65001"
    assert len(data["neighbors"]) == 2
    isp = data["neighbors"][1]
    assert isp["neighbor"] == "172.16.0.1"
    assert isp["remote_as"] == "65100"
    assert isp["state"] == "Established"
    assert isp["prefixes_received"] == 250


def test_bgp_summary_down_neighbor():
    data = parsers.parse_bgp_summary(read("edge-rtr-01", "show_ip_bgp_summary.txt"))
    down = [n for n in data["neighbors"] if n["neighbor"] == "172.16.0.5"][0]
    assert down["state"] == "Active"
    assert down["prefixes_received"] == 0


def test_bgp_admin_down_state_with_space():
    text = "10.1.1.1        4        65010       0       0        1    0    0 never    Idle (Admin)\n"
    n = parsers.parse_bgp_summary(text)["neighbors"][0]
    assert n["state"] == "Idle (Admin)"
    assert n["uptime_seconds"] is None


def test_ospf_neighbors():
    rows = parsers.parse_ospf_neighbors(read("edge-rtr-01", "show_ip_ospf_neighbor.txt"))
    assert [r["neighbor_id"] for r in rows] == ["10.255.0.1", "10.255.0.4"]
    assert rows[0]["state"] == "FULL" and rows[0]["role"] is None
    assert rows[1]["state"] == "INIT" and rows[1]["role"] == "DROTHER"
    assert rows[1]["interface"] == "GigabitEthernet0/2"


def test_route_summary():
    counts = parsers.parse_route_summary(read("core-rtr-01", "show_ip_route_summary.txt"))
    assert counts["ospf"] == 6
    assert counts["bgp"] == 262
    assert counts["connected"] == 4
    assert counts["total"] == 277
    assert "internal" not in counts
