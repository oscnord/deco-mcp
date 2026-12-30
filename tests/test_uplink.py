import unittest

from deco_mcp.tools.mesh import connects_through


class ConnectsThroughTest(unittest.TestCase):
    def test_a_unit_further_out_cannot_become_the_uplink(self):
        units = {
            "main": {"parent_device_id": "main"},
            "middle": {"parent_device_id": "main"},
            "outer": {"parent_device_id": "middle"},
        }
        self.assertTrue(connects_through(units, "outer", "middle"))
        self.assertTrue(connects_through(units, "middle", "middle"))
        self.assertFalse(connects_through(units, "middle", "outer"))
