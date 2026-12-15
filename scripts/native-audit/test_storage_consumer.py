from unittest import TestCase, mock
import pathlib, tempfile
import storage_consumer as s

class Storage(TestCase):
    def test_wrong_digest(self):
        for sdk in s.PINS:
            with self.assertRaises(ValueError):
                s.validate(b"bad",sdk)

    @mock.patch("storage_consumer.validate")
    def test_aliases(self, validation):
        with tempfile.TemporaryDirectory() as d:
            directory=pathlib.Path(d)
            sdk="iphoneos"
            for name in ("hdf5","netcdf"):
                (directory/name/sdk/"include").mkdir(parents=True)
            image=directory/"out"/sdk/"libstorage.dylib"
            image.parent.mkdir(parents=True)
            image.write_bytes(b"fixture")
            root=s.stage(directory,sdk,directory)
            validation.assert_called_once_with(b"fixture",sdk)
            self.assertTrue((root/"hdf5/lib/libhdf5_hl.dylib").samefile(root/"netcdf/lib/libnetcdf.dylib"))
            self.assertFalse(list(root.rglob("*.a")))

    @mock.patch("storage_consumer.inspect",return_value={"dependencies":[]})
    @mock.patch("storage_consumer.definitions",return_value=[])
    @mock.patch("storage_consumer.imports")
    def test_binding(self, imports, definitions, inspect):
        imports.return_value={"_H5open":s.IDENTITY}
        self.assertEqual(s.verify_consumer(b"",["_H5"]),{"_H5"})
        with self.assertRaises(ValueError):
            s.verify_consumer(b"",["_nc_"])
        imports.return_value={"_nc_open":"foreign"}
        with self.assertRaises(ValueError):
            s.verify_consumer(b"",["_nc_"])
        definitions.return_value=[("NetCDF",)]
        with self.assertRaises(ValueError):
            s.verify_consumer(b"",[])
