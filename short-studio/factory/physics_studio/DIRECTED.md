# Native V14 motion review | December 12

The directed preview is a motion review whenever its physical sequence misses the design. The directed export rejects those results. The audition remains an audio-only design. In macOS Terminal run

    cd ~/short-studio
    python -m factory.physics_studio.dune_preview

This submits a new 540 × 960 preview with the saved Dune selection via the normal guarded worker. On success it prints the generated path. It does not change the project. No new video was produced in the sandbox.

## What changed

The old solver solved for a spring from a desired radial velocity and adjusted gravity, drag and feed. That made the trajectory glide along a spiral. The native adapter has no forces, runtime geometry controls or contact overrides. It accepts the approved V14 physical configuration, preserves the project's seed and colors, and uses the existing observer with its default 0.28 px hysteresis. The V14 engine and painter files were left untouched in this correction.

The planner branches before contact with a selected ring. It selects cap contacts around the requested times and the ending, adjusts one initial phase by fractions of a pellet clearance divided by radius, and refines near a viable ending. The displacement stays within the configured V14 angular jitter. All other lanes keep their original geometry. Branches copy the full existing state. Full replay from time zero must reproduce all trial events. Physical assessment and frozen motion checks precede synchronization ranking. This is a limited optimizer and does not establish infeasibility from exhaustion. It currently requires full stack clearance, including for short arrangements.

## Dune result

The source stayed at 59.947609098119706–125.54592587838606 s with the original sections and settings. Three candidates passed physical and visual filtering. The best changed ring 1685 by -0.01630512774388318 rad. Its motion matches V14 until near the last cap interaction. Planning and verification took 12.42 s, cached replay about 0.52 s. No encoded timing or render time is available.

Requested outward, inward and outward times were 14.904690, 22.563502 and 41.266965 s. Nearest matching directions were 17.619792, 20.081250 and 44.044792 s. All missed, with 51 actual changes and 53.295% agreement. Only 0.278125 s of the 7.658812 s hall was outside, with 0.220833 s continuous. The longest returning excursion anywhere was 0.566667 s. The final ring cleared at 63.472861 s.

The requested first muffled period exceeds the native 12 s no-release gate. With approved pitch 1.832 px and clearance 3.948 px, the center is already outside the next ring at a full release, barring an unresolved proof. Exact opening silence conflicts with progressive removal. This does not prove the separate 7.659 s excursion impossible. Do not retime music or replace motion to conceal either problem.

See NATIVE_ACCEPTANCE.md for thresholds. Local evidence lives in .scratch/native/validation.json, comparison.jpg and elapsed.jpg. Validation history columns are tick, front, remaining, feed, active radius, x, y, vx, vy at 60 Hz. The comparison uses ten 10% removal stages, decoded approved and rejected video frames and native stills for the new candidate. The elapsed sheet rows are reference, matched, zoom15, zoom30 and rejected. The approved and rejected simulations reproduced their export event logs. The new candidate has not been watched as a complete video.
