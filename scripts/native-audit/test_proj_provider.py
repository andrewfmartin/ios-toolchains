import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from proj_provider import members, table
from pyproj_consumer import audit


class TestArchive(unittest.TestCase):
    def test_bad_members(self):
        for blob in (b"", b"!<arch>\npartial", b"!<arch>\n"+b" "*48+b"100       `\n"):
            with self.subTest(blob=blob), self.assertRaises(ValueError):
                list(members(blob))

    def test_no_platform(self):
        with self.assertRaises(ValueError):
            list(table(b"not an object", "iphoneos"))

    def test_substitution(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            (folder/"exports.txt").write_text("_shared_proj_example\n")
            (folder/"libproj_shared.dylib").write_bytes(b"expected")
            wheel = folder/"example.whl"
            for extra in (None, "pyproj/libproj.a", "pyproj/libproj.dylib"):
                with ZipFile(wheel, "w") as z:
                    z.writestr("pyproj/.lib/libproj_shared.dylib", b"expected" if extra else b"other")
                    if extra:
                        z.writestr(extra, b"duplicate")
                with self.assertRaisesRegex(ValueError, "substituted"):
                    audit(wheel, "iphoneos", folder)
