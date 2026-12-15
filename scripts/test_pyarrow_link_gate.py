import unittest
from pyarrow_link_gate import ARCHIVES, MODULES, verify


def commands(sdk):
    sim = sdk == "iphonesimulator"
    triple = "arm64-apple-ios16.0" + ("-simulator" if sim else "")
    platform = "iPhoneSimulator" if sim else "iPhoneOS"
    base = (f"clang++ --target={triple} -arch arm64 -isysroot /{platform}.platform/sdk "
            "-dynamiclib -Xlinker -fatal_warnings /sdk/Python.framework/Python")
    runtime = "libarrow_python.dylib"
    archives = " ".join("-Xlinker -force_load -Xlinker /arrow/lib/lib"+s+".a" for s in ARCHIVES)
    links = [f"{base} {archives} -o {runtime} -install_name @rpath/{runtime}"]
    for module in sorted(MODULES):
        name = f"{module}.cpython-315-{sdk}.so"
        links.append(f"{base} {runtime} -o {name} -install_name @rpath/{name}")
    return "\n".join(links)


class LinkTests(unittest.TestCase):
    def test_both(self):
        for sdk in ("iphoneos", "iphonesimulator"):
            verify(commands(sdk), sdk, "/arrow", "/sdk")

    def test_conflicting_or_missing(self):
        for old, new in [
            ("-dynamiclib", "-dynamiclib -Xlinker -undefined -Xlinker dynamic_lookup"),
            ("-dynamiclib", "-dynamiclib -miphoneos-version-min=12.0"),
            ("-dynamiclib", "-dynamiclib --target=arm64-apple-ios16.0-simulator"),
            ("/sdk/Python.framework", "/host/Python.framework"),
            ("_acero.cpython-315-iphoneos", "_acero.cpython-315-darwin"),
            ("libarrow_python.dylib -o", "/arrow/lib/libarrow.a -o"),
            ("-force_load", "-other"), ("-fatal_warnings", "")]:
            with self.subTest(old=old,new=new), self.assertRaises(ValueError):
                verify(commands("iphoneos").replace(old,new,1),"iphoneos","/arrow","/sdk")
