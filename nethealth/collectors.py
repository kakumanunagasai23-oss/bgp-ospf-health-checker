"""Where the 'show' output comes from.

MockCollector reads saved output from text files, so everything can be
run and tested without devices. SSHCollector logs in with Netmiko.
"""

import os

COMMANDS = {
    "bgp": "show ip bgp summary",
    "ospf": "show ip ospf neighbor",
    "routes": "show ip route summary",
}


def command_filename(command):
    return command.replace(" ", "_") + ".txt"


class MockCollector:
    """Reads <base_dir>/<device>/<command_with_underscores>.txt"""

    def __init__(self, base_dir):
        self.base_dir = base_dir

    def collect(self, device, device_cfg=None):
        outputs = {}
        for key, command in COMMANDS.items():
            path = os.path.join(self.base_dir, device, command_filename(command))
            if os.path.exists(path):
                with open(path) as f:
                    outputs[key] = f.read()
        return outputs


class SSHCollector:
    """Runs the commands on a live device with Netmiko.

    Credentials come from the NET_USER and NET_PASS environment variables,
    so they never end up in the intent file or in Git.
    """

    def __init__(self, username=None, password=None):
        self.username = username or os.environ.get("NET_USER")
        self.password = password or os.environ.get("NET_PASS")
        if not self.username or not self.password:
            raise RuntimeError("Set NET_USER and NET_PASS to collect from live devices")

    def collect(self, device, device_cfg):
        try:
            from netmiko import ConnectHandler
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("pip install netmiko to collect from live devices") from exc

        params = {
            "device_type": device_cfg.get("device_type", "cisco_ios"),
            "host": device_cfg["host"],
            "username": self.username,
            "password": self.password,
        }
        outputs = {}
        with ConnectHandler(**params) as conn:
            for key, command in COMMANDS.items():
                outputs[key] = conn.send_command(command)
        return outputs
