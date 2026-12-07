"""Command line entry point.

    nethealth --intent intent.yml --mock sample_outputs
    nethealth --intent intent.yml --live
    nethealth --intent intent.yml --mock sample_outputs --format json

Exit codes follow the Nagios convention: 0 OK, 1 WARN, 2 CRIT,
so the tool drops straight into cron, CI or a monitoring system.
"""

import argparse
import json
import sys

import yaml

from . import checks, parsers
from .collectors import MockCollector, SSHCollector

EXIT_CODES = {checks.OK: 0, checks.WARN: 1, checks.CRIT: 2}


def run_device(name, cfg, outputs, defaults):
    """Parse the outputs for one device and run every check in its intent."""
    results = []
    if "bgp" in cfg:
        if "bgp" not in outputs:
            results.append(checks.Result(name, "bgp", "-", checks.CRIT, "no BGP output collected"))
        else:
            results += checks.check_bgp(
                name, parsers.parse_bgp_summary(outputs["bgp"]), cfg["bgp"],
                min_uptime=cfg.get("bgp_min_uptime", defaults.get("bgp_min_uptime", 300)),
                report_unexpected=defaults.get("report_unexpected_neighbors", True))
    if "ospf" in cfg:
        if "ospf" not in outputs:
            results.append(checks.Result(name, "ospf", "-", checks.CRIT, "no OSPF output collected"))
        else:
            results += checks.check_ospf(name, parsers.parse_ospf_neighbors(outputs["ospf"]), cfg["ospf"])
    if "routes" in cfg:
        if "routes" not in outputs:
            results.append(checks.Result(name, "routes", "-", checks.CRIT, "no route summary collected"))
        else:
            results += checks.check_routes(name, parsers.parse_route_summary(outputs["routes"]), cfg["routes"])
    return results


def format_table(results):
    headers = ("DEVICE", "AREA", "ITEM", "STATUS", "DETAIL")
    rows = [(r.device, r.area, r.item, r.status, r.message) for r in results]
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)] if rows else [len(h) for h in headers]
    widths[-1] = len(headers[-1])  # don't pad the last column
    line = lambda row: "  ".join(str(v).ljust(w) for v, w in zip(row, widths)).rstrip()
    out = [line(headers), line(["-" * w for w in widths])]
    out += [line(r) for r in rows]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="nethealth", description="BGP / OSPF / routing health checks")
    ap.add_argument("--intent", required=True, help="YAML file describing the expected state")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--mock", metavar="DIR", help="read saved show output from DIR/<device>/")
    src.add_argument("--live", action="store_true", help="collect over SSH with Netmiko")
    ap.add_argument("--device", action="append", help="only check this device (repeatable)")
    ap.add_argument("--format", choices=["table", "json"], default="table")
    ap.add_argument("--only-problems", action="store_true", help="hide OK rows")
    args = ap.parse_args(argv)

    with open(args.intent) as f:
        intent = yaml.safe_load(f)
    defaults = intent.get("defaults", {})
    devices = intent["devices"]
    if args.device:
        unknown = set(args.device) - set(devices)
        if unknown:
            ap.error("not in intent file: %s" % ", ".join(sorted(unknown)))
        devices = {k: v for k, v in devices.items() if k in args.device}

    collector = MockCollector(args.mock) if args.mock else SSHCollector()

    results = []
    for name, cfg in devices.items():
        try:
            outputs = collector.collect(name, cfg)
        except Exception as exc:  # unreachable device, bad credentials, ...
            results.append(checks.Result(name, "collect", "-", checks.CRIT, "collection failed: %s" % exc))
            continue
        results += run_device(name, cfg, outputs, defaults)

    overall = checks.worst_status(results)
    shown = [r for r in results if r.status != checks.OK] if args.only_problems else results

    if args.format == "json":
        print(json.dumps({"overall": overall, "results": [r.to_dict() for r in shown]}, indent=2))
    else:
        print(format_table(shown))
        counts = {s: sum(1 for r in results if r.status == s) for s in (checks.OK, checks.WARN, checks.CRIT)}
        print("\nOverall: %s  (%d OK, %d WARN, %d CRIT)" % (overall, counts["OK"], counts["WARN"], counts["CRIT"]))
    return EXIT_CODES[overall]


if __name__ == "__main__":
    sys.exit(main())
