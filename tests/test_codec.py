import struct
import unittest
from unittest.mock import patch
import zlib

from palworkshop.codec import decode, describe, encode, runtime_warning


BLOCK = 256 * 1024
RAW = b"GVAS" + bytes(range(256)) * 3


def envelope(size, body, kind=b"PlM1", packed=None):
    return struct.pack("<II4s", size, len(body) if packed is None else packed, kind) + body


def stored(raw):
    return b"".join(
        b"\xcc\x0a" + raw[i:i + BLOCK] for i in range(0, len(raw), BLOCK)
    )


def fixtures():
    inner = zlib.compress(RAW, 1)
    # An Oodle quantum with a literal payload (encoded length equals decoded length).
    literal = b"\x8c\x0a" + (len(RAW) - 1).to_bytes(3, "big") + RAW
    return {
        "PlZ1": envelope(len(RAW), inner, b"PlZ1"),
        "PlZ2": envelope(len(RAW), zlib.compress(inner, 1), b"PlZ2", len(inner)),
        "PlM1": envelope(len(RAW), literal),
    }


class TestCodec(unittest.TestCase):
    def test_decoder_diagnostics(self):
        self.assertIsNone(runtime_warning())
        payload = fixtures()["PlM1"]
        with patch("builtins.__import__", side_effect=ImportError("DLL load failed")):
            warning = runtime_warning()
            self.assertIn("MSVCP140.dll", warning)
            self.assertIn("https://aka.ms/vc14/vc_redist.x64.exe", warning)
            with self.assertRaisesRegex(RuntimeError, "Visual C\\+\\+ x64"):
                decode(payload)
            self.assertEqual(decode(fixtures()["PlZ1"]), RAW)
        with patch("builtins.__import__", side_effect=ModuleNotFoundError("ooz")):
            self.assertIn("pyooz", runtime_warning())
            self.assertNotIn("MSVCP140", runtime_warning())

    def test_round_trip(self):
        for kind, original in fixtures().items():
            with self.subTest(kind=kind):
                self.assertEqual(describe(original), kind)
                self.assertEqual(decode(original), RAW)
                self.assertEqual(encode(RAW, original), original)
                edited = RAW + b"\xff" * 256
                output = encode(edited, original)
                self.assertIsInstance(output, bytes)
                self.assertEqual(describe(output), kind)
                self.assertEqual(decode(output), edited)
                if kind == "PlZ2":
                    inner = zlib.decompress(output[12:])
                    self.assertEqual(len(inner), struct.unpack_from("<I", output, 4)[0])
                    self.assertEqual(zlib.decompress(inner), edited)

    def test_mermaid_block_boundaries(self):
        original = fixtures()["PlM1"]
        for size in (BLOCK - 1, BLOCK, BLOCK + 1, 3 * BLOCK, 3 * BLOCK + 1):
            with self.subTest(size=size):
                raw = RAW.ljust(size, b"x")
                output = encode(raw, original)
                self.assertEqual(output, envelope(len(raw), stored(raw)))
                self.assertEqual(decode(output), raw)
                self.assertEqual(decode(encode(RAW, output)), RAW)

    def test_preserve_unchanged_compressed_prefix(self):
        # A repeated-byte quantum covers the second block.
        prefix = RAW.ljust(BLOCK, b"x")
        stream = stored(prefix) + b"\x0c\x0a\x07\xff\xffY"
        original = envelope(BLOCK * 2 + 1, stream + stored(b"Z"))
        raw = prefix + b"Y" * BLOCK
        self.assertEqual(decode(original), raw + b"Z")
        output = encode(raw + b"new", original)
        self.assertEqual(output[12:], stream + stored(b"new"))
        self.assertEqual(decode(output), raw + b"new")
        self.assertEqual(decode(encode(raw, original)), raw)

    def test_refuse_unsupported_damaged_and_oversized_inputs(self):
        bad = [
            b"", b"GVAS", envelope(4, b"xxxx", b"PlM2"),
            envelope(0xFFFFFFFF, stored(RAW)),
            envelope(4, b"\xcc\x0aabc"),
            envelope(4, b"\xcc\x0aGVASx"),
            envelope(4, b"\x8c\x0a\x01"),
            envelope(4, b"\x8c\x0a\x00\x00\x09abc"),
            envelope(4, stored(b"none")),
            envelope(4, b"\xcc\x00GVAS"),
            envelope(4, zlib.compress(b"GVASjunk"), b"PlZ1"),
            envelope(4, zlib.compress(b"GVAS") + b"x", b"PlZ1"),
            envelope(4, zlib.compress(b"GVAS")[:-1], b"PlZ1"),
            envelope(4, zlib.compress(b"oops"), b"PlZ1"),
            envelope(4, zlib.compress(zlib.compress(b"GVAS")), b"PlZ2", 1),
        ]
        for original in fixtures().values():
            bad.extend([original[:-1], original + b"x"])
        for index, data in enumerate(bad):
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    decode(data)
                with self.assertRaises(ValueError):
                    encode(RAW, data)
        with self.assertRaises(ValueError):
            encode(b"BAD", fixtures()["PlZ2"])


if __name__ == "__main__":
    unittest.main()
