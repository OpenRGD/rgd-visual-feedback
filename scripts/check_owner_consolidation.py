#!/usr/bin/env python3
"""Verify the exact committed source union, ancestry and frozen legacy boundary."""
from __future__ import annotations
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def tree(ref):
    result = {}
    for raw in git("ls-tree", "-r", "-z", ref).split(b"\0"):
        if not raw:
            continue
        info, path = raw.split(b"\t", 1)
        result[path.decode("utf-8")] = info.decode("ascii")
    return result


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def changed(a, b):
    return {p for p in a.keys() | b.keys() if a.get(p) != b.get(p)}


def main():
    lock = json.loads((ROOT / "release/visual-03a-source.json").read_text())
    main_tree = tree(lock["main"])
    merged = dict(main_tree)
    additions = set()
    parents = [lock["main"]]
    for lane in lock["lanes"]:
        base = tree(lane["base"])
        source = tree(lane["head"])
        delta = changed(base, source)
        require(not delta & changed(base, main_tree), "Main/lane conflict")
        require(not delta & additions, "Independent lane conflict")
        for path in delta:
            require(path in source, "Unexpected deletion")
            merged[path] = source[path]
        additions.update(delta)
        parents.append(lane["head"])
    actual_parents = git("show", "-s", "--format=%P", lock["consolidation_commit"]).decode().split()
    require(actual_parents == parents, "Consolidation ancestry mismatch")
    require(tree(lock["consolidation_commit"]) == merged, "Source union does not match")
    require(len(merged) == lock["consolidated_file_count"], "Source count mismatch")
    current = tree("HEAD")
    reviewed = current
    packaging_candidate = current
    b2_lock = ROOT / "release/visual-03b2-source.json"
    if b2_lock.is_file():
        b2 = json.loads(b2_lock.read_text())
        require(b2["base"] == "86f87a85e8d4804d1687d92599f212e6c599ea57", "Unexpected B.2 base")
        require(b2["consolidated_main"] == "05afa22c4279531043cd89fce77610b37761dcf8", "Unexpected consolidated main")
        for ancestor in (b2["base"], b2["consolidated_main"]):
            subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor",
                            ancestor, "HEAD"], check=True)
        packaging_candidate = tree(b2["base"])
        require(current["release/visual-03b1-source.json"] ==
                packaging_candidate["release/visual-03b1-source.json"], "Historical B.1 lock changed")
        delta = changed(packaging_candidate, current)
        require(delta == set(b2["review_delta"]), "B.2 path set mismatch: " +
                repr(delta ^ set(b2["review_delta"])))
        print(json.dumps({"publication_review_base": b2["base"], "review_paths": len(delta),
                          "consolidated_main": b2["consolidated_main"],
                          "publication_committed": False}))
    packaging_lock = ROOT / "release/visual-03b1-source.json"
    if packaging_lock.is_file():
        b1 = json.loads(packaging_lock.read_text())
        require(b1["base"] == "9331a90d78eda04598f3aa51dcb9920677ad36de",
                "Unexpected B.1 base")
        subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor",
                        b1["base"], "HEAD"], check=True)
        reviewed = tree(b1["base"])
        require(current["release/visual-03a-source.json"] == reviewed["release/visual-03a-source.json"],
                "Historical A lock changed")
        delta = changed(reviewed, packaging_candidate)
        require(delta == set(b1["review_delta"]), "B.1 path set mismatch: " + repr(delta ^ set(b1["review_delta"])))
        print(json.dumps({"packaging_base": b1["base"], "packaging_paths": len(delta),
                          "original_consolidation_preserved": True}))
    review = changed(merged, reviewed)
    require(review <= set(lock["review_delta"]), "Unexpected candidate path delta: " + repr(review - set(lock["review_delta"])))
    for path in lock["frozen_main_paths"]:
        require(path in main_tree and current.get(path) == main_tree[path], "Operational path modified: " + path)
    for lane in lock["lanes"]:
        subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", lane["head"], "HEAD"], check=True)
    require(current["packs/eyes/core-v0.1.json"] == merged["packs/eyes/core-v0.1.json"], "Canonical pack drift")
    require(current["module.openrgd.json"] == merged["module.openrgd.json"], "Historical manifest modified")
    print(json.dumps({"source_files": len(merged), "source_lanes": len(lock["lanes"]),
                      "review_paths": len(review), "frozen_runtime_paths": len(lock["frozen_main_paths"]),
                      "exact_union": True, "hardware_execution": False}))


if __name__ == "__main__":
    main()
