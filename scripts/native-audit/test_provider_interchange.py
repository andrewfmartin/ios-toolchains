import hashlib, json, tempfile, unittest
from pathlib import Path
from provider_interchange import validate, decode, verify_inventory
from reconcile_sdk import reconcile
def fixture():
    p=dict(id="fixture",version="1",abi="fixture",target="fixture",artifactSHA256="a"*64,dependencies=[],commands=["fixture"],operations=[],resources=[],executionPolicy="serialized")
    q=dict(p,id="consumer",commands=["consumer"],dependencies=["fixture"],dependencyRequirements={"fixture":{k:p[k] for k in ("version","abi","artifactSHA256")}})
    return dict(schemaVersion=1,sourceRepository="fixture/test",sourceRevision="b"*40,target="fixture",providers=[q,p])
class Tests(unittest.TestCase):
    def test_order(self): self.assertEqual(validate(fixture()),["fixture","consumer"])
    def test_bad(self):
        for key,value in [("target","other"),("artifactSHA256","bad"),("commands",["fixture"]),("dependencyRequirements",{})]:
            d=fixture();d["providers"][0][key]=value
            with self.assertRaises(ValueError):validate(d)
    def test_authority_and_types(self):
        for key, value in [("runtimeAccepted",True),("authorization",{}),("interruption",[]),
                           ("abi",1),("operations",["run"]),("dependencies",["fixture","fixture"])]:
            d=fixture()
            d["providers"][0][key]=value
            with self.assertRaises(ValueError): validate(d)
        d=fixture()
        d["schemaVersion"]=True
        with self.assertRaises(ValueError): validate(d)

    def test_trusted_inventory(self):
        with self.assertRaises(ValueError):
            decode('{"id":"a","id":"b"}')
        with tempfile.TemporaryDirectory() as root:
            doc=fixture()
            consumer, dependency = doc["providers"]
            for provider in (dependency, consumer):
                content = provider["id"].encode()
                key = hashlib.sha256(content).hexdigest()
                provider["artifactSHA256"] = key
                (Path(root)/key).write_bytes(content)
            consumer["dependencyRequirements"]["fixture"]["artifactSHA256"]=dependency["artifactSHA256"]
            data=json.dumps(doc).encode()
            args=dict(expected_digest=hashlib.sha256(data).hexdigest(), repository="fixture/test",
                      revision="b"*40, target="fixture", root=root, maximum=8)
            self.assertEqual(verify_inventory(data,**args),["fixture","consumer"])
            for override in (dict(expected_digest="a"*64),dict(revision="c"*40),dict(maximum=7)):
                with self.assertRaises(ValueError): verify_inventory(data,**(args|override))
            artifact=Path(root)/key
            artifact.write_bytes(b"tampered")
            with self.assertRaises(ValueError): verify_inventory(data,**args)
            artifact.unlink()
            artifact.symlink_to(Path(root)/dependency["artifactSHA256"])
            with self.assertRaises(OSError): verify_inventory(data,**args)

    def test_reconcile(self):
        r=reconcile({"errors":["iphoneos:x: dynamically looked up","iphoneos:x: SDK provider absent y","other"]})
        self.assertEqual(r["count"],3);self.assertEqual(r["categories"]["unclassified"],1)
if __name__=="__main__":unittest.main()
