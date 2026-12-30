import json
import unittest

import httpx2

from deco_mcp.errors import DecoError
from deco_mcp.web import DecoWebClient, Session

SIGN_KEY = ["c5" * 64, "010001"]


def new_session() -> Session:
    return Session("password", SIGN_KEY, 1)


class SessionTakeoverTest(unittest.IsolatedAsyncioTestCase):
    """The Deco encrypts replies for whoever logged in last, so a client that lost the session can't read them."""

    def client(self, steals: int) -> DecoWebClient:
        client = DecoWebClient("https://deco.invalid", "password", tls=True)
        client._session = new_session()
        self.logins = 0

        async def login() -> None:
            self.logins += 1
            client._session = new_session()

        def reply(_: httpx2.Request) -> httpx2.Response:
            owner = client._session if self.logins >= steals else new_session()
            data = owner.encrypt(json.dumps({"error_code": 0, "result": {"ok": True}}))
            return httpx2.Response(200, json={"data": data})

        client._login = login
        client._http = httpx2.AsyncClient(base_url="https://deco.invalid/", transport=httpx2.MockTransport(reply))
        return client

    async def test_logs_in_again_once_after_another_login(self):
        self.assertEqual(await self.client(steals=1).call("admin/device?form=device_list"), {"ok": True})
        self.assertEqual(self.logins, 1)

    async def test_gives_up_with_a_clear_error_when_the_session_is_taken_again(self):
        with self.assertRaisesRegex(DecoError, "Something else logged in"):
            await self.client(steals=9).call("admin/device?form=device_list")
        self.assertEqual(self.logins, 1)


if __name__ == "__main__":
    unittest.main()
