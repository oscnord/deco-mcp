import unittest

from deco_mcp.tools.wifi import guest_request

NO_LIMIT = {"enable": False, "downstream_bandwidth": "102400", "upstream_bandwidth": "102400"}
FIFTY = {"enable": True, "downstream_bandwidth": "51200", "upstream_bandwidth": "51200"}


def guest(enable, duration, left, limit):
    return {"enable": enable, "access_duration": duration, "remain_time": left, "bandwidth_limit": limit}


class GuestRequestTest(unittest.TestCase):
    def test_changing_one_limit_keeps_the_other(self):
        open_guest = guest(True, "-1", -500, NO_LIMIT)
        timed = guest(True, "3600", 1200, FIFTY)
        expired = guest(False, "3600", -40, NO_LIMIT)
        cases = [
            ("both", open_guest, 1, 50, (True, "60", FIFTY)),
            ("speed keeps the time left", timed, None, "unlimited", (True, "1200", FIFTY | {"enable": False})),
            ("time keeps the speed", timed, "unlimited", None, (True, "-1", FIFTY)),
            ("time turns guest on", expired, 60, None, (True, "3600", NO_LIMIT)),
            ("speed leaves guest off", expired, None, 50, (False, "3600", FIFTY)),
        ]
        for name, current, minutes, speed, expected in cases:
            with self.subTest(name):
                self.assertEqual(tuple(guest_request(current, minutes, speed).values()), expected)
