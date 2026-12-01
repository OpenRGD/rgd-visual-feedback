# VISUAL-0.3B.1 — Module Packaging & Discovery Boundary

**Candidate / offline review / not an admitted release.** Source baseline [Visual #13](https://github.com/OpenRGD/rgd-visual-feedback/pull/13) `9331a90d78eda04598f3aa51dcb9920677ad36de`, 5/5 CI. Retain main operational package 0.2.0, root historical manifest, all original driver/service/installer code, Console and PERIPH unchanged. Do not install on the robot.

## Decision: package the passive extension first

| Identity layer | Candidate value |
|---|---|
| Module release key (SemVer proposal, not a reservation) | org.openrgd.visual-feedback@0.3.0-alpha.1 |
| Extension declaration | org.openrgd.visual-feedback.preview@0.3.0a1 |
| Python distribution (PEP 440) | rgd-visual-feedback-preview==0.3.0a1 |
| Import root | rgd_visual_preview |
| Artifact slot | wheel / python_wheel / application/zip / py3-none-any |
| Scope | interaction + simulation; synthetic preview only |

The separate distribution and import root avoid replacing the installed `rgd-visual-feedback`/`rgd_visual` package. This is a distribution projection, not a fork: exact committed owner Python modules are staged byte-for-byte, with their existing relative imports, along with the canonical pack and ten applicable candidate schemas. The only added owner execution wrapper is finite `preview_api.run_timeline`, reused by the original checkout CLI and the new facade. No copied renderer, TTL or gesture policy. No BLE dependency, legacy IPC, daemon/driver/config, catalog writer, RI report projection, robot profile, systemd service or device permission is included. The latter functions retain their owner source and require separately reviewed later packaging/lifecycle decisions.

## Actual common contracts

- Core [#36](https://github.com/OpenRGD/openrgd/pull/36) `9c313230fd16ab660f5d191d2379494cd1f706fc` (includes publication #19, wheel inspection #20, build provenance #25, admission #26 and planning #27). Reuse actual `project_command_facade`, `propose`, `inspect_wheel`, `source_inventory`, `validate_discovery`; no new copied shared schema.
- Registry [#8](https://github.com/OpenRGD/rgd-modules/pull/8) `30e01acb9346ec8fe754607346fcf757d86eed39`, with the actual legacy catalog at `0268b3748042d04fd3561553616388368881e04a`: independently recompute the proposal using `review_publication`. Legacy index unchanged; no signed publication or ledger transaction.
- Module Manager [#5](https://github.com/OpenRGD/rgd-module-manager/pull/5) `acd89eb774e0223ce82df487902918bf9f06294b`: actual `discover_legacy` and `exact_status` against a new empty temporary prefix. Unpublished Visual release must not appear; Core rejects the proposal as a DiscoveryReport. This is negative boundary conformance, not positive authenticated preview discovery or Manager installation.

The generated module envelope binds actual descriptor bytes; the extension descriptor is authored once, the command facade metadata is projected by Core, and wheel inspection binds package and entry point metadata. No duplicate capabilities on the module wrapper. The reviewed registration hook uses a proposed Typer-style command root and registers describe/timeline only; it is exercised on a local registration fixture. Core's canonical CLI still has external loading disabled, so actual loader ABI, namespace/enable policy and activation are HOLD. No console_scripts or auto-registration.

## Build and review

Use a disposable trusted local checkout at the exact reviewed head and the four independently pinned upstream checkouts as in `.github/workflows/visual-preview-wheel.yml`. CI installs pinned test-only build/validation tools. The producer script reads selected committed regular Git blobs using Core's bounded reader, builds in a temporary staging tree without build isolation or network dependency acquisition, then invokes the actual Core/Registry reviewers before any test-only import. It compares the package payload to staged bytes and checks the exact owner pack. An explicit no-index/no-deps pip install in a fresh throwaway CI venv then runs the actual packaged timeline against the same eight-frame owner fixture, validates the existing result schema and checks selected-frame export and rejection of live input. This is local wheel execution evidence, not an install through Module Manager.

```bash
python scripts/review_preview_wheel.py --upstream .upstream \
  --source-commit "$(git rev-parse HEAD)" --out /path/to/new/private-review-directory
```

The retained review bundle contains the actual wheel, generated candidate module/extension/facade bytes, source claim, generated proposal, wheel inspection, Registry review, legacy discovery and unsigned local evidence (source-to-stage byte mapping, not a new canonical provenance contract). CI artifact retention 7 days. No tag, release, PyPI, signature, publisher credentials or publication. The same release key may not be reused for changed bytes after reservation/admission; this candidate key is not reserved.

## Blockers and next handoff

**Core B.3D provenance profile is narrower than this real owner repository.** Its exact verifier admits only a root pyproject + one root import-package tree, matching every package file byte-for-byte. Actual Visual has src layout, a separate legacy package, tests/docs, canonical assets and generated manifest/facade projection. The real `source_inventory` rejects the repository with `SOURCE_PATH_INVALID` (the first `.github/...` path fails its restricted path grammar, before the root-layout check). Even excluding that path would not satisfy the single-root source-layout profile. The first CI attempt exposed the precise diagnostic; the negative test now expects that exact code. Do not manufacture a new Git commit representing the staging tree, re-sign a false source identity, or duplicate the owner source into a second tracked package. Ask Core to review an explicit scoped source/recipe/materialization profile (including transformed paths, generated metadata and exact membership). Registry owns the future provenance/ledger/delegation/review/admission transaction. No private signer keys are created here.

**Manager** currently has only the legacy Git/Cargo installer and read-only preview planning (preview locks not installable). Require approved Python wheel install profile, exact wheel/dependency/host policy, isolated prefix/venv, receipts and separate enable/execute/health axes, independent trust and lifecycle authorization. No Visual-specific parallel installer or discovery service. Registry and Manager must own future positive discovery from admitted catalog. B.1 does not change them.

**PERIPH** remains the owner of physical peripheral access/lifecycle. No new identity, grants, token, lease or device broker. B.2 will reconcile the shared publication/provenance/discovery gaps and define lifecycle/PERIPH boundary before Voice runtime. Legacy driver remains sole existing BLE owner; no competing adapter.

B.1 acceptance is a real local package and review-boundary CI, not production readiness. The installation state of the robot is unchanged. Do not repin or rebuild Console/mini-PC until the integrated owner/Manager review.
