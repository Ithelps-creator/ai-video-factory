# V14 fixed camera comparisons

The reviewed V14 host preview and default settings are preserved. Camera magnification is opt-in through `--camera-scale` or `generation.camera_scale`. The transform magnifies the physical scene around the fixed ring center. The screen-space countdown retains its size and position. The renderer makes no fit-to-bounds or time-based camera adjustments.

## Reference evidence

The sole reference is the pink 478×850 clip `references/simulations/WhatsApp Video 2026-12-06 at 14.20.29.mp4`. Radial and colour masks examined all 1,782 decoded frames at a 239×425 proxy. The fixed ring center is near (119,220) in proxy pixels. The opening diameter is 112 proxy px, or 46.9% of viewport width and 26.4% of height. Median diameter through the trapped section is approximately 46.9–49.4% of width, including the last active segment. The flash and debris confound rim detection after escape. This pattern and the fixed counter support a fixed camera.

The isolated bright coloured ball core in the trackable samples spans roughly 2–9 pixels in the 478 px source width (0.5–1.9%). This is an approximate apparent diameter because compressed bloom and colour thresholds change the detected area. Radial brightness has a recurring period around 2.5 source pixels (0.52% of width), but compression and resampling can produce the same period. Exact visible physical lane spacing cannot be recovered. The matched and closer renders use V14's exact physical pitch and show the resulting spacing directly in native-resolution crops.

The median share of the region outside a fixed 65 px proxy radius classified as pink is about 84% during the opening, 65–75% across the main countdown, and 34% during 56–58.16 seconds. The median perimeter lit above threshold is about 78% in the opening, 66–74% through most of the countdown, and 14% late. These are coverage measurements, including opening and colour changes. The reference retains arcs beyond the boundaries until late.

## Options

| View | Fixed scale | Opening inner diameter (% width) | Ball core geometry (% width) | Projected pitch at 1080 px | Trapped frames with ball crop |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference matched | 1.0163 | 46.9% | 0.66% | 1.86 px | 0 / 3316 |
| 15% closer | 1.1687 | 53.9% | 0.76% | 2.14 px | 0 / 3316 |
| 30% closer | 1.3212 | 60.9% | 0.86% | 2.42 px | 4 / 3316 |

The 15% option is the proposed immersive view. The matched view is closest to the opening reference diameter. At 30% the trapped ball starts to crop at 6.767 s and the late composition loses more of the ring field. All choices inherit V14's independently known differences in ring removal, late inner radius and colour, which a fixed camera transform cannot change.

The opening at default 1× reproduced the original raster byte for byte. All simulated events and the final audio reveal sample and visible frame matched the existing V14 sidecar. The three comparisons are bounded stills, not additional MP4 previews.

```bash
python simulations/ring-v14/framing.py .scratch/ring-v14-framing
```
