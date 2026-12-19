# Physics Animation Studio

Start the existing factory using `Launch Video Factory.command` while it is idle, then open `http://127.0.0.1:8765/#physics`. Physics Animation has its own projects, uploads, render queue, cache and storage at `factory/physics-data/`. The educational worker and physics worker share the existing `factory/generation.lock`. The host watchdog wraps every studio search, audio preview and render. Project editing, framing stills and bounded waveform extraction run in the loopback server.

## Workflow

Create a project, choose camera and colors, upload MP3/WAV/M4A, and select the exact music segment. Drag waveform edges to change the selection, click inside the waveform to seek, or enter timestamps directly. A fixed duration makes either handle move the full selection. Click Original, Muffled, Hall or Transition to hear the selected sound. The Ending preview encodes the actual last four seconds before escape and the configured hold afterward, with the same source clock as the full video. Motion preview gives seven silent seconds in draft resolution.

The approved preset uses V14 seed 277, the exact V14 physics defaults and Reference Matched framing. Copy or edit project settings independently. The studio proposes a four-second ending hold. Seed search uses real simulated trajectories. Select a candidate before rendering in Find Matching Simulation mode, or use Align Song to Escape to align a manual musical climax within the selected segment.

The renderer supports 270×480, 540×960 and 1080×1920 at 30 or 60 fps. A job writes its MP4 and settings under its UUID, and an optional project export collection creates a hard link plus a sidecar. Download and Reveal in Finder work from render history. Completed files are kept. Projects use atomic version-one JSON. Render request snapshots are independent of later edits. Reuse settings allows switching to a newer engine. Render again requires the original engine version.

## Engine and job contracts

`engines.py` registers an adapter with a unique ID, version, settings validator, geometry and event clock, still and motion renderer, shader builder and audio triggers. Add future engine adapters there. The dashboard's current physics parameter form is the Balls & Rings schema. New engines with different controls will also need descriptions for their controls. The approved V14 files and earlier exports stay in their original directory.

All studio video renders consume a 60 fps simulation/cache timeline. 30 fps samples every second frame. The collision event stores an exact physical time. For studio renders, a tick-by-tick observer tracks the ball relative to the innermost surviving ring. An outward reveal requires the solver's genuine open-gap crossing token and positive clearance past a hysteresis band. The return to muffled follows inward motion or the ball becoming enclosed by the next surviving ring. After the last enclosing ring clears, the outside mix persists. Final visible-frame time is still available for manual music alignment, and physical clearance is recorded separately. Both paths share one source clock. Attack defaults to 55 ms and adapts to short excursions. Return defaults to 105 ms. The envelope reverses smoothly from its current gain. The hall IR continues running even while its contribution fades down. Alimiter compensates its latency. Cropped ending video takes its audio from the already-processed timeline. The same rule leaves a non-escaping audio audition muffled. Full movie jobs report non-escape as a simulation validation error.

Physics cache keys exclude music, colors, camera and resolution. Visual keys add styling, camera, resolution, output FPS, clip, deadline and renderer versions. Audio keys bind the source hash, source offset, event time, acoustics, effects and duration. SHA-256 manifests protect cached media. Audio-only changes reuse the encoded visual track and stream-copy it into the final mux. Old temporary cache files are bounded separately from completed exports. Job state reports actual stage and frame or seed counts. Cancellation sends SIGINT to the watchdog started by this server. After a server restart, an existing worker can finish and update its record; a stopped owner is marked interrupted or canceled. Recovering a historical worker with a recycled OS PID has not been exercised.

HTTP entry point `/api/physics` lists projects, assets, renderer options and jobs. POST routes provide `upload`, `save`, `delete`, `still`, `submit`, `cancel`, `repeat`, `reveal` and `clear-temporary`. GET routes provide `jobs/<id>`, `jobs/<id>/media`, `jobs/<id>/metadata` and `assets/<id>/media`. Uploaded files stay local in UUID directories and are limited to 64 MiB per upload. FFmpeg restricts input format and protocol. No arbitrary filesystem paths are accepted over HTTP.

