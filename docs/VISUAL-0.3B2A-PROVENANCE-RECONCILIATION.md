# VISUAL-0.3B.2A — Provenance & Publication Reconciliation: producer evidence replay

**Offline review candidate only.** 1 December 2026. A merged through Visual #13 at `05afa22c4279531043cd89fce77610b37761dcf8`; exact approved source `9331a90d78eda04598f3aa51dcb9920677ad36de`, no tree differences. B.1 frozen at `86f87a85e8d4804d1687d92599f212e6c599ea57`; preserve both ancestors and the original source locks, all 17 operational paths, canonical pack and historical manifest. No version bump, Core/Registry/Manager repin, publication, install or hardware.

## Deliverable

B.1 built a real wheel and retained a review bundle. B.2A adds a separate read-only process that independently reads the exact committed regular Git blobs and replays the producer projection, Core-generated facade, manifest, Core proposal and wheel inspection, Registry review and legacy Manager discovery using the existing exact upstream pins. It compares all supplied bundle members, exact metadata, package bytes and staged license, and validates source-map commitments. Fixed paths, bounded reads, extra/missing files and symlinks rejected. The projection and manifest construction are shared with B.1, not a new canonical provenance schema. Runtime code and package contents are unchanged; producer source identity necessarily changes with the reviewed commit.

The verifier uses trusted stable full local checkouts and a private stable review directory, not arbitrary remote URLs or a concurrent hostile filesystem. It never imports or executes the wheel, and does not attest builder isolation, validate signed publisher identity or re-execute the producer's venv/timeline claims. Those claims remain separately tested by B.1. CI explicitly tests actual bundle mutations under Python -O, and runs on Python 3.10/3.12. All authoritative flags remain false.

```bash
python scripts/review_preview_wheel.py --upstream .upstream --source-commit "$(git rev-parse HEAD)" --out /path/to/new/private-bundle
python scripts/verify_preview_review.py --upstream .upstream --source-commit "$(git rev-parse HEAD)" --bundle /path/to/new/private-bundle
```

## Owner reconciliation gates (HOLD)

| Owner | Existing request / disposition | Next evidence required |
| --- | --- | --- |
| Core | [#25 / VISUAL-PACK-01](https://github.com/OpenRGD/openrgd/pull/25#issuecomment-7260783396); actual B.3D still refuses SOURCE_PATH_INVALID | Versioned scoped source/materialization profile, exact Git tree/path projection, generated metadata, build inputs and independent verifier; preserve original profile. |
| Registry | [#8](https://github.com/OpenRGD/rgd-modules/pull/8#issuecomment-7260784243); review_required only | Real builder provenance and independently authorized review, exact-key reservation, ledger transaction, signed authenticated catalog projection. |
| Manager | [#5](https://github.com/OpenRGD/rgd-module-manager/pull/5#issuecomment-7260784883); legacy refuses missing release | Reviewed wheel install policy, exact dependency/host/material binding, isolated prefix, receipt and separate activation/health. |
| PERIPH | No device code in passive preview | Separate reviewed device binding and lifecycle; no second BLE owner. |

No owner return authorizing the scoped profile or admission found at this checkpoint. B.2A is a producer-local evidence improvement, not completion of B.2 or a substitute for shared contracts. Next B.2B: consume actual Core/Registry return, pin exact reviewed revisions, repeat positive and negative provenance tests with real source. B.3 remains HOLD until admission and Manager policy are independently reviewed. Do not invent a staging Git commit, modify shared verifier locally or reserve a release key using unsigned evidence. Do not rebuild Console/robot or repin the existing preview consumer on this change.
