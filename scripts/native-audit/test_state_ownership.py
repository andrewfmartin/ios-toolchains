import struct
import unittest
from state_ownership import definitions, Ownership
from test_macho_inventory import image


def fixture(section=1, kind=0x0e, flags=1, segment=b"__DATA", protection=3):
    strings = b"\0_H5_libinit_g\0"
    seg = struct.pack("<II16sQQQQiiII", 0x19, 152, segment, 0, 0, 0, 0, 7, protection, 1, 0)
    sec = struct.pack("<16s16sQQ8I", b"__bss", segment, 0, 8, 0, 0, 0, 0, flags, 0, 0, 0)
    start = 32 + 152 + 24
    table = struct.pack("<6I", 2, 24, start, 1, start+16, len(strings))
    return image(seg+sec+table, 2)+struct.pack("<IBBHQ", 1, kind, section, 0, 1)+strings


class StateTests(unittest.TestCase):
    def test_visibility_and_regions(self):
        self.assertEqual(list(definitions(fixture()))[0][2:5], ("writable", "__DATA,__bss", "local"))
        self.assertEqual(list(definitions(fixture(kind=15)))[0][4], "external")
        for options, expected in ((dict(flags=0x11), "threadLocal"), (dict(flags=0x80000000), "code"),
                                  (dict(segment=b"__DATA_CONST"), "other"), (dict(protection=1), "other")):
            self.assertEqual(list(definitions(fixture(**options)))[0][2], expected)
        self.assertFalse(list(definitions(fixture(kind=1))))
        with self.assertRaises(ValueError):
            list(definitions(fixture(section=2)))

    def test_two_image_state(self):
        owners = Ownership()
        for path in ("a", "b"):
            owners.add(path, fixture(), {"_H5open": "provider"})
        result = owners.report()
        self.assertEqual(result["families"]["HDF5"]["repeatedStateNames"], 1)
        self.assertEqual(result["imports"]["b"]["_H5open"], "provider")
