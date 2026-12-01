# VISUAL-0.3C.1 — Expression Director Runtime Architecture

**Candidate / finite offline synthetic lab / no runtime rollout.** 1 December 2026.
Independent lane on consolidated main `05afa22c4279531043cd89fce77610b37761dcf8`, not stacked on B.2A #14. Preserve owner Director, Composer, pack, recipes, original 13 contracts and 17 frozen operational paths. Packaging lane remains independent; reconcile the shared source-audit script before any combined merge. No module version or upstream pin changes.

## Source review: Voice is not yet a qualified input

[Voice main ccfb4a4](https://github.com/OpenRGD/rgd-voice/tree/ccfb4a434e60bc97ecdd0777d59f0c84fe0d2bdd). Actual six-event [relay](https://github.com/OpenRGD/rgd-voice/blob/ccfb4a434e60bc97ecdd0777d59f0c84fe0d2bdd/rgd_voice_lab/visual_feedback.py) has bounded queue, drops old events, session/sequence but no on-wire original time or turn. Separate [Voice lifecycle candidate](https://github.com/OpenRGD/rgd-voice/blob/ccfb4a434e60bc97ecdd0777d59f0c84fe0d2bdd/contracts/voice-lifecycle.v0.1.schema.json) has UTC, not qualified common monotonic clock/turn. Actual VAD shim observes first PCM, inference callback spans STT/TTS; legacy ready may conflate empty capture/cancellation/standby. [Progressive Piper](https://github.com/OpenRGD/rgd-voice/blob/ccfb4a434e60bc97ecdd0777d59f0c84fe0d2bdd/docs/VOICE-0.5A.1-PROGRESSIVE-PCM-CANARY.md) emits playback start on first successful pipe write and end after drain; no optical/acoustic evidence. Error followed by playback stop must not clear an error latch. No adapter from these legacy contracts is provided. No new canonical Voice contract is asserted.

## Layering

Synthetic event + explicit caller tick → bound session/turn/sequence/time admission → Voice-stage reducer → unchanged Director (one-shot gestures) → unchanged Eye Composer (functional priority, gaze/display, ring) → declarative preview. No color/geometry/render policy duplication.

- One serialized synthetic session bound to robot, preview session and producer session; strict contiguous tick and voice counters starting at zero. Fixed turn ID, no old-turn replay; 256 turn IDs, never evict; explicit new lab instance at capacity/recovery. No authenticated identity, persistent anti-replay or session manager.
- Explicit ready, turn start, capture start/end, transcription, inference, playback start/end, complete/cancel and fault. Capture end alone does not mean inference started. No speaking on TTS/queued PCM alone. Synthetic events explicitly declare resulting stage and capture/playback confirmations. Heartbeat must confirm the same current stage and evidence; tick/receipt cannot renew source timestamp.
- Only same synthetic clock domain, exact signed-64-bit integer, strict source-time increase (same-ms events currently unsupported), no future events. Delayed in-budget events apply at the next tick without retroactively altering prior outputs; original time remains visible. Existing 2000 ms Voice freshness, 700 ms gaze freshness; age boundary inclusive, watchdog tick at TTL+1. No source event can hide a missed watchdog boundary.
- Gap, stale event, expired watchdog or explicit transport loss latch resync_required; withdraw Voice/mic and render neutral connecting, interrupt gestures. Recovery requires explicitly new synthetic runtime, not a reset command. Replayed/invalid event rejects atomically; caller must still tick. No autonomous watchdog or actual availability guarantee.
- Error terminates active turn and latches fault until explicit fresh voice.ready in same continuous session. Fault heartbeat can keep actual synthetic error fresh. If fault sample becomes stale, display falls to connecting and diagnostics retain fault_latched; persistent alarm visual policy needs a separate reviewed supervisor path. Fault/cancel do not prove physical stream stopped.
- Social gestures: reuse original Director compatibility, expiry and replay protection. Compatible gesture can persist across functional changes; no new cross-turn gesture policy. Functional palette and ring remain authoritative in preview; display-only failure does not alter ring. Gaze/reduced motion remain Composer-owned. Next tick hint is min(Voice expiry, gaze expiry, active gesture expiry); advisory only, no timer or real scheduling.
- Full synthetic half-duplex turn only. No duplex, barge-in, TTS sentence boundary mapping, producer heartbeat injection, COG/RI or device binding. No interpolation or actual animation clock added; renderer receives existing eye-frame plan.

## Review and usage

```bash
PYTHONPATH=src python -m unittest discover -s tests -p test_director_runtime.py -v
python scripts/director_runtime_preview.py
python scripts/director_runtime_preview.py --frame-index 8
```

18-step fixture includes ready, listening, processing, progressive-playback surrogate, fault/recovery and watchdog expiry. CLI emits no partial output on rejected timeline. New local tick/result schemas describe synthetic fixture only; nested Director and Composer results are unchanged. Explicit schema and semantic tests, no network retrieval. Future live path requires Voice owner event contract and qualified capture/player semantics, Core/Chronograf clock mapping, PERIPH identity/revocation/lifecycle and authorization, independent alarm handling, real separate-process deadlines, restart and delivery acceptance. Do not repin Console, publish module or connect legacy socket to this class.
