from nethealth import checks

BGP = {"neighbors": [
    {"neighbor": "10.0.0.1", "remote_as": "65001", "state": "Established",
     "prefixes_received": 50, "up_down": "1d02h", "uptime_seconds": 93600},
    {"neighbor": "10.0.0.2", "remote_as": "65002", "state": "Idle",
     "prefixes_received": 0, "up_down": "00:10:00", "uptime_seconds": 600},
    {"neighbor": "10.0.0.3", "remote_as": "65003", "state": "Established",
     "prefixes_received": 5, "up_down": "00:00:45", "uptime_seconds": 45},
]}


def by_item(results):
    return {r.item: r for r in results}


def test_bgp_statuses():
    expected = [
        {"neighbor": "10.0.0.1", "remote_as": 65001, "min_prefixes": 10},
        {"neighbor": "10.0.0.2", "remote_as": 65002},
        {"neighbor": "10.0.0.3", "remote_as": 65003, "min_prefixes": 10},
        {"neighbor": "10.0.0.9", "remote_as": 65009},
    ]
    r = by_item(checks.check_bgp("r1", BGP, expected))
    assert r["10.0.0.1"].status == checks.OK
    assert r["10.0.0.2"].status == checks.CRIT
    assert r["10.0.0.3"].status == checks.WARN
    assert "prefixes" in r["10.0.0.3"].message and "flapping" in r["10.0.0.3"].message
    assert r["10.0.0.9"].status == checks.CRIT


def test_bgp_wrong_remote_as():
    r = checks.check_bgp("r1", BGP, [{"neighbor": "10.0.0.1", "remote_as": 64999}],
                         report_unexpected=False)
    assert r[0].status == checks.CRIT and "remote AS" in r[0].message


def test_bgp_unexpected_neighbors_reported():
    r = checks.check_bgp("r1", BGP, [{"neighbor": "10.0.0.1"}])
    unexpected = [x for x in r if "not in the intent" in x.message]
    assert {x.item for x in unexpected} == {"10.0.0.2", "10.0.0.3"}


def test_ospf_statuses():
    parsed = [
        {"neighbor_id": "1.1.1.1", "state": "FULL", "interface": "Gi0/0"},
        {"neighbor_id": "2.2.2.2", "state": "2WAY", "interface": "Gi0/1"},
        {"neighbor_id": "3.3.3.3", "state": "FULL", "interface": "Gi0/5"},
    ]
    expected = [
        {"neighbor_id": "1.1.1.1", "interface": "Gi0/0"},
        {"neighbor_id": "2.2.2.2"},
        {"neighbor_id": "3.3.3.3", "interface": "Gi0/3"},
        {"neighbor_id": "4.4.4.4"},
    ]
    r = by_item(checks.check_ospf("r1", parsed, expected))
    assert r["1.1.1.1"].status == checks.OK
    assert r["2.2.2.2"].status == checks.CRIT
    assert r["3.3.3.3"].status == checks.WARN
    assert r["4.4.4.4"].status == checks.CRIT


def test_ospf_2way_allowed_between_drothers():
    parsed = [{"neighbor_id": "2.2.2.2", "state": "2WAY", "interface": "Gi0/1"}]
    r = checks.check_ospf("r1", parsed, [{"neighbor_id": "2.2.2.2", "allow_2way": True}])
    assert r[0].status == checks.OK


def test_routes():
    r = by_item(checks.check_routes("r1", {"ospf": 10, "bgp": 3}, {"ospf": 5, "bgp": 100, "static": 1}))
    assert r["ospf"].status == checks.OK
    assert r["bgp"].status == checks.WARN
    assert r["static"].status == checks.CRIT


def test_worst_status():
    mk = lambda s: checks.Result("r", "a", "i", s, "")
    assert checks.worst_status([]) == checks.OK
    assert checks.worst_status([mk("OK"), mk("WARN")]) == checks.WARN
    assert checks.worst_status([mk("WARN"), mk("CRIT"), mk("OK")]) == checks.CRIT
