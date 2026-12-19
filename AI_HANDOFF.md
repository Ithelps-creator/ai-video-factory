# AI Agent Handoff

## Primary objective

Build an automated video generation factory capable of producing
high-quality physics-based music videos and educational animations.

## Immediate priority

Generate visually satisfying balls-and-rings physics clips with numerous
distinct, validated trajectories.

The ball must naturally collide with rotating rings, escape through gaps
and progressively destroy the ring stack through genuine clearances.

Do not replace this behavior with artificial orbital motion, permanent
inner enclosures, teleportation, velocity resets or scripted collisions.

## Music synchronization objective

Users choose arbitrary muffled and spacious sections on the music timeline.

The solver should generate physical movement that matches those sections:
- Muffled: ball enclosed by a surviving ring.
- Spacious: genuine outward crossing.
- Return to muffled: genuine re-enclosure.

Natural motion and synchronization must both pass acceptance.

This problem remains unresolved.

## Working baseline

The original V14 engine is the approved reference baseline.

Preserve it and develop experimental approaches separately.

Default seed: 277.

Previously validated variation seeds:
277, 296, 387, 436, 513, 596, 688.

## Handoff test results

Original V14: 7/7 passed.
Physics Studio: 23 passed, 1 failed, 4 errors, 1 skipped.

Two errors require unavailable local Dune snapshot data.
Three failures relate to directed trajectory or timing acceptance.
Local music fixtures were intentionally excluded.

No full-resolution synchronized production acceptance is claimed.
Clean-machine installation has not yet been verified.

## Development rules

- Preserve validated physics and approved acoustic processing.
- Do not weaken validation merely to make tests pass.
- Do not label approximate synchronization as exact.
- Keep generated media, secrets and user data outside Git.
- Work on separate branches and run regression tests.
- Update the roadmap after meaningful engineering changes.

Read the existing roadmap and source code for implementation details.