## Continuous acoustic comparison

Open the two synchronized 19.53-second excerpts before the final flash:

```bash
open simulations/ring-v14/exports/audio-v4-continuous/V14-continuous-acoustics.mp4
open simulations/ring-v14/exports/audio-v4-continuous/V14-constant-muffled-control.mp4
open simulations/ring-v14/exports/audio-v4-continuous/timeline.png
```

The control holds the trapped path at the same level using the same music and video. The diagnostic PNG shows radial position, moving live boundary, binary enclosure and blend. The NPZ gives x/y, ring index and radius every 960 Hz physics tick, plus the actual 48 kHz blend. JSON lists directional events and encoded verification. The older four v3 listening clips below are historical one-off comparisons. The dashboard's one-off acoustic auditions retain their audition fade.


The V2 integrated soundtrack was rejected. The new comparisons use one copied V14 visual excerpt and start the reveal at 2.866667 s in the excerpt, corresponding to the first zero/flash frame at 55.266667 s. Physical centerline crossing was at 55.255807 s and clearance/removal at 55.258138 s. A, B and C use the same passage from the rejected MP4. D aligns the new diffuse profile to the approved audition's 45 s source cue. That cue fits the short clip, but would require a negative source offset in the full V14 video. Full renders can select a later climax or a naturally shorter seed.

The approved taps are still selectable. Cleaner Enclosure uses two double-precision low-pass filters with a slightly more open passband. Diffuse Hall keeps the direct signal and adds low-level band-damped stereo reflections and a 0.92 s decaying impulse response. The alternatives are listening candidates.

```bash
open simulations/ring-v14/exports/audio-v3-review/{A-approved-profile,B-cleaner-enclosure,C-diffuse-hall,D-climax-aligned}.mp4
```

Each has an audio-only WAV and decoded timing measurements in the same directory. Browser playback logic pauses all competing players and discards stale result sources on project/settings changes. Browser playback still needs a manual check.


The 280/550 Hz two-pole low-pass and 0.55 trapped gain feed the approved 650 ms quarter-sine transition. Hall uses the exact approved 45/90/160/250 ms echoes and gains. Global limiter ceiling is 0.85 with compensated latency and auto makeup disabled. Mono is supported through stereo conversion. Source playback speed and sample timeline are preserved. Additional acoustic presets remain unreviewed by ear.

Guarded review regeneration command, for an output directory without the already-created review files:

```bash
cd $HOME/short-studio
python ~/blackhole-short/watch.py \
  python -m factory.physics_studio.review \
  "$HOME/Downloads/Dune-Part-Three-SnapYT.App.mp3" --offset 35
```

Open the existing corrected reviews:

```bash
open simulations/ring-v14/exports/v14-{reference-matched,zoom30}-audio-v2.mp4
open simulations/ring-v14/exports/v14-audio-v2-transition.mp4
open simulations/ring-v14/exports/v14-audio-v2-ending.wav
open simulations/ring-v14/exports/v14-audio-comparison-old-then-new.wav
```

## Tests and remaining acceptance

```bash
python -m unittest factory.physics_studio.test_studio -v
python -m unittest discover -s simulations/ring-v14 -v
python -m factory.physics_studio.smoke "$HOME/Downloads/Dune-Part-Three-SnapYT.App.mp3"
```

The guarded HTTP smoke runs inside a temporary loopback server namespace and exercises music upload, waveform, project persistence, a still, muffled preview, a synchronized ending video, two draft jobs and audio-only visual reuse, plus cancellation. A separate guarded 1080×1920/60 job verified the full media path. The actual browser access host was unavailable. To check the UI manually, choose Physics Animation, save and reopen a project, compare camera presets, upload a song, drag both waveform handles, play each acoustic audition, run a two-seed search, then render and play a draft. Confirm history download and Finder reveal. Try cancellation on a new motion preview. Confirm the original Create, Library and Publishing tabs still open.

