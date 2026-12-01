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
    runtime_candidate = current
    continuity_candidate = current
    rhythm_candidate = current
    profile_lock = ROOT / "release/visual-03c4c2-source.json"
    if profile_lock.is_file():
        c4c2 = json.loads(profile_lock.read_text())
        require(c4c2["base"] == "94c482752bf1895c906ffe79ca789c051314f47d", "Unexpected C.4C.2 base")
        subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor",
                        c4c2["base"], "HEAD"], check=True)
        rhythm_candidate = tree(c4c2["base"])
        for path in ("release/visual-03c4b-source.json", "release/visual-03c4a-source.json",
                     "release/visual-03c1-source.json", "release/visual-03a-source.json"):
            require(current[path] == rhythm_candidate[path], "Historical source lock changed: " + path)
        delta = changed(rhythm_candidate, current)
        require(delta == set(c4c2["review_delta"]), "C.4C.2 path set mismatch")
        print(json.dumps({"profile_base": c4c2["base"], "review_paths": len(delta),
                          "live_ingress": False, "hardware_execution": False}))
    rhythm_lock = ROOT / "release/visual-03c4b-source.json"
    if rhythm_lock.is_file():
        c4b = json.loads(rhythm_lock.read_text())
        require(c4b["base"] == "f6a37f0b5c018dfbda20d7658382ed7d6f8bddd3", "Unexpected C.4B base")
        subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor",
                        c4b["base"], "HEAD"], check=True)
        continuity_candidate = tree(c4b["base"])
        for path in ("release/visual-03c4a-source.json", "release/visual-03c1-source.json",
                     "release/visual-03a-source.json"):
            require(current[path] == continuity_candidate[path], "Historical source lock changed: " + path)
        delta = changed(continuity_candidate, rhythm_candidate)
        require(delta == set(c4b["review_delta"]), "C.4B path set mismatch: " +
                repr(delta ^ set(c4b["review_delta"])))
        print(json.dumps({"rhythm_base": c4b["base"], "review_paths": len(delta),
                          "live_ingress": False, "hardware_execution": False}))
    continuity_lock = ROOT / "release/visual-03c4a-source.json"
    if continuity_lock.is_file():
        c4a = json.loads(continuity_lock.read_text())
        require(c4a["base"] == "79dc529fb6980490968c102711e2c0f988146712", "Unexpected C.4A base")
        subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor",
                        c4a["base"], "HEAD"], check=True)
        runtime_candidate = tree(c4a["base"])
        require(current["release/visual-03c1-source.json"] ==
                runtime_candidate["release/visual-03c1-source.json"], "Historical C.1 lock changed")
        delta = changed(runtime_candidate, continuity_candidate)
        require(delta == set(c4a["review_delta"]), "C.4A path set mismatch: " +
                repr(delta ^ set(c4a["review_delta"])))
        print(json.dumps({"continuity_base": c4a["base"], "review_paths": len(delta),
                          "live_ingress": False, "hardware_execution": False}))
    runtime_lock = ROOT / "release/visual-03c1-source.json"
    if runtime_lock.is_file():
        c1 = json.loads(runtime_lock.read_text())
        require(c1["base"] == "05afa22c4279531043cd89fce77610b37761dcf8", "Unexpected C.1 base")
        subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor",
                        c1["base"], "HEAD"], check=True)
        reviewed = tree(c1["base"])
        require(current["release/visual-03a-source.json"] == reviewed["release/visual-03a-source.json"],
                "Historical A lock changed")
        delta = changed(reviewed, runtime_candidate)
        require(delta == set(c1["review_delta"]), "C.1 path set mismatch: " +
                repr(delta ^ set(c1["review_delta"])))
        print(json.dumps({"runtime_architecture_base": c1["base"], "review_paths": len(delta),
                          "live_ingress": False, "hardware_execution": False}))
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
