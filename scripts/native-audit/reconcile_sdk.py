"""Classify every finding in the retained SDK report; never promote readiness."""
import json, re, sys, collections
from pathlib import Path
def classify(line):
    if "dynamically looked up" in line: return "dynamic-lookup"
    if "missing Python exports" in line: return "python-export"
    if "SDK provider absent" in line: return "sdk-path"
    if "wrong Python" in line: return "python-identity"
    return "unclassified"
def reconcile(report):
    findings=[]
    for line in report["errors"]:
        target, _, detail=line.partition(":")
        findings.append(dict(target=target, category=classify(line), detail=detail))
    return dict(scope="classification only; no authorization", count=len(findings), categories=dict(collections.Counter(x["category"] for x in findings)), targets=dict(collections.Counter(x["target"] for x in findings)), findings=findings)
if __name__=="__main__":
    result=reconcile(json.loads(Path(sys.argv[1]).read_text()))
    Path(sys.argv[2]).write_text(json.dumps(result,indent=2))
    print(result["categories"])
    print("targets",result["targets"])
    print("images", collections.Counter(x["detail"].split(":")[0] for x in result["findings"]))
    if result["count"]!=418: raise SystemExit("Unexpected historical report")
    if not result["count"]: raise SystemExit("unexpected empty historical report")
