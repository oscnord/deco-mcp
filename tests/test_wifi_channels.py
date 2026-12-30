import unittest

from deco_mcp.tools.wifi import channel_request, uses_radar_channels

FIVE = {
    "support_bandwidth": [
        {"bandwidth": 80, "support_channel": [36, 40, 52]},
        {"bandwidth": 160, "support_channel": [36, 40]},
    ]
}
TWO = {"support_bandwidth": [{"bandwidth": 20, "support_channel": [1, 13]}], "auto_bandwidth": True}


class ChannelRequestTest(unittest.TestCase):
    def test_request_matches_what_the_deco_app_sends(self):
        cases = [
            (FIVE, 80, "auto", {"bandwidth": 80, "auto_channel": True}),
            (FIVE, 80, 40, {"bandwidth": 80, "auto_channel": False, "channel": 40}),
            (TWO, 20, "auto", {"bandwidth": 20, "auto_channel": True, "auto_bandwidth": False}),
            (TWO, "auto", "auto", {"auto_bandwidth": True, "auto_channel": True}),
        ]
        for band, width, channel, expected in cases:
            with self.subTest(width=width, channel=channel):
                self.assertEqual(channel_request(band, width, channel), expected)

    def test_unsupported_combinations_are_refused_before_anything_is_sent(self):
        for band, width, channel in [(FIVE, 320, "auto"), (FIVE, 160, 52), (FIVE, "auto", "auto"), (TWO, "auto", 1)]:
            with self.subTest(width=width, channel=channel), self.assertRaises(ValueError):
                channel_request(band, width, channel)

    def test_radar_warning(self):
        cases = [
            ("5GHz", 160, "auto", True),
            ("5GHz", 160, 40, True),
            ("5GHz", 80, 100, True),
            ("5GHz", 80, 40, False),
            ("6GHz", 160, "auto", False),
        ]
        for band, width, channel, expected in cases:
            with self.subTest(band=band, width=width, channel=channel):
                self.assertEqual(uses_radar_channels(band, width, channel), expected)
