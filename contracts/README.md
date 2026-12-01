# Visual Feedback candidate contract inventory

Visual Feedback owns these **local candidate** contracts. They are not shared Core authorization, observation or device-delivery contracts. Resolve IDs locally in test tooling. No HTTP schema retrieval is required.

| Contract | Role | Authority |
|---|---|---|
| voice-event v0.1 | Existing local six-event lifecycle request | Legacy same-user IPC; not authenticated producer proof |
| visual-studio-profile v0.1 / v0.2 | Offline matching and expressive scene drafts | Preview only |
| eye-expression v0.1 | Declarative recipe | Preview only; no internal emotion claim |
| cognitive-expression-proposal v0.1 | Untrusted suggestion for review | No persistent or hardware authorization |
| eye-pack v0.1 | Robot-neutral recipe/scene pack | No physical binding |
| visual-catalog-snapshot v0.1 | Bounded private catalog projection | Read-only, not attested |
| eye-compose-input v0.1 | Synthetic snapshot | Not live evidence |
| eye-frame-plan v0.1 | Bare declarative eye rendering intent | Not physical rendering |
| eye-compose-result v0.1 | Synthetic functional/social/gaze composition | No source authentication or device write |
| expression-director-step v0.1 | Synthetic session/sequence input | No live ingress |
| expression-director-result v0.1 | One synthetic temporal decision and original composition | No actuation/delivery authority |
| director-runtime-tick/result v0.1 | Synthetic event-to-Director finite runtime | Local fixture ABI; no Voice ingress or authority |
| expressive-continuity-result v0.1 | Synthetic sampled eye geometry plus unchanged C.1 target | Local research output; renderer must not add another animation |
| contextual-rhythm-result v0.1 | Opt-in synthetic contextual animation, one shared continuity sampler | Research only; no audio/attention/physical evidence |
| rhythm-profile / profiled-rhythm-result v0.1 | Immutable bounded experimental profile and profile-bound sample | Research only; exact profile digest, no authority |
| ri-status-report v0.1 | Legacy desired/applied/Voice report projection | Unknown time/freshness; no RI observation or physical claim |

Output schemas describe the already existing bare results. They do not validate correctness of a claimed computation. The separate cognitive plan extension, Studio matching result, catalog disk records and runtime reports are not newly promoted to shared contracts in this wave. Dynamic reference, exact Python integer representation, time ordering, original timestamp freshness, scope, per-session replay and cross-field equality remain owner/consumer semantic checks. The Console intentionally accepts a narrower safe JS integer domain (up to 2^53−1); Python accepts the exact nonnegative signed-64-bit domain. No implicit loss of precision or conversion is permitted. Future wire encoding for full-width live counters is a shared owner decision.

The existing standalone schemas embed recipe shapes so historical offline consumers do not require a new registry. Tests compare all four copies to the owner recipe (Cognition narrows origin to cognitive_proposal). New result schemas reference the existing recipe and frame-plan IDs; the offline registry has no network retrieval. Upstream RI/Core fixture blobs are unchanged.
