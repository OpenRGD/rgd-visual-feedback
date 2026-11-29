# VISUAL-0.3A — Owner Consolidation & Contract Audit

**Candidate / offline-first / no rollout.** 29 November 2026. Single owner review branch, not a published 0.3 release.

## Source consolidation

- Operational main: `08a9f14b4114eff75987dda682e51975b7e617d3`, package 0.2.0.
- Director #12 `1cd2d4ba5b86dba428a89e18b1e31317db82cc6b` incorporates #3, #4, #5, #6, #7, #8, #10 and #12. Historical base was the Voice candidate (now merged).
- RI #11 `2bc1374a17739f607851c8a0197d98a9b78f81cb`, independent.
- Manifest #1 `f15180eddeca871e9c2c3b4c3180fa62094d176d` — see exact machine lock; historical proposal, not Registry admission.
- Consolidation `9d306a3c8f25aece0ebd1c43874f5b4dae1b72e9`: four parents (main, Director, RI, historical manifest), exact 79-file tree union with no overlapping independent lane modifications. Machine-readable source lock and Git audit verify it. Main is untouched; no historical branch is force-pushed, merged or closed.

## Contract findings and dispositions

| Finding | Disposition |
|---|---|
| Eye Frame Plan, Composer result and Director result had version labels and actual Console readers, but no owner JSON Schemas | Add closed candidate output schemas matching existing structures; no output field or behavior change |
| Four owner schemas had rounded signed-64-bit upper bound | Correct to 9223372036854775807; existing runtime bounds unchanged; never modify pinned RI/Core schemas |
| Reserved robot keys and malformed enum containers differed from Console/pack checks | Reject reserved synthetic scope and invalid enum type in Composer/Director; no live identity decision |
| Composer file reader allowed duplicate keys, Director maintained its own bounded reader | Share bounded UTF-8 JSON reader between the two preview commands; reject duplicates/non-finite constants, no stdout on failure |
| Four standalone schema recipe copies | Keep existing consumer compatibility; assert their exact structural equivalence to the canonical recipe (Cognition origin narrowed). New schemas use local refs |
| Legacy manifest advertises only set_state/status; Voice event exists and manager has evolved | Preserve manifest byte-for-byte as historical proposal; not a current capability/discovery/installation descriptor |
| Legacy v0.2.0 IPC same-user socket, volatile session gate and direct ring control | Freeze operational sources, protocol, install scripts and version. No runtime extension or migration in A |
| Legacy package metadata describes BLE and only packages Python src | Checkout-only preview assets are not a reviewed distributable module; version, package data, verified wheel/provenance and activation require B |
| Full-width Python integers vs JS safe subset | No narrowing of owner time domain or implicit coercion; Console preview intentionally narrower. Live encoding to be decided with common Core/Chronograf contracts |
| Output report vs physical observation | Preserve RI status projection, unknown time and no binding/observation; desired/applied are not optical evidence |

Remaining review: schema structural validation cannot prove actual computations, authentication, referential integrity, chronological replay, or semantic equality. Producer and consumer tests exercise these separately. Legacy manual IPC parsing, same-user trust, session eviction/restart and stale-state handling are not upgraded or declared safe for live Director. The preview reader assumes an operator-controlled checkout, not hostile filesystem races. Other catalog and Studio JSON ingestion paths are unchanged, not covered by the new two-command reader.

## Ownership and external boundaries

Reviewed candidate references (not normative or grants):

- [Core Manager ABI #36](https://github.com/OpenRGD/openrgd/pull/36), `9c313230fd16ab660f5d191d2379494cd1f706fc`: seven read-only methods; Manager owns local lifecycle. [Manager #5](https://github.com/OpenRGD/rgd-module-manager/pull/5), `acd89eb774e0223ce82df487902918bf9f06294b`. B must review actual Registry/Manager packaging and lifecycle; no additional local manager, no install via legacy manifest.
- [PERIPH #3](https://github.com/OpenRGD/rgd-periph/pull/3), `bbb9983f9c914237509818a73759e9ca51fe1bd3` common-security inventory: independent identity, scope/capability/purpose, time/lease, revocation/fencing, replay and restart reconciliation. Reuse reviewed common contracts rather than new Visual grants/issuers. Visual owns composition and device output; PERIPH owns peripheral access/lifecycle. No new transport selected.
- [RI #15](https://github.com/OpenRGD/rgd-reality-ingress/pull/15), `c11d1dde299bc27e3d5f05c8c9bef9a4451dd41c` and [COG #21](https://github.com/OpenRGD/rgd-cognition/pull/21), `3e745b3c66698d55f0de0914ad6dfe314e90e4b3`: proposed live evidence/attention boundaries, not physical authorization. No direct RI-to-driver, no re-stamped age, no raw stream bypass, no Work authority from status. D needs a typed, authorized and time-qualified proposal from owners; gaze falls neutral on absent/degraded data.
- [Voice lifecycle hook](VOICE_IO_HOOK.md): six current lifecycle events are legacy requested ring states, not complete capture/playback/turn evidence; C must reconcile actual producer, session/turn and clock/authority/revocation, watchdog, error priority and delivery before enabling live Director.
- [Console #29](https://github.com/OpenRGD/rgd-console/pull/29), `2fd9f8ea6bbd13501218c1165a9e6bbcabb0d3c9`: actual pinned consumer and authoring roundtrip tests. Preserve generic pack bytes and existing result envelopes. #24 owns consolidated Console; no second permanent lab or separate update on robot.

## Acceptance

- Offline package tests on 3.10 and 3.12, existing fixture conformance plus new owner output and boundary regression tests; RI pinned fixture suite independently retained.
- Git source union and runtime freeze check. Actual pinned Console scripts consume new owner outputs, generate authoring steps and exercise Python CLI; exact pack compared.
- Existing candidate source lock identifies checkout; not a signed build/installation or health receipt. No live IPC call, BLE, USB/CAN, physical observation, new service or permission.
- No merge/publish/version bump until owner review. Next B: Module Manager/PERIPH boundary and release readiness, then C: Voice Runtime in a separate fail-closed non-actuating lab. No mini-PC rebuild needed in A.
