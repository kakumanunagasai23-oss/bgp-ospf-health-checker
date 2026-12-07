# nethealth: BGP / OSPF / Routing Health Checker

A small Python tool that logs in to Cisco IOS / IOS-XE routers, reads
`show ip bgp summary`, `show ip ospf neighbor` and `show ip route summary`,
and compares what it finds with an **intent file** that describes how the
network should look. It tells you which BGP sessions are down, which OSPF
adjacencies are stuck, and which routing tables look too small.

> **Personal lab project.** I built this in my own lab to practise network
> automation with Python. It is not code from, or work done for, any
> employer. All device output in `sample_outputs/` is made up.

## Example

```
$ nethealth --intent intent.yml --mock sample_outputs

DEVICE       AREA    ITEM         STATUS  DETAIL
core-rtr-01  bgp     10.255.0.2   OK      Established, 12 prefixes, up 2d03h
core-rtr-01  bgp     172.16.0.1   OK      Established, 250 prefixes, up 1w2d
core-rtr-01  ospf    10.255.0.2   OK      FULL on GigabitEthernet0/0
...
edge-rtr-01  bgp     172.16.0.5   CRIT    session is Active (down for 00:04:12)
edge-rtr-01  bgp     172.16.0.9   CRIT    expected neighbor is not configured
edge-rtr-01  bgp     172.16.0.13  WARN    neighbor is configured but not in the intent file (state Established)
edge-rtr-01  ospf    10.255.0.4   CRIT    state is INIT on GigabitEthernet0/2, expected FULL
edge-rtr-01  routes  bgp          WARN    33 bgp routes, expected at least 200

Overall: CRIT  (9 OK, 3 WARN, 3 CRIT)
```

## What it checks

| Area | CRIT | WARN |
|---|---|---|
| BGP | expected neighbor missing, session not Established, wrong remote AS | fewer prefixes than expected, session up for less than `bgp_min_uptime` (possible flap), neighbor not in the intent file |
| OSPF | expected adjacency missing, state not FULL (2WAY allowed between DROTHERs if you say so) | adjacency on a different interface than expected |
| Routes | no routes at all from a protocol | fewer routes than the minimum |

Exit codes follow the Nagios convention (**0** OK, **1** WARN, **2** CRIT),
so the tool can run from cron, a CI pipeline or a monitoring system.

## Quick start (no devices needed)

```bash
pip install -e ".[dev]"
nethealth --intent intent.yml --mock sample_outputs
nethealth --intent intent.yml --mock sample_outputs --format json --only-problems
pytest -q
```

## Against a real lab

```bash
pip install -e ".[live]"          # adds Netmiko
export NET_USER=labadmin
export NET_PASS='your-lab-password'
nethealth --intent intent.yml --live
nethealth --intent intent.yml --live --device edge-rtr-01
```

Edit `intent.yml` with your devices' management IPs and the neighbors,
AS numbers and prefix counts you expect. Credentials only come from
environment variables, never from files in the repo.

## Lab topology used for the samples

```
             ISP-A AS65100                 ISP-B AS65200
                 |  eBGP                         |  eBGP
          +-------------+   OSPF area 0   +-------------+
          | core-rtr-01 |-----------------| edge-rtr-01 |
          |  AS65001    |   iBGP (lo0)    |   AS65001   |
          +-------------+                 +-------------+
                 | OSPF                          | OSPF
             10.255.0.3                      10.255.0.4
```

The samples show a healthy core router and an edge router with a down eBGP
session, a missing partner peer, an unexpected peer, an OSPF neighbor stuck
in INIT and a short BGP table.

## How it is built

```
nethealth/
  parsers.py     regex parsers: show output -> Python dicts
  checks.py      compare parsed data with the intent -> OK / WARN / CRIT
  collectors.py  MockCollector (text files) and SSHCollector (Netmiko)
  cli.py         argparse front end, table and JSON output, exit codes
intent.yml       expected state of the lab
sample_outputs/  saved show output per device
tests/           pytest tests for parsers, checks and the CLI
```

Parsing, checking and collecting are kept apart, so adding a new check
(for example `show ip eigrp neighbors` or `show bfd neighbors`) means one
parser, one check function and one line in `COMMANDS`.

## License

MIT
