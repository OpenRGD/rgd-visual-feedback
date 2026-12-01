# VISUAL-0.3C.4B — Contextual Animation & Expressive Rhythm

**Candidate / finite offline A/B research / no live integration.** Stacked on C.4A `f6a37f0b5c018dfbda20d7658382ed7d6f8bddd3` (Visual #15), independent of #14. Existing C.1 tick and runtime, Director, Composer, pack, recipes, original 16 schemas, operational files and package metadata unchanged. Refactor C.4A to a shared sampling pipeline with the original periodic policy as default; ContextualRhythm selects a single alternative. Existing C.4A suite and result schema retained. No separate renderer.

## Evidence and hypotheses

- Hömke, Holler & Levinson (2018), [Eye blinks are perceived as communicative signals in human face-to-face interaction](https://doi.org/10.1371/journal.pone.0208030): manipulating virtual-listener blink duration affected speaker response length. Not a calibration of robot blink durations.
- Iimori, Furuya & Takashio (2023), [Face Robot Performing Interaction with Emphasis on Eye Blink Entrainment](https://doi.org/10.1109/RO-MAN57019.2023.10309625): context-sensitive blinking at conversational pauses improved understanding in their experiment; poor timing may hurt affinity. We have no authenticated pause/entrainment input; playback.ended/transcription.started are explicit synthetic lifecycle boundaries, not measured acoustic pauses.
- Stedtler et al. (2025), [Gaze and movement adaptation in response to delayed robotic movement during turn-taking](https://doi.org/10.1038/s41598-025-17140-9): timing affected monitoring and engagement in their task. Do not infer human attention or optimize rapport from our simulated gaze samples.

All timings and amplitudes below are selected for controllable tests, not derived as universal biological or HRI constants. A/B compares identical input events and original runtime output. No claim of naturalness until human evaluation.

## Policy and timing

| Primitive | C.4B research default |
| --- | --- |
| Contextual blink | accepted transcription.started (transcribing) or playback.ended (idle); original event time +80 ms; recipe duration; 1000 ms spacing for contextual admission, including reserved/missed slot |
| Spontaneous blink | existing recipe interval/duration, reanchor after contextual slot, no replay |
| Micro-pulse | accepted turn.started (awaiting_user) or inference.started (thinking); original time +60 ms, 280 ms smooth pulse; openness +0.025, pupil +0.02, mirrored brow ±1° clamped to existing bounds |
| Visual breathing | only recipe mode breathe and phase idle (4800 ms) or speaking (3600 ms); smooth openness +0.018 and pupil +0.02, bounded; no breathing claim |
| Gaze | original C.4A 120 ms; 80 ms for fresh shifts >=0.18 on any axis during awaiting_user/listening/speaking; no deadband, added direction or source restamp |
| Sampling | min owner deadline, transition boundary, blink/micro/breath hints; 20 ms while active, no autonomous scheduler |

Single contextual blink slot and single micro slot, no queues. Cues must be newly accepted by actual C.1. Late receipt beyond the original scheduled onset discards the cue; jumping over a clip discards it, never catches up. Heartbeats never initiate/restart contextual cues. Capture ended maps to connecting and is blocked. No punctuation, lip-sync, inferred silence, gaze at a human face, eye-contact claim or imitation of human blink. No event mapping to real Voice.

Functional scene/palette/ring/mic/blank and all evidence remain immediately from the unchanged owner runtime result. Contextual blink phase survives played→ready because both are idle with the same recipe; new functional phase interrupts pending/active decoration. Active social gesture, gesture expiry/interruption, fault, stale, resync, display unavailability, critical states and reduced motion suppress all extra decoration and clear pending state. Refractory reservation persists across cancellation for conservative spacing. A periodic blink, contextual blink, micro or visual breathing never stack simultaneously in the sampled frame. Breathing phase resets after ornament suppression; intentionally not a velocity-continuous oscillator at interruption. Geometry interpolation remains owner C.4A; freshness loss immediately snaps gaze to owner target. No extra animation on the consumer. Sampled result has a new closed local schema referencing C.4A field shapes; retains unmodified runtime target and separate sampled geometry/diagnostics. No source, identity, physical or installation authority.

## Reproduce / compare

```bash
PYTHONPATH=src python -m unittest discover -s tests -p test_contextual_rhythm.py -v
python scripts/contextual_rhythm_preview.py --policy compare
python scripts/contextual_rhythm_preview.py --policy contextual --sample-index 3
```

Finite fixture expands C.1 timeline with additional sampling. Compare returns two arrays (or selected samples); original runtime outputs must be identical. No partial output on rejected timeline. Max 128 ticks/256 KiB. Test-only schema validation, no network retrieval. Future Console research mode should choose exactly one sampling policy and render sampled eyes plus current target palette/functional ring literally; no CSS/JS easing/blink/breathe/scan in sampled mode. Measure cue timing, visual continuity, suppressed/missed events, perceptual ratings and actual render latency in isolated lab; no effect on operational robot. C.2/C.3 live clock/producer/watchdog, qualified attention and PERIPH remain separate gates.