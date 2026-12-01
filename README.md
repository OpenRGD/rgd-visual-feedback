# OpenRGD Visual Feedback

Hardware-agnostic visual feedback for embodied robotic systems.

## Version 0.2.0

First operational adapter:
- Miracles.Star BLE RGB-IC
- Persistent Bluetooth connection
- Automatic reconnection
- Unix socket IPC
- Configurable visual states
- CLI and systemd user service

## Architecture

OpenRGD Events
  -> Visual Feedback
  -> Hardware Adapter
  -> Physical Output

## Supported states

- idle
- listening
- thinking
- speaking
- error
- off

## First implementation

Paky-01 humanoid robot.

Physically tested on Ubuntu 22.04.

## Documentation

See README_IT.md and docs/VOICE_IO_HOOK.md.

## Safety

Visual feedback is independent from actuator control
and the deterministic Somatic Runtime.

## Reusable eye-expression pack (candidate)

- [Core Eye Expressions v0.1](docs/SHARED_EYE_EXPRESSIONS.md): 21 robot-neutral eye recipes in Visual Feedback, plus an offline generator for any robot ID. All outputs are preview-only. Visual Effects Studio in `rgd-console` is a UI consumer, not a duplicate engine.

## VISUAL-0.3A owner consolidation candidate

The candidate preserves the operational v0.2.0 adapter and the reviewed offline Studio/Composer/Director/catalog and RI status work. Read [owner audit](docs/VISUAL-0.3A-OWNER-CONSOLIDATION.md) and [contract inventory](contracts/README.md). This is **not** a v0.3 published package, Registry admission, runtime bridge or hardware commissioning. Existing service users must not reinstall or restart merely to test the offline candidate.

## VISUAL-0.3B.1 passive packaging candidate

[Preview wheel and discovery boundary](docs/VISUAL-0.3B1-PACKAGING-DISCOVERY.md). Separate preview distribution, generated with exact owner sources and common candidate review tools. Not a published release or Manager-installable module; do not upgrade the legacy daemon.
