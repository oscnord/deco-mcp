import unittest

from deco_mcp.tools.settings import without_secrets


class WithoutSecretsTest(unittest.TestCase):
    def test_vpn_and_ddns_credentials_are_removed_at_any_depth(self):
        payload = {
            "enable": True,
            "server_list": [
                {"name": "home", "private_key": "k", "preshared_key": "p", "psk": "s", "port": 51820},
                {"username": "u", "password": "pw", "peer": {"public_key": "pub", "secret": "x"}},
            ],
            "ddns_info": {"domain_name": "example.tplinkdns.com", "username": "u", "passwd": "pw"},
            "wps": {"wps_pin": "12345670", "enable_ping": True},
        }
        self.assertEqual(
            without_secrets(payload),
            {
                "enable": True,
                "server_list": [{"name": "home", "port": 51820}, {"peer": {}}],
                "ddns_info": {"domain_name": "example.tplinkdns.com"},
                "wps": {"enable_ping": True},
            },
        )
