import struct
import unittest
from macho_inventory import inspect

def image(commands=b"",count=0,cpu=0x100000c):
    return struct.pack("<8I",0xfeedfacf,cpu,0,6,count,len(commands),0,0)+commands

class InventoryTests(unittest.TestCase):
    def test_platform(self):
        c=struct.pack("<6I",0x32,24,2,0x100000,0x1a0400,0)
        self.assertEqual(inspect(image(c,1))["build_versions"][0]["platform"],2)
    def test_truncation(self):
        with self.assertRaises(ValueError): inspect(image(struct.pack("<II",0x32,24),1))
    def test_wrong_cpu(self):
        with self.assertRaises(ValueError): inspect(image(cpu=7))
    def test_fat(self):
        with self.assertRaises(ValueError): inspect(bytes.fromhex("cafebabe"))
    def test_dependency(self):
        name=b"@rpath/libTest.dylib\0"
        name+=b"\0"*((-len(name))%8)
        c=struct.pack("<6I",12,24+len(name),24,0,0,0)+name
        self.assertEqual(inspect(image(c,1))["dependencies"][0]["name"],"@rpath/libTest.dylib")
    def test_non_macho(self):
        self.assertIsNone(inspect(b"plain text"))
if __name__=="__main__": unittest.main()
