# VISUAL-0.3C.4A — Expressive Continuity & Transition Research

**Offline finite research / no renderer integration / no runtime rollout.** Stacked on C.1 exact `79dc529fb6980490968c102711e2c0f988146712` (Visual #15), independent of packaging #14. Existing C.1 input, runtime, Director, Composer, pack, recipes, original 15 schemas and operational paths unchanged. No timing claims about humans, displays, or real scheduling.

## Research and design decisions

- Eye geometry already has openness, pupil scale, brow tilt and two normalized gaze axes per eye. Keep the owner recipe as target; do not create an alternate expression engine.
- [RO-MAN 2023, Face Robot Performing Interaction with Emphasis on Eye Blink Entrainment](https://doi.org/10.1109/RO-MAN57019.2023.10309625) motivates investigating blink timing relative to conversation, not assuming all extra motion improves affinity. [See You See Me, 2016](https://pmc.ncbi.nlm.nih.gov/articles/PMC5618804/) studies timing in gaze-contingent HRI; real gaze timing needs experimental qualification. [W3C SC 2.3.3](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions) motivates an opt-out for nonessential motion in web UI. No claim of WCAG compliance or biologically validated timing.
- Pinned Console #29 `2fd9f8ea6bbd13501218c1165a9e6bbcabb0d3c9` [EyeScreen](https://github.com/OpenRGD/rgd-console/blob/2fd9f8ea6bbd13501218c1165a9e6bbcabb0d3c9/apps/web/src/components/expressive-eyes.tsx) currently has CSS breathe/scan and an authoring timer for blink. [CompositionOutputs](https://github.com/OpenRGD/rgd-console/blob/2fd9f8ea6bbd13501218c1165a9e6bbcabb0d3c9/apps/web/src/components/eye-composition-preview.tsx) uses target recipe with blink=false, but EyeScreen still selects animation class from recipe. New output must have one sampling owner: future renderer consumes sampled geometry literally, uses current target palette/functional ring/blank flag immediately and disables local CSS/JS blink/scan/breathe/transitions for this mode. Legacy consumers stay unchanged. No browser repin here.

## Candidate sampling policy

| Channel | Local research default | Rule |
| --- | --- | --- |
| Shape (openness, pupil, brow) | 240 ms | Bounded cubic smoothstep t²(3−2t), exact endpoints, no overshoot |
| Fresh gaze | 120 ms | Separate track; retarget from evaluated current position |
| Sampling hint | 20 ms while active | Advisory, min of channel deadlines, owner deadlines and blink boundary |
| Blink | Existing recipe interval and duration | Deterministic open interval + blink; 40% close, 60% reopen; minimum openness 0.12 |

Durations chosen for controllable experiments, not measured display or HRI latency. Smoothstep is position-continuous on retarget, **not velocity-continuous**; no physical trajectory/jerk guarantees. No interpolation of state, functional color, ring, indicators, identity or evidence. No repeated restart on heartbeat or identical target. Independent channels avoid gaze retarget delaying a facial expression. On stale/withdrawn/unavailable gaze snap to the owner target, never continue an old direction. Gesture expiry or incompatible interruption cuts shape immediately; compatible replacement may retarget. Error, unknown/stale Voice, resync, disabled/lost display, reduced motion and critical states bypass all interpolation; recovery starts at current target, never old geometry. Reduced-motion suppresses this layer's blink and easing immediately, not the functional state change.

Blink phase is anchored per eligible functional phase and recipe timing, not per tick/gesture. No random microexpressions, invented attention, periodic blink replay or catch-up burst. Missed intervals sample only current time. Source continuity and physical display remain unqualified. Blink modulates openness only; no full eyelid occlusion beyond existing recipe bounds. Deferred: experimentally tune curves/durations, velocity-continuous retarget, interruption behavior, contextual blinking/turn pauses, microexpressions and gaze hysteresis, plus actual browser/static renderer acceptance. Do not infer human attention or emotion from the output.

## Implementation and local test

```bash
PYTHONPATH=src python -m unittest discover -s tests -p test_expressive_continuity.py -v
python scripts/expressive_continuity_preview.py
python scripts/expressive_continuity_preview.py --sample-index 3
```

Input is exact C.1 tick, not an externally supplied target. Staged runtime copy guarantees a rejected tick does not commit state; overhead unqualified. Output wraps unchanged actual owner result and separately reports pre-blink and sampled eye geometry, canonical frame geometry via plan_eye_preview, per-track transition/remaining, blink and next deadline. No partial CLI output on invalid timeline; maximum 128 ticks/256 KiB. No substitute Composer result; schema local and closed. All authorization and hardware flags false. The fixture expands the existing 18 C.1 ticks with extra sample points; tests verify exact original runtime parity and schema, repeated sample deterministic output, transition continuity, cut/recovery, blink, reduced motion, clock bounds and CLI rejection. No service, installation, package change, Console deployment or physical evidence.
