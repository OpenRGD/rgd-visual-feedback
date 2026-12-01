#!/usr/bin/env python3
"""Replay an unsigned Visual preview bundle against exact locally trusted Git objects.

Producer-local review, not Core provenance, a signature, admission, or a build attestation.
No provider execution, extraction, installation, or Registry mutation.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from review_preview_wheel import (
    ROOT, PIN, MODULE, VERSION, PACKAGE, SOURCE_BASE,
    source_projection, manifest_bytes, checkouts, need, run, expected_provenance_blocker,
)

WHEEL = "rgd_visual_feedback_preview-0.3.0a1-py3-none-any.whl"
MAX_BUNDLE_FILE = 2 * 1024 * 1024


def read_bundle(root, expected):
    # Caller supplies a private stable directory. No hostile concurrent writer
    # or filesystem race protection is claimed. Reject links and extra files.
    need(root.is_dir() and not root.is_symlink(), "BUNDLE_ROOT_INVALID")
    files = {}
    dirs = set()
    allowed_dirs = {str(p) for name in expected for p in Path(name).parents if str(p) != "."}
    for path, children, names in os.walk(root, followlinks=False):
        for name in children:
            child = Path(path) / name
            rel = child.relative_to(root).as_posix()
            need(not child.is_symlink() and rel in allowed_dirs, "BUNDLE_DIRECTORY_INVALID")
            dirs.add(rel)
        for name in names:
            child = Path(path) / name
            rel = child.relative_to(root).as_posix()
            need(rel in expected and not child.is_symlink() and child.is_file(), "BUNDLE_FILE_INVALID")
            with child.open("rb") as fh:
                data = fh.read(MAX_BUNDLE_FILE + 1)
            need(0 < len(data) <= MAX_BUNDLE_FILE, "BUNDLE_FILE_SIZE")
            files[rel] = data
    need(set(files) == expected and dirs == allowed_dirs, "BUNDLE_MEMBERSHIP_MISMATCH")
    return files


def verify(upstream, commit, bundle):
    checkouts(upstream.resolve(strict=True))
    from proposal import digest, encode_proposal, parse, project_command_facade, propose
    from wheel_inspection import inspect_wheel, read_archive
    from provenance import git_read, git_object_hash, source_inventory, ProvenanceError
    from review_publication import review_publication
    from rgd_module_manager.legacy import LegacyReader
    from rgd_module_manager.discovery import discover_legacy, exact_status
    from planning_contract import PlanningError, validate_discovery

    need(re.fullmatch(r"[a-f0-9]{40}", commit), "EXACT_SOURCE_COMMIT_REQUIRED")
    need(git_read(ROOT, "cat-file", "-t", commit) == b"commit\n", "SOURCE_COMMIT_REQUIRED")
    need(git_object_hash("commit", git_read(ROOT, "cat-file", "commit", commit)) == commit,
         "SOURCE_COMMIT_HASH_MISMATCH")
    need(run("git", "--no-replace-objects", "-C", str(ROOT), "rev-parse", "HEAD").decode().strip() == commit,
         "REVIEW_CHECKOUT_MUST_MATCH_SOURCE")
    run("git", "--no-replace-objects", "-C", str(ROOT), "merge-base", "--is-ancestor", SOURCE_BASE, commit)
    mapping, staged = {}, {}
    for path, target in source_projection():
        need(target not in staged, "DUPLICATE_PROJECTION_TARGET")
        row = git_read(ROOT, "ls-tree", "-z", commit, "--", path)
        fields, name = row.rstrip(b"\0").split(b"\t", 1)
        mode, kind, oid = fields.decode("ascii").split()
        need(name.decode("ascii") == path and mode == "100644" and kind == "blob",
             "SOURCE_FILE_NOT_REGULAR")
        data = git_read(ROOT, "cat-file", "blob", oid, limit=65536)
        need(git_object_hash("blob", data) == oid, "SOURCE_BLOB_MISMATCH")
        staged[target] = data
        mapping[target] = {"source_path": path, "git_blob_sha1": oid,
                           "sha256": digest(data), "size_bytes": len(data)}

    ext_path = "extensions/visual-preview.json"
    ext_raw = staged[PACKAGE + "/" + ext_path]
    ext = parse(ext_raw)
    facade_path = "openrgd_commands/" + ext["cli"]["entry_point_name"] + ".json"
    facade_raw = encode_proposal(project_command_facade(ext_raw))
    manifest = manifest_bytes(ext_raw, ext_path, facade_path, facade_raw)
    descriptors = {ext_path: ext_raw, facade_path: facade_raw}
    expected_files = {
        WHEEL, "module.openrgd.json", ext_path, facade_path,
        "source-claim.json", "release-proposal.json", "wheel-inspection.json",
        "registry-review.json", "legacy-discovery.json", "local-review-evidence.json",
    }
    files = read_bundle(bundle, expected_files)
    need(files["module.openrgd.json"] == manifest, "GENERATED_MANIFEST_MISMATCH")
    for path, data in descriptors.items():
        need(files[path] == data, "DESCRIPTOR_BYTES_MISMATCH")
    source_claim = encode_proposal({"repository_uri": "https://github.com/OpenRGD/rgd-visual-feedback",
                                    "git_commit": commit})
    need(files["source-claim.json"] == source_claim, "SOURCE_CLAIM_MISMATCH")
    raw = files[WHEEL]
    artifacts = {"wheel": raw}
    proposal = propose(manifest, descriptors, artifacts, source_claim)
    proposal_raw = encode_proposal(proposal)
    need(files["release-proposal.json"] == proposal_raw, "PROPOSAL_REPLAY_MISMATCH")
    inspection = inspect_wheel(manifest, descriptors, artifacts, source_claim, proposal_raw, WHEEL)
    review = review_publication(manifest, descriptors, artifacts, source_claim, proposal_raw)
    need(files["wheel-inspection.json"] == encode_proposal(inspection), "INSPECTION_REPLAY_MISMATCH")
    need(files["registry-review.json"] == encode_proposal(review), "REGISTRY_REPLAY_MISMATCH")
    need(review["review_status"] == "review_required" and not any(
        item["installable"] or item["grants_authority"] for item in (proposal, inspection, review)),
        "UNEXPECTED_REVIEW_AUTHORITY")
    staged[PACKAGE + "/" + facade_path] = facade_raw
    staged[PACKAGE + "/module.openrgd.json"] = manifest
    archive = read_archive(raw)
    need({p: b for p, b in archive.items() if p.startswith(PACKAGE + "/")} ==
         {p: b for p, b in staged.items() if p.startswith(PACKAGE + "/")},
         "WHEEL_SOURCE_PROJECTION_MISMATCH")
    # License is a staged build input as well as a wheel resource.
    licenses = [b for p, b in archive.items() if p.endswith(".dist-info/licenses/LICENSE")]
    need(licenses == [staged["LICENSE"]], "WHEEL_LICENSE_MISMATCH")
    try:
        source_inventory(ROOT, commit, PACKAGE)
    except ProvenanceError as exc:
        blocker = str(exc)
        need(blocker == expected_provenance_blocker(commit), "PROVENANCE_GATE_CHANGED")
    else:
        raise RuntimeError("PROVENANCE_GATE_CHANGED_REVIEW_REQUIRED")
    with TemporaryDirectory(prefix="visual-review-replay-") as tmp:
        prefix = Path(tmp)
        discovery = discover_legacy(LegacyReader(prefix))
        # Replay against actual current pinned legacy catalog. Compare stable
        # report bytes (no provider call, install or trust promotion).
        need(files["legacy-discovery.json"] == encode_proposal(discovery), "DISCOVERY_REPLAY_MISMATCH")
        need(not discovery["installable"] and not discovery["grants_authority"], "DISCOVERY_AUTHORITY")
        for fn, expected in ((lambda: exact_status(discovery, MODULE, VERSION), "DISCOVERY_RELEASE_NOT_FOUND"),
                             (lambda: validate_discovery(proposal_raw), None)):
            try:
                fn()
            except PlanningError as exc:
                need(expected is None or str(exc) == expected, "DISCOVERY_WRONG_REJECTION")
            else:
                raise RuntimeError("UNEXPECTED_DISCOVERY_ACCEPTANCE")
        need(not any(prefix.iterdir()), "DISCOVERY_WROTE_INSTALLATION")

    evidence = parse(files["local-review-evidence.json"])
    need(isinstance(evidence, dict), "EVIDENCE_SHAPE")
    expected = {
        "source_commit": commit, "upstream_pins": PIN, "source_mapping": mapping,
        "generated_package_paths": [PACKAGE + "/" + facade_path, PACKAGE + "/module.openrgd.json"],
        "wheel_filename": WHEEL, "wheel_sha256": digest(raw),
        "wheel_payload_exact": True, "test_venv_install": True,
        "timeline_matches_owner": True, "frame_export_matches_owner": True,
        "local_registration_fixture": True, "actual_core_loader_verified": False,
        "legacy_discovery_refused_unpublished_release": True,
        "core_provenance_blocker": blocker, "source_provenance_verified": False,
        "publisher_verified": False, "manager_install_verified": False,
        "publication_committed": False, "installable": False, "grants_authority": False,
    }
    # Exact canonical comparison prevents true/1 equivalence. Successful
    # execution flags are producer claims only, not re-executed by this verifier.
    need(encode_proposal(evidence) == encode_proposal(expected), "LOCAL_REVIEW_EVIDENCE_MISMATCH")
    need(not any(n == PACKAGE or n.startswith(PACKAGE + ".") for n in sys.modules),
         "PROVIDER_IMPORTED_DURING_REVIEW")
    return {"source_commit": commit, "wheel_sha256": digest(raw),
            "projected_source_files": len(mapping), "generated_package_files": 2,
            "source_projection_replayed": True, "core_inspection_replayed": True,
            "registry_review_replayed": True, "legacy_discovery_replayed": True,
            "producer_execution_claims_reexecuted": False, "core_provenance_blocker": blocker,
            "source_provenance_verified": False, "publisher_verified": False,
            "publication_committed": False, "manager_install_verified": False,
            "installable": False, "grants_authority": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.upstream, args.source_commit, args.bundle), sort_keys=True))
