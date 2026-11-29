import unittest

from deco_mcp.config import parse_keychain_password


class KeychainPasswordTest(unittest.TestCase):
    def test_plain_ascii(self):
        self.assertEqual(parse_keychain_password('keychain: "x"\npassword: "hunter22"\n'), "hunter22")

    def test_non_ascii_is_printed_as_hex(self):
        stderr = 'password: 0x6CC3B673656E6F7264  "l\\303\\266senord"\n'
        self.assertEqual(parse_keychain_password(stderr), "lösenord")

    def test_missing_item(self):
        self.assertEqual(parse_keychain_password("security: The specified item could not be found.\n"), "")


if __name__ == "__main__":
    unittest.main()
