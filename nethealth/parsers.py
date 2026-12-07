"""Parsers for Cisco IOS / IOS-XE 'show' command output.

Each parser takes the raw text of one command and returns plain Python
data (lists and dicts), so the checks never deal with text.
"""

import re

IP = r"\d{1,3}(?:\.\d{1,3}){3}"


def uptime_to_seconds(value):
    """Convert IOS uptime strings to seconds.

    Handles '18:05:11', '1w2d', '2d03h', '5y12w', '3w', 'never'.
    Returns None for 'never'.
    """
    value = value.strip().lower()
    if value == "never":
        return None
    if re.fullmatch(r"\d+:\d{2}:\d{2}", value):
        h, m, s = (int(x) for x in value.split(":"))
        return h * 3600 + m * 60 + s
    units = {"y": 365 * 86400, "w": 7 * 86400, "d": 86400, "h": 3600, "m": 60}
    parts = re.findall(r"(\d+)([ywdhm])", value)
    if not parts or "".join(n + u for n, u in parts) != value:
        raise ValueError("Unrecognised uptime: %r" % value)
    return sum(int(n) * units[u] for n, u in parts)


BGP_ROW = re.compile(
    r"^(?P<neighbor>" + IP + r")\s+(?P<version>\d)\s+(?P<remote_as>[\d.]+)"
    r"\s+(?P<msg_rcvd>\d+)\s+(?P<msg_sent>\d+)\s+(?P<tbl_ver>\d+)"
    r"\s+(?P<inq>\d+)\s+(?P<outq>\d+)\s+(?P<up_down>\S+)\s+(?P<state>.+?)\s*$"
)


def parse_bgp_summary(text):
    """Parse 'show ip bgp summary'.

    Returns {'router_id', 'local_as', 'neighbors': [...]}. A neighbor whose
    State/PfxRcd column is a number is Established with that many prefixes.
    """
    result = {"router_id": None, "local_as": None, "neighbors": []}
    header = re.search(r"router identifier (" + IP + r"), local AS number ([\d.]+)", text)
    if header:
        result["router_id"], result["local_as"] = header.group(1), header.group(2)

    for line in text.splitlines():
        m = BGP_ROW.match(line.strip())
        if not m:
            continue
        state_col = m.group("state")
        if state_col.isdigit():
            state, prefixes = "Established", int(state_col)
        else:
            state, prefixes = state_col, 0
        result["neighbors"].append({
            "neighbor": m.group("neighbor"),
            "remote_as": m.group("remote_as"),
            "state": state,
            "prefixes_received": prefixes,
            "up_down": m.group("up_down"),
            "uptime_seconds": uptime_to_seconds(m.group("up_down")),
        })
    return result


OSPF_ROW = re.compile(
    r"^(?P<neighbor_id>" + IP + r")\s+(?P<priority>\d+)\s+(?P<state>[A-Z0-9]+)/\s*(?P<role>\S+)"
    r"\s+(?P<dead_time>\S+)\s+(?P<address>" + IP + r")\s+(?P<interface>\S+)\s*$"
)


def parse_ospf_neighbors(text):
    """Parse 'show ip ospf neighbor'. Returns a list of neighbor dicts."""
    neighbors = []
    for line in text.splitlines():
        m = OSPF_ROW.match(line.strip())
        if m:
            row = m.groupdict()
            row["priority"] = int(row["priority"])
            if row["role"] == "-":
                row["role"] = None  # point-to-point links have no DR/BDR
            neighbors.append(row)
    return neighbors


ROUTE_ROW = re.compile(r"^(?P<source>[a-z][a-z-]*)(?: (?P<process>\S+))?\s+(?P<networks>\d+)\s+(?P<subnets>\d+)\b")


def parse_route_summary(text):
    """Parse 'show ip route summary'.

    Returns {protocol: route_count}, where route_count = networks + subnets,
    plus 'total'. Several processes of one protocol are added together.
    """
    counts = {}
    for line in text.splitlines():
        if line.startswith(" ") or line.startswith("Route Source"):
            continue
        if line.startswith("Total"):
            parts = line.split()
            counts["total"] = int(parts[1]) + int(parts[2])
            continue
        m = ROUTE_ROW.match(line)
        if not m or m.group("source") in ("ip", "internal"):
            continue
        source = m.group("source")
        counts[source] = counts.get(source, 0) + int(m.group("networks")) + int(m.group("subnets"))
    return counts