Remaining acceptance includes browser interaction/playback, human listening to the corrected remuxes, restart recovery under a live worker, and a repeat of the 1080p performance check after final metadata and cache integrity improvements. Full collision/acoustic trigger extensibility beyond the registered engine, waveform zoom, automatic beat suggestion and autosave are future work.

## Reverb Studio

Open **Physics Animation → Reverb Studio** after selecting music. The current
production hall is the initial selection. A different preset or customized
setting applies to the project when selected and persists when the project is
saved. Restore production default returns to the existing hall. The V5 Soft
Hall, Large Warm Hall and Dreamy Hall impulses are reproduced exactly at their
factory settings. Other presets use local band-damped, stereo diffuse,
dispersive modal, gated or causal reverse-swell impulse responses. Shimmer is
disabled because octave-shifted feedback is not implemented.

To compare settings, configure one sound and choose **Use current settings for
B**, then edit A. Prepare a hall-only, transitions-only, or synchronized
preview. For synchronized mode, times are relative to the selected existing
video, and the soundtrack follows the project's source segment from the
original simulation clock. The default approved V14 excerpt contains repeated
crossings. A completed project video can also be selected. Maximum preview
length is 20 seconds. A, B and bypass use simultaneous buffers on one browser
audio clock, with gain ramps on switch. The muted video follows the audio
position. Level matching applies to audition playback only.

Custom preset JSON persists independently from projects. It can be renamed,
updated, duplicated, exported, imported or deleted. A saved project retains
its full settings when a preset record is deleted. Imported presets that use a
local IR still need that uploaded IR in the same factory library. WAV impulses
must be mono or stereo at 8–96 kHz, at most four seconds and under 4 MiB.
The impulse display is a backward-integrated energy decay view, not a room
measurement.

The 26 supported built-in choices were rendered on short impulse fixtures and
produced distinct decoded outputs. Guarded HTTP checks covered custom IR and
preset persistence, all three A/B modes, preview-cache reuse, audition/export
parity and reuse of encoded video after an audio-only change. Browser access
was unavailable. To smoke-test manually, open an existing simulation in the
studio, prepare a synchronized audition, play and switch A/B/bypass several
times, seek across a crossing, and switch projects during playback. Check
that the song continues at the same position and that only one player is
audible. Auditory approval of the factory profiles is pending.

## Reverb sample gallery and music markers

Open **Physics Animation → Reverb sample gallery** to audition the stored
preset samples. The local index and verification data live in
`simulations/ring-v14/exports/reverb-gallery/gallery.json`. The 26 short
samples share the same approved V14 excerpt, 17 crossing events and Dune song
segment. Three full-length hall alternatives preserve the original 3,532
1080×1920 frames at 60 fps. Shimmer remains unavailable.

To match an animation to music, select the song segment and open **Music
marker synchronization**. Add a marker at the audio playhead, then choose
outward, inward, final escape, beat or climax. Edit its song-relative time,
priority and tolerance, or drag its short colored line from the top of the
waveform. Run **Find trajectories**, compare the signed millisecond errors,
and use one of the candidates. Continue with Full preview or Render MP4.
The chosen plan is saved with the project. Render settings or music range
changes can require a new search.

The solver tries a valid source offset on the existing configuration first,
then cached trajectories, seeds and bounded launch-velocity/gap/rotation
perturbations. It scores ordered physical events and reports unmatched
targets. The guard and shared generation lock still apply. The approved
V14 solver, original timeline-driven audio mode and presets remain intact.

Three full-length Dune marker samples and their exact errors are in
`simulations/ring-v14/exports/music-sync-verified/`. Their markers are
local spectral-onset picks near different V14 crossings. They use the same
verified trajectory at different source offsets. Alternative trajectory
selection was checked independently. The original shorter-timing-index
exploration is kept separately in `music-sync-review/`.
