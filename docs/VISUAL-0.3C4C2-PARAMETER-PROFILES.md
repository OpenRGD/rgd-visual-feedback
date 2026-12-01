# VISUAL-0.3C.4C.2 — Experimental Parameter Profiles (owner)

**Finite offline research, not a robot configuration or release.** Stacked on C.4B `94c482752bf1895c906ffe79ca789c051314f47d`. One engine and immutable profile per session, no mid-stream parameter switching. Existing C.4A/C.4B entry points and schema bytes retained; Natural is exactly the previous contextual behavior, verified by comparison. Original runtime/Composer, pack, source timestamps, functional colors, priority, watchdog, cut semantics and legacy operational files unchanged.

## Interaction design

Inspired by [Ableton Macro Variations](https://www.ableton.com/en/live-manual/12/instrument-drum-and-effect-racks/) for named recallable settings, [Blender animation editors](https://docs.blender.org/manual/en/latest/animation/animation_editors.html) for timeline/curves, and [progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/) for separating common and expert controls. These are interaction references, not biological evidence. Start with four descriptive presets, show the eyes before technical parameters, allow a fixed reference for comparison. No personality/emotion claim. Owner parameters are bounded integers, not UI-defined formulas.

| Parameter | Minimal | Natural | Attentive | Expressive |
| --- | ---: | ---: | ---: | ---: |
| geometry_ms | 300 | 240 | 200 | 320 |
| gaze_ms | 160 | 120 | 100 | 140 |
| active_gaze_ms | 120 | 80 | 60 | 100 |
| blink_interval_pct | 150 | 100 | 90 | 80 |
| blink_duration_pct | 100 | 100 | 90 | 110 |
| micro_duration_ms | 280 | 280 | 240 | 360 |
| micro_intensity_pct | 0 | 100 | 75 | 150 |
| breath_period_pct | 125 | 100 | 100 | 85 |
| breath_intensity_pct | 0 | 100 | 50 | 150 |
| contextual_blink | false | true | true | true |

Exact allowed ranges in `rhythm_profiles.py` / local profile schema; active gaze <= standard gaze checked semantically; named preset bytes cannot be changed under same name, custom is explicit. Percent settings scale the C.4B research constants or current recipe blink timing using bounded integer rounding; amplitude scales remain inside recipe geometry bounds. Contextual and micro cues with disabled setting are suppressed, not delayed. Existing 1000ms contextual refractory and fixed cue offsets, state cuts, gesture and evidence semantics remain unchanged. No source authority, authentication, deployment or installation inferred.

## Reproduce

```bash
python scripts/profiled_rhythm_preview.py --preset natural --describe > natural.json
python scripts/profiled_rhythm_preview.py --preset attentive > attentive-trace.json
# For own research only, edit the exported profile ID to custom and bounded fields:
python scripts/profiled_rhythm_preview.py --profile custom.json > custom-trace.json
```

Profile record SHA-256 is over sorted compact UTF-8 JSON, exact ASCII keys and integer/boolean values; not signature, attestation or registry identity. Each profiled sample carries complete record and digest. CLI reads bounded local JSON only; no partial stdout on rejection. Console can precompute named profiles from exact pinned owner and select at same sample/time, show advanced effective values, and export a profile; no browser policy or sliders without actual owner computation. Interactive custom tuning remains a separate controlled offline computation gate. No production config writes or live integration. Tests cover defaults, bounds, named preset spoofing, profile identity, effective timing and amplitudes, exact runtime parity, C.4A/C.4B regressions, hard cuts, stale gaze, and CLI.
