"""Compare what a device reports with what we expect (the 'intent').

Every check returns a Result with a status:
    OK    as expected
    WARN  working, but worth a look (low prefix count, recent flap)
    CRIT  broken (session down, neighbor missing, wrong AS)
"""

from dataclasses import asdict, dataclass

OK, WARN, CRIT = "OK", "WARN", "CRIT"
SEVERITY = {OK: 0, WARN: 1, CRIT: 2}


@dataclass
class Result:
    device: str
    area: str       # bgp, ospf or routes
    item: str       # neighbor address, protocol name, ...
    status: str
    message: str

    def to_dict(self):
        return asdict(self)


def check_bgp(device, parsed, expected, min_uptime=300, report_unexpected=True):
    results = []
    actual = {n["neighbor"]: n for n in parsed["neighbors"]}

    for exp in expected:
        addr = exp["neighbor"]
        nbr = actual.get(addr)
        if nbr is None:
            results.append(Result(device, "bgp", addr, CRIT, "expected neighbor is not configured"))
            continue
        if str(exp.get("remote_as", nbr["remote_as"])) != nbr["remote_as"]:
            results.append(Result(device, "bgp", addr, CRIT,
                                  "remote AS is %s, expected %s" % (nbr["remote_as"], exp["remote_as"])))
            continue
        if nbr["state"] != "Established":
            results.append(Result(device, "bgp", addr, CRIT,
                                  "session is %s (down for %s)" % (nbr["state"], nbr["up_down"])))
            continue

        problems = []
        min_pfx = exp.get("min_prefixes")
        if min_pfx is not None and nbr["prefixes_received"] < min_pfx:
            problems.append("only %d prefixes received, expected at least %d"
                            % (nbr["prefixes_received"], min_pfx))
        if nbr["uptime_seconds"] is not None and nbr["uptime_seconds"] < min_uptime:
            problems.append("session came up %s ago, it may be flapping" % nbr["up_down"])

        if problems:
            results.append(Result(device, "bgp", addr, WARN, "; ".join(problems)))
        else:
            results.append(Result(device, "bgp", addr, OK,
                                  "Established, %d prefixes, up %s"
                                  % (nbr["prefixes_received"], nbr["up_down"])))

    if report_unexpected:
        expected_addrs = {e["neighbor"] for e in expected}
        for addr, nbr in actual.items():
            if addr not in expected_addrs:
                results.append(Result(device, "bgp", addr, WARN,
                                      "neighbor is configured but not in the intent file (state %s)"
                                      % nbr["state"]))
    return results


def check_ospf(device, parsed, expected):
    results = []
    actual = {n["neighbor_id"]: n for n in parsed}

    for exp in expected:
        rid = exp["neighbor_id"]
        nbr = actual.get(rid)
        if nbr is None:
            results.append(Result(device, "ospf", rid, CRIT, "expected adjacency is missing"))
            continue
        good_states = {"FULL", "2WAY"} if exp.get("allow_2way") else {"FULL"}
        if nbr["state"] not in good_states:
            results.append(Result(device, "ospf", rid, CRIT,
                                  "state is %s on %s, expected FULL" % (nbr["state"], nbr["interface"])))
            continue
        want_if = exp.get("interface")
        if want_if and want_if != nbr["interface"]:
            results.append(Result(device, "ospf", rid, WARN,
                                  "adjacency is on %s, expected %s" % (nbr["interface"], want_if)))
            continue
        results.append(Result(device, "ospf", rid, OK, "%s on %s" % (nbr["state"], nbr["interface"])))
    return results


def check_routes(device, parsed, expected_minimums):
    results = []
    for proto, minimum in expected_minimums.items():
        count = parsed.get(proto)
        if not count:
            results.append(Result(device, "routes", proto, CRIT, "no %s routes in the table" % proto))
        elif count < minimum:
            results.append(Result(device, "routes", proto, WARN,
                                  "%d %s routes, expected at least %d" % (count, proto, minimum)))
        else:
            results.append(Result(device, "routes", proto, OK, "%d routes" % count))
    return results


def worst_status(results):
    if not results:
        return OK
    return max((r.status for r in results), key=SEVERITY.get)
