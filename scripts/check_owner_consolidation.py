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
    source_base = "05afa22c4279531043cd89fce77610b37761dcf8"
    packaging_head = "78b0e6d34d12d444c18ddda3b385c9da25772d99"
    rhythm_head = "5bc4e991c407fa248e6d3ec23900118d9b46f897"
    reviewed = tree(source_base)
    packaging = tree(packaging_head)
    rhythm = tree(rhythm_head)
    for ancestor in (source_base, packaging_head, rhythm_head):
        subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor",
                        ancestor, "HEAD"], check=True)

    def verify_stage(path, parent, head):
        # Read each immutable historic lock from its own reviewed revision;
        # never reinterpret a stage's delta as the combined tree's delta.
        stage = json.loads(git("show", head + ":" + path))
        require(stage["base"] == parent, "Historical stage base mismatch: " + path)
        subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor",
                        parent, head], check=True)
        t = tree(head)
        require(current.get(path) == t.get(path), "Historical stage lock drift: " + path)
        require(changed(tree(parent), t) == set(stage["review_delta"]),
                "Historical stage path mismatch: " + path)
        print(json.dumps({"stage": path, "reviewed_head": head,
                          "review_paths": len(stage["review_delta"])}))

    verify_stage("release/visual-03b1-source.json",
                 "9331a90d78eda04598f3aa51dcb9920677ad36de",
                 "86f87a85e8d4804d1687d92599f212e6c599ea57")
    verify_stage("release/visual-03b2-source.json",
                 "86f87a85e8d4804d1687d92599f212e6c599ea57", packaging_head)
    b2 = json.loads(git("show", packaging_head + ":release/visual-03b2-source.json"))
    require(b2["consolidated_main"] == source_base, "B.2 consolidation base mismatch")
    verify_stage("release/visual-03c1-source.json", source_base,
                 "79dc529fb6980490968c102711e2c0f988146712")
    verify_stage("release/visual-03c4a-source.json",
                 "79dc529fb6980490968c102711e2c0f988146712",
                 "f6a37f0b5c018dfbda20d7658382ed7d6f8bddd3")
    verify_stage("release/visual-03c4b-source.json",
                 "f6a37f0b5c018dfbda20d7658382ed7d6f8bddd3",
                 "94c482752bf1895c906ffe79ca789c051314f47d")
    verify_stage("release/visual-03c4c2-source.json",
                 "94c482752bf1895c906ffe79ca789c051314f47d", rhythm_head)

    lock_path = "release/visual-03bc-source.json"
    combined = json.loads((ROOT / lock_path).read_text())
    require(combined["base"] == source_base and combined["packaging"] == packaging_head
            and combined["rhythm"] == rhythm_head, "Combined source pins differ")
    b_delta, c_delta = changed(reviewed, packaging), changed(reviewed, rhythm)
    shared = {"scripts/check_owner_consolidation.py"}
    require(b_delta & c_delta == shared, "Unexpected lane conflict")
    require(b_delta == set(combined["packaging_delta"]) and
            c_delta == set(combined["rhythm_delta"]), "Combined lane path set mismatch")
    expected = dict(reviewed)
    for source, delta in ((packaging, b_delta), (rhythm, c_delta)):
        for path in delta:
            require(path in source, "Unexpected deletion: " + path)
            expected[path] = source[path]
    permitted = shared | {lock_path, "docs/VISUAL-0.3BC-SOURCE-CONSOLIDATION.md",
                          "scripts/review_preview_wheel.py", "scripts/verify_preview_review.py"}
    require(changed(expected, current) == permitted, "Combined tree mismatch")
    require(current["release/visual-03a-source.json"] == reviewed["release/visual-03a-source.json"],
            "Historical A lock changed")
    for flag in ("publication_committed", "installable", "grants_authority", "live_ingress"):
        require(combined[flag] is False, "Authority boundary changed: " + flag)
    print(json.dumps({"combined_exact_lanes": True, "packaging_paths": len(b_delta),
                      "rhythm_paths": len(c_delta), "reconciliation_paths": len(permitted),
                      "publication_committed": False, "hardware_execution": False}))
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
