# VISUAL-0.3BC — Source consolidation before operator acceptance

User requested source consolidation on main. Merge the reviewed independent B.2A and C.4C.2 histories; their only overlapping source path relative to the consolidated A main is `scripts/check_owner_consolidation.py`. Preserve all other exact bytes, all historical source locks, all 19 existing schema files and the 17 frozen operational paths. Audit each historic stage against its actual committed tree and verify the combined union, not a weakened broad allowlist.

- B.2A packaging review source: `78b0e6d34d12d444c18ddda3b385c9da25772d99` ([#14](https://github.com/OpenRGD/rgd-visual-feedback/pull/14)). The preview wheel remains a passive restricted projection of the original Composer/Director; new runtime/profile modules are intentionally NOT added to that wheel. Rerun real wheel, independent bundle replay and mutation tests. Source publication, registry admission, installation and live authority remain blocked; record the actual pinned Core diagnostic.
- C.4C.2 expressive owner source: `5bc4e991c407fa248e6d3ec23900118d9b46f897` ([#15](https://github.com/OpenRGD/rgd-visual-feedback/pull/15)). Console #31 uses this exact owner commit and selected blobs, unchanged. No operational version bump, hardware access, authentication, service, package installation or deployment.
- Main baseline: `05afa22c4279531043cd89fce77610b37761dcf8`. Merge candidate parents are C then B. After exact-head CI and merge, main is source only. Future additions require an explicit successor source lock. Operator acceptance is still separate from code merge; no claim of real display or acoustic output.

CI must run Foundation, RI and preview wheel review before merge. Existing module publication holds are not lifted by source consolidation.

## Consolidation diagnostic correction

Initial combined tree `4a2869161a32938cb78de0e68019d45850eb311e`: 134 committed file entries exceed the pinned Core profile's MAX_FILES=128. Both actual wheel CI jobs correctly refused source inventory with SOURCE_ENTRY_LIMIT rather than historical SOURCE_PATH_INVALID. The review producer and independent replay now predict the exact first refusal from the committed listing and pinned MAX_FILES, then still invoke the real Core validator and require exact equality. Acceptance or any other failure remains a hard stop. No Core changes, threshold increases, scoped inventory bypass or new projected wheel inputs. The two diagnostic-only script paths are explicit reviewed reconciliation exceptions; both lane histories remain unchanged.
