import unittest
from unittest.mock import patch

from deco_mcp.errors import DecoError
from deco_mcp.tools import clients


class UnitByClientTest(unittest.IsolatedAsyncioTestCase):
    async def test_a_deco_that_does_not_answer_does_not_hide_the_others(self):
        async def units():
            return [{"mac": "down", "nickname": "Attic"}, {"mac": "up", "nickname": "Hallway"}]

        async def client_list(unit_mac):
            if unit_mac == "down":
                raise DecoError("no answer")
            return [{"mac": "phone", "online": True}]

        with patch.object(clients, "device_list", units), patch.object(clients, "client_list", client_list):
            self.assertEqual(await clients.unit_by_client(), {"phone": "Hallway"})
