import unittest

from cryptography.hazmat.primitives.ciphers.aead import AESCCM

from deco_mcp import app, spake2p

h = bytes.fromhex


class HandshakeTest(unittest.TestCase):
    def test_tplink_spake2p_handshake_and_session_keys(self):
        w0, w1 = spake2p.derive_w0_w1("owner@example.com/correct horse", bytes(range(0x10, 0x30)), 100_000)
        context = spake2p.tplink_context(bytes(range(0x40, 0x60)), bytes(range(0x60, 0x80)))
        dev_share = h(
            "0423a57b7e36c6154d365f47b62d88043f35d7c79056a3df5338bb3bb644aa08f4"
            "f0235b11dfec7f9ccec1459cbfc5984edfcb45412fbfb6c53398bc5165a950e9"
        )
        proof = spake2p.prove(w0, w1, int("11" * 32, 16), dev_share, context)
        self.assertEqual(proof.confirm.hex(), "398b6c4bbc5d994adbc9d0956d51ee6ff12539d26750534f83cf04498075e923")
        self.assertEqual(
            proof.expected_verifier_confirm.hex(), "1e51bcaa6f898d940cfa93c4a7e6d7d46820316726107664aa5a9eb2e0fbecbb"
        )
        key = spake2p.hkdf(proof.shared_key, b"tp-kdf-info-aes128-key", 16, b"tp-kdf-salt-aes128-key")
        self.assertEqual(key.hex(), "baf62d9ab6fadac62951792386bacf55")

    def test_encrypted_session_alloc_frame(self):
        alloc = app.tmp_packet(1, app.business_packet(app.ALLOC, app.REQUEST, 0))
        seq = 0x89ABCDEF
        nonce = h("b45be643537eddd0") + seq.to_bytes(4, "little")
        payload = AESCCM(h("baf62d9ab6fadac62951792386bacf55"), tag_length=16).encrypt(nonce, alloc, None)
        self.assertEqual(
            app.tscp_frame(app.TSCP_DATA, seq, payload, app.TMP_CHANNEL).hex(),
            "0101020000000034544d500000000000efcdab8902127813f5c79bddd2d1d3b8883ef941e02473583e798af493431e"
            "335bed483cf80e3a48bf496b03ed58798d44a83a7c659f09fe6c5321dc",
        )


if __name__ == "__main__":
    unittest.main()
