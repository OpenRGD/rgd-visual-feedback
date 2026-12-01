#!/usr/bin/env python3
"""Build one real passive preview wheel from reviewed committed source bytes.

Trusted CI/review checkouts only. Reuse exact Core/Registry/Manager candidates.
No Registry writes, keys, signature generation, install policy or device access.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
PIN = {
    "core": "9c313230fd16ab660f5d191d2379494cd1f706fc",
    "registry_preview": "30e01acb9346ec8fe754607346fcf757d86eed39",
    "registry_legacy": "0268b3748042d04fd3561553616388368881e04a",
    "manager": "acd89eb774e0223ce82df487902918bf9f06294b",
}
MODULE = "org.openrgd.visual-feedback"
VERSION = "0.3.0-alpha.1"
PACKAGE = "rgd_visual_preview"
RECIPE = "packaging/preview/"
SOURCE_BASE = "9331a90d78eda04598f3aa51dcb9920677ad36de"
CODE = ("expressions.py", "studio.py", "expression_packs.py", "eye_composition.py",
        "expression_director.py", "preview_json.py", "preview_api.py")
SCHEMAS = (
    "eye-expression.v0.1-candidate.schema.json",
    "cognitive-expression-proposal.v0.1-candidate.schema.json",
    "visual-studio-profile.v0.1-candidate.schema.json",
    "visual-studio-profile.v0.2-candidate.schema.json",
    "eye-pack.v0.1-candidate.schema.json",
    "eye-compose-input.v0.1-candidate.schema.json",
    "eye-frame-plan.v0.1-candidate.schema.json",
    "eye-compose-result.v0.1-candidate.schema.json",
    "expression-director-step.v0.1-candidate.schema.json",
    "expression-director-result.v0.1-candidate.schema.json",
)
PACK = "packs/eyes/core-v0.1.json"
FIXTURE = "examples/expressions/expression-director.synthetic.json"


def source_projection():
    """Fixed producer-local projection, not a Core provenance contract."""
    ext_path = "extensions/visual-preview.json"
    return [
        (RECIPE + "pyproject.toml", "pyproject.toml"),
        ("LICENSE", "LICENSE"),
        *((RECIPE + name, PACKAGE + "/" + name)
          for name in ("__init__.py", "__main__.py", "facade.py")),
        *(("src/rgd_visual/" + name, PACKAGE + "/" + name) for name in CODE),
        (PACK, PACKAGE + "/" + PACK),
        *(("contracts/" + name, PACKAGE + "/contracts/" + name) for name in SCHEMAS),
        (RECIPE + "extension.json", PACKAGE + "/" + ext_path),
    ]


def manifest_bytes(ext_raw, ext_path, facade_path, facade_raw):
    from proposal import digest, encode_proposal, parse
    ext = parse(ext_raw)
    return encode_proposal({
        "schema_version": "openrgd.module-manifest.v0.1-candidate",
        "module_id": MODULE, "module_version": VERSION,
        "display_name": "OpenRGD Visual Feedback — passive preview",
        "functional_roles": ["interaction", "simulation"],
        "extension_descriptors": [{"path": ext_path, "sha256": digest(ext_raw)}],
        "command_facades": [{"descriptor": {"path": facade_path, "sha256": digest(facade_raw)},
                             "extension_descriptor_path": ext_path, "artifact_slot_id": "wheel"}],
        "artifact_slots": [{"slot_id": "wheel", "artifact_kind": "python_wheel",
                            "media_type": "application/zip", "platform_profile": "py3-none-any",
                            "package_name": ext["implementation"]["name"],
                            "package_version": ext["implementation"]["version"],
                            "extension_descriptor_paths": [ext_path]}],
        "dependencies": [], "grants_authority": False,
    })


def need(value, code):
    if not value:
        raise RuntimeError(code)


def run(*args, cwd=None, env=None, timeout=90):
    result = subprocess.run(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if result.returncode:
        raise RuntimeError("Reviewed test command failed:\n" + result.stderr.decode(errors="replace")[-4000:])
    return result.stdout


def expected_provenance_blocker(commit):
    """Predict only the pinned profile's first rejection on this repo tree.

    The combined source has more than MAX_FILES entries. This does not
    qualify a narrower source projection, increase the Core limit or
    replace the actual Core source_inventory call.
    """
    from provenance import git_read, MAX_FILES
    listing = git_read(ROOT, "ls-tree", "-r", "-z", "--full-tree", commit, limit=65536)
    need(listing.endswith(b"\0"), "GIT_TREE_INVALID")
    rows = listing[:-1].split(b"\0")
    if len(rows) > MAX_FILES:
        return "SOURCE_ENTRY_LIMIT"
    # Historical B.1/B.2A profile: the first regular path is .github/...
    first = rows[0].split(b"\t", 1)
    need(len(first) == 2 and first[1].startswith(b".github/"),
         "UNREVIEWED_SOURCE_LAYOUT")
    return "SOURCE_PATH_INVALID"


def checkouts(upstream):
    for name, commit in PIN.items():
        actual = run("git", "--no-replace-objects", "-C", str(upstream / name), "rev-parse", "HEAD").decode().strip()
        need(actual == commit, "UPSTREAM_PIN_MISMATCH:" + name)
    core = upstream / "core" / "contracts"
    # Explicit ordered import paths, no provider package on the review path.
    paths = [core / family / "v0.1.0" for family in (
        "module-publication", "publication-trust", "build-provenance",
        "release-ledger", "release-admission", "module-planning", "manager-service")]
    paths.extend((upstream / "registry_legacy", upstream / "registry_preview" / "tools",
                  upstream / "manager" / "src"))
    sys.path[:0] = [str(path) for path in paths]


def review(args):
    checkouts(args.upstream.resolve(strict=True))
    from proposal import digest, encode_proposal, parse, project_command_facade, propose, ProposalError
    from wheel_inspection import inspect_wheel, read_archive, InspectionError
    from provenance import git_read, git_object_hash, source_inventory, ProvenanceError
    from review_publication import review_publication, ReviewError
    from rgd_module_manager.legacy import LegacyReader
    from rgd_module_manager.discovery import discover_legacy, exact_status
    from planning_contract import PlanningError, validate_discovery

    commit = args.source_commit
    need(re.fullmatch(r"[a-f0-9]{40}", commit), "EXACT_SOURCE_COMMIT_REQUIRED")
    need(git_read(ROOT, "cat-file", "-t", commit) == b"commit\n", "SOURCE_COMMIT_REQUIRED")
    need(run("git", "--no-replace-objects", "-C", str(ROOT), "rev-parse", "HEAD").decode().strip() == commit,
         "REVIEW_CHECKOUT_MUST_MATCH_SOURCE")
    run("git", "--no-replace-objects", "-C", str(ROOT), "merge-base", "--is-ancestor", SOURCE_BASE, commit)
    need(not args.out.exists(), "OUTPUT_DIRECTORY_ALREADY_EXISTS")
    mapped = {}
    package_files = {}
    with TemporaryDirectory(prefix="visual-wheel-review-") as temp:
        temp = Path(temp)
        source = temp / "source"
        source.mkdir()
        def blob(path):
            # Fixed local path keys; reuse Core's bounded Git object reader.
            row = git_read(ROOT, "ls-tree", "-z", commit, "--", path)
            fields, name = row.rstrip(b"\0").split(b"\t", 1)
            mode, kind, oid = fields.decode("ascii").split()
            need(name.decode("ascii") == path and mode == "100644" and kind == "blob",
                 "SOURCE_FILE_NOT_REGULAR")
            data = git_read(ROOT, "cat-file", "blob", oid, limit=65536)
            need(git_object_hash("blob", data) == oid, "SOURCE_BLOB_MISMATCH")
            return data, oid

        def stage(path, target):
            data, oid = blob(path)
            dst = source / target
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            mapped[target] = {"source_path": path, "git_blob_sha1": oid,
                              "sha256": digest(data), "size_bytes": len(data)}
            if target.startswith(PACKAGE + "/"):
                package_files[target] = data
            return data

        for path, target in source_projection():
            stage(path, target)
        ext_path = "extensions/visual-preview.json"
        ext_raw = package_files[PACKAGE + "/" + ext_path]
        ext = parse(ext_raw)
        # Core generates the facade declaration; no hand-copied CLI metadata.
        facade_path = "openrgd_commands/" + ext["cli"]["entry_point_name"] + ".json"
        facade_raw = encode_proposal(project_command_facade(ext_raw))
        descriptors = {ext_path: ext_raw, facade_path: facade_raw}
        manifest = manifest_bytes(ext_raw, ext_path, facade_path, facade_raw)
        for path, data in ((facade_path, facade_raw), ("module.openrgd.json", manifest)):
            target = PACKAGE + "/" + path
            dest = source / target
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            package_files[target] = data

        # Explicitly characterize today's common provenance profile; do not
        # pass a fabricated staging Git commit or sign a different source tree.
        try:
            source_inventory(ROOT, commit, PACKAGE)
        except ProvenanceError as exc:
            provenance_block = str(exc)
            need(provenance_block == expected_provenance_blocker(commit),
                 "UNEXPECTED_PROVENANCE_BOUNDARY:" + provenance_block)
        else:
            raise RuntimeError("SOURCE_LAYOUT_GATE_CHANGED_REVIEW_REQUIRED")

        # Build trusted staged sources only with already installed builder tools.
        # SOURCE_DATE_EPOCH makes ZIP timestamps stable, not a reproducibility claim.
        env = {**os.environ, "SOURCE_DATE_EPOCH": "1764547200", "PIP_NO_INDEX": "1",
               "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1"}
        env.pop("PYTHONPATH", None)
        dist = temp / "dist"
        run(sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(dist),
            str(source), env=env, timeout=120)
        wheels = list(dist.glob("*.whl"))
        need(len(wheels) == 1, "EXPECTED_ONE_WHEEL")
        wheel = wheels[0]
        raw = wheel.read_bytes()
        source_claim = encode_proposal({"repository_uri": "https://github.com/OpenRGD/rgd-visual-feedback",
                                        "git_commit": commit})
        artifacts = {"wheel": raw}
        proposal = propose(manifest, descriptors, artifacts, source_claim)
        proposal_raw = encode_proposal(proposal)
        inspection = inspect_wheel(manifest, descriptors, artifacts, source_claim, proposal_raw, wheel.name)
        review_result = review_publication(manifest, descriptors, artifacts, source_claim, proposal_raw)
        archive = read_archive(raw)
        need({p: b for p, b in archive.items() if p.startswith(PACKAGE + "/")} == package_files,
             "WHEEL_PAYLOAD_MISMATCH")
        from email.parser import BytesParser
        metadata_path = next(p for p in archive if p.endswith(".dist-info/METADATA"))
        metadata = BytesParser().parsebytes(archive[metadata_path])
        need(not metadata.get_all("Requires-Dist"), "UNEXPECTED_WHEEL_DEPENDENCY")
        need(metadata.get("Requires-Python") == ">=3.10", "PYTHON_REQUIREMENT_MISMATCH")
        need(not any(p.endswith(("/driver.py", "/server.py", "/cli.py", "/catalog.py", "/voice_events.py"))
                     for p in archive), "OPERATIONAL_CODE_IN_PREVIEW")

        def denied(fn, exc, code=None):
            try:
                fn()
            except exc as error:
                if code is not None:
                    need(str(error) == code, "WRONG_REJECTION_CODE")
            else:
                raise RuntimeError("EXPECTED_REJECTION_MISSING")

        # Common consumers reject different bytes and any claim that this
        # unsigned review proposal is already a discovery/catalog entry.
        altered = {**descriptors, ext_path: ext_raw + b" "}
        denied(lambda: propose(manifest, altered, artifacts, source_claim), ProposalError,
               "DESCRIPTOR_DIGEST_MISMATCH")
        denied(lambda: inspect_wheel(manifest, descriptors, {"wheel": raw + b" "},
                                     source_claim, proposal_raw, wheel.name), InspectionError)
        denied(lambda: review_publication(manifest, descriptors, {"wheel": raw + b" "},
                                         source_claim, proposal_raw), ReviewError)
        denied(lambda: validate_discovery(proposal_raw), PlanningError)
        prefix = temp / "manager-prefix"
        prefix.mkdir()
        discovery = discover_legacy(LegacyReader(prefix))
        need(not discovery["installable"] and not discovery["grants_authority"], "MANAGER_AUTHORITY")
        denied(lambda: exact_status(discovery, MODULE, VERSION), PlanningError,
               "DISCOVERY_RELEASE_NOT_FOUND")
        need(not any(prefix.iterdir()), "DISCOVERY_WROTE_INSTALLATION")
        need(not proposal["installable"] and not inspection["installable"] and not review_result["installable"],
             "REVIEW_GRANTED_INSTALLATION")
        need(not any(x["grants_authority"] for x in (proposal, inspection, review_result)),
             "REVIEW_GRANTED_AUTHORITY")
        need(not any(name == PACKAGE or name.startswith(PACKAGE + ".") for name in sys.modules),
             "PROVIDER_IMPORTED_DURING_REVIEW")

        # Explicit test-only venv, offline pip, no Manager install or host activation.
        # Verify that the package works without checkout path or BLE dependencies.
        venv = temp / "venv"
        run(sys.executable, "-m", "venv", str(venv), env=env)
        python = str(venv / "bin/python")
        run(python, "-m", "pip", "install", "--no-index", "--no-deps",
            "--disable-pip-version-check", str(wheel), env=env, cwd=temp)
        case = temp / "timeline.json"
        case.write_bytes(blob(FIXTURE)[0])
        expected = json.loads(run(sys.executable, str(ROOT / "scripts/expression_director_preview.py"),
                                  "--input", str(case), cwd=ROOT, env=env))
        actual = json.loads(run(python, "-I", "-m", PACKAGE, "timeline", "--input", str(case), cwd=temp, env=env))
        need(actual == expected and len(actual) == 8, "INSTALLED_PREVIEW_DIVERGED")
        selected = json.loads(run(python, "-I", "-m", PACKAGE, "timeline", "--input", str(case),
                                  "--frame-index", "0", cwd=temp, env=env))
        need(selected == expected[0]["composition"], "FRAME_EXPORT_DIVERGED")
        declared = json.loads(run(python, "-I", "-m", PACKAGE, "describe", cwd=temp, env=env))
        need(declared == parse(manifest), "DESCRIBE_DIVERGED")
        # Validate actual installed outputs through owner schemas loaded from
        # packaged resources, not merely through fixture expectations.
        from jsonschema import Draft202012Validator
        from referencing import Registry, Resource
        schemas = [json.loads(package_files[PACKAGE+"/contracts/"+name]) for name in SCHEMAS]
        schema_registry = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas)
        for schema in schemas:
            Draft202012Validator.check_schema(schema)
        result_schema = next(s for s in schemas if s["$id"].endswith("/expression-director-result.v0.1"))
        validator = Draft202012Validator(result_schema, registry=schema_registry)
        for result in actual:
            validator.validate(result)
        # Metadata entry-point and registration-only fixture. This is NOT the
        # historical loader; actual ABI adoption remains a separate owner gate.
        probe = '''
import importlib.metadata as m
import importlib.util
import sys
from unittest.mock import patch
assert importlib.util.find_spec("rgd_visual") is None
assert importlib.util.find_spec("bleak") is None
assert importlib.util.find_spec("rgd_visual_preview.driver") is None
assert importlib.util.find_spec("rgd_visual_preview.server") is None
dist=m.distribution("rgd-visual-feedback-preview")
ep=tuple(dist.entry_points)
assert len(ep)==1 and ep[0].group=="rgd.commands"
assert ep[0].name=="rgd-visual-preview"
hook=ep[0].load()
registered={}
class RegistrationFixture:
    def command(self,name):
        def add(fn):
            assert name not in registered
            registered[name]=fn
            return fn
        return add
with patch("builtins.open",side_effect=AssertionError("open during attach")), patch("builtins.print",side_effect=AssertionError("execution during attach")):
    hook(RegistrationFixture())
assert sorted(registered)==["describe","timeline"]
assert "bleak" not in sys.modules
'''
        run(python, "-I", "-c", probe, cwd=temp, env=env)
        invalid = temp / "invalid.json"
        payload = json.loads(case.read_bytes())
        payload[0]["composition"]["source_kind"] = "live"
        invalid.write_text(json.dumps(payload))
        denied_run = subprocess.run([python, "-I", "-m", PACKAGE, "timeline", "--input", str(invalid)],
                                    cwd=temp, env=env, capture_output=True, timeout=15)
        need(denied_run.returncode == 2 and not denied_run.stdout, "INSTALLED_LIVE_INPUT_NOT_DENIED")

        out = args.out.resolve()
        out.mkdir(parents=True, exist_ok=False)
        shutil.copyfile(wheel, out / wheel.name)
        (out / "module.openrgd.json").write_bytes(manifest)
        for path, data in descriptors.items():
            target = out / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        for name, value in (("source-claim", parse(source_claim)), ("release-proposal", proposal),
                            ("wheel-inspection", inspection), ("registry-review", review_result),
                            ("legacy-discovery", discovery)):
            (out / (name + ".json")).write_bytes(encode_proposal(value))
        evidence = {
            "source_commit": commit, "upstream_pins": PIN, "source_mapping": mapped,
            "generated_package_paths": [PACKAGE + "/" + facade_path, PACKAGE + "/module.openrgd.json"],
            "wheel_filename": wheel.name, "wheel_sha256": digest(raw),
            "wheel_payload_exact": True, "test_venv_install": True,
            "timeline_matches_owner": True, "frame_export_matches_owner": True,
            "local_registration_fixture": True, "actual_core_loader_verified": False,
            "legacy_discovery_refused_unpublished_release": True,
            "core_provenance_blocker": provenance_block,
            "source_provenance_verified": False, "publisher_verified": False,
            "manager_install_verified": False, "publication_committed": False,
            "installable": False, "grants_authority": False,
        }
        (out / "local-review-evidence.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
        print(json.dumps({"module_id": MODULE, "module_version": VERSION,
                          "wheel": wheel.name, "wheel_bytes": len(raw), "wheel_sha256": digest(raw),
                          "archive_files": len(archive), "mapped_files": len(mapped),
                          "timeline_frames": len(actual), "owner_byte_match": True,
                          "core_wheel_inspection": "PASS", "registry_review": review_result["review_status"],
                          "manager_legacy_discovery": "NOT_ADMITTED",
                          "core_provenance": provenance_block, "test_venv_install": True,
                          "actual_core_loader_verified": False, "installable": False,
                          "grants_authority": False}, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    review(parser.parse_args())
