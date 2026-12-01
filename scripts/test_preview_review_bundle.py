#!/usr/bin/env python3
"""Actual bundle mutation probes; run only after the positive CI replay."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from verify_preview_review import WHEEL


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    a = parser.parse_args()
    verifier = Path(__file__).with_name("verify_preview_review.py")

    def json_edit(root, name, key, value):
        file = root / name
        payload = json.loads(file.read_bytes())
        payload[key] = value
        file.write_text(json.dumps(payload), encoding="utf-8")

    def append(root, name):
        p = root / name
        p.write_bytes(p.read_bytes() + b" ")

    def corrupt_mapping(root):
        p = root / "local-review-evidence.json"
        e = json.loads(p.read_bytes())
        first = next(iter(e["source_mapping"].values()))
        first["git_blob_sha1"] = "0" * 40
        p.write_text(json.dumps(e), encoding="utf-8")

    cases = (
        ("wrong-source", lambda r: json_edit(r, "source-claim.json", "git_commit", "0" * 40), "SOURCE_CLAIM_MISMATCH"),
        ("generated-manifest", lambda r: append(r, "module.openrgd.json"), "GENERATED_MANIFEST_MISMATCH"),
        ("descriptor", lambda r: append(r, "extensions/visual-preview.json"), "DESCRIPTOR_BYTES_MISMATCH"),
        ("wheel", lambda r: append(r, WHEEL), "PROPOSAL_REPLAY_MISMATCH"),
        ("registry", lambda r: json_edit(r, "registry-review.json", "installable", True), "REGISTRY_REPLAY_MISMATCH"),
        ("source-map", corrupt_mapping, "LOCAL_REVIEW_EVIDENCE_MISMATCH"),
        ("forged-authority", lambda r: json_edit(r, "local-review-evidence.json", "grants_authority", True), "LOCAL_REVIEW_EVIDENCE_MISMATCH"),
        ("extra-file", lambda r: (r / "unexpected.json").write_text("{}"), "BUNDLE_FILE_INVALID"),
        ("symlink", lambda r: (r / "unexpected-link").symlink_to(r / "source-claim.json"), "BUNDLE_FILE_INVALID"),
        ("missing-file", lambda r: (r / "wheel-inspection.json").unlink(), "BUNDLE_MEMBERSHIP_MISMATCH"),
    )
    for name, mutate, reason in cases:
        with TemporaryDirectory(prefix="visual-review-negative-") as tmp:
            root = Path(tmp) / "bundle"
            shutil.copytree(a.bundle, root)
            mutate(root)
            result = subprocess.run([sys.executable, "-O", str(verifier), "--upstream", str(a.upstream),
                                     "--source-commit", a.source_commit, "--bundle", str(root)],
                                    capture_output=True, timeout=60)
            if result.returncode == 0 or result.stdout or reason.encode() not in result.stderr:
                raise RuntimeError("MUTATION_NOT_REJECTED_AS_EXPECTED:" + name + "\n" +
                                   result.stderr.decode(errors="replace")[-2000:])
            print("PASS " + name + ": " + reason, flush=True)
    print("10/10 actual review bundle mutations rejected; no authority or installation.")


if __name__ == "__main__":
    main()
