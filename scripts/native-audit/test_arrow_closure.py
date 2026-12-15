import struct
import unittest
from arrow_closure import imports, ARROW, PYTHON


def fixture(ordinal):
    strings = b"\0_arrow_test\0"
    return (struct.pack("<8I", 0xfeedfacf, 0x100000c, 0, 6, 1, 24, 0x80, 0)
            + struct.pack("<6I", 2, 24, 56, 1, 72, len(strings))
            + struct.pack("<IBBHQ", 1, 1, 0, ordinal << 8, 0) + strings)


class TestOrdinals(unittest.TestCase):
    def test_provider(self):
        self.assertEqual(imports(fixture(2), [PYTHON, ARROW]), {"_arrow_test": ARROW})

    def test_unbound(self):
        for ordinal in (0, 3, 254, 255):
            with self.assertRaises(ValueError):
                imports(fixture(ordinal), [PYTHON, ARROW])

    def test_truncated(self):
        with self.assertRaises(ValueError):
            imports(fixture(1)[:-1], [ARROW])
