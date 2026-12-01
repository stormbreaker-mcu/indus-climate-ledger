# "The Day the Sky Caught Fire" — YouTube Short

Produced by the AI Production Studio (`studio/`) from the brief
*"In 1859 a solar storm so vast sets telegraph wires on fire and auroras
blaze over the equator"* — seed `1859`, 6 shots, 9:16 vertical.

- **Reel:** `master_vertical.mp4` — native 1080x1920 H.264 + AAC audio
  (24 fps, 18.46 s incl. 2 s end card, 10 MB, QC PASS). Shot on plates
  rendered at 2x supersampling (2160x3840 internal, Lanczos downsample) and
  finished with grade + grain + vignette.
  - **Sound:** spoken narration (espeak-ng TTS), procedural score
    (drone + riser + crisis hit), cue-sheet SFX per shot — muxed by the
    studio's `master` stage.
  - **On-screen text:** date stamp "SEPTEMBER 1, 1859" burned into shot 1,
    kinetic captions carrying every narration line, end card with CTA.
  - **Motion:** loop plates play ping-pong at an even 12->24 fps cadence
    (no double-speed, no judder, no hard loop point).
- **Thumbnail:** `thumbnail.png` (1080x1920, crisis-peak plate + title type)

## Packaging

**Title (primary):** The Solar Storm That Set the Sky on Fire (1859)

**Title (A/B variants):**
- In 1859, telegraph wires caught fire — from space
- The biggest solar storm ever recorded hit Earth 166 years ago

**Hook (0:00–0:03, on-screen + VO):** "An astronomer stares at the sun —
and it stares back."

**Description:**
On September 1, 1859, Richard Carrington saw a white-hot flare erupt from
the sun. 18 hours later the energy hit Earth: telegraph operators shocked,
offices sparking, auroras blazing over Cuba and Colombia. If the Carrington
Event struck today, transformers would fry and the grid could be down for
months. In 2012 a storm of the same class crossed Earth's orbit — and
missed us by nine days.

**Tags:** #space #history #solarstorm #carrington #aurora #science
#spacefacts #1859 #sun #didyouknow

**Pinned comment (retention loop):** "We missed the 2012 repeat by 9 days.
Where were you?" — drives replies; reply to first 20 within the hour.

**CTA (end card):** "Follow — the 2012 near-miss deserves its own video."

## Voiceover script (as burned into the master)

These lines are narrated by the studio's TTS voice and shown as kinetic
captions at each shot's start (shot start timecodes from the edit):

| TC in | Shot / effect | VO |
| :--- | :--- | :--- |
| 0:00.0 | shot_001 nebula | "September 1st, 1859. An astronomer stares at the sun." |
| 0:03.3 | shot_002 fire | "Richard Carrington sees a white-hot flare explode from its surface." |
| 0:06.8 | shot_003 caustics | "Eighteen hours later, that energy slams into Earth." |
| 0:09.5 | shot_004 tunnel | "Telegraph wires spark. Operators are thrown back." |
| 0:11.6 | shot_005 aurora | "Auroras blaze over Cuba, Hawaii, even Colombia." |
| 0:14.6 | shot_006 fire (1.8x) | "If it struck tonight, the grid would die for months. We missed the next one by nine days." |
| 0:16.5 | end card | "FOLLOW - the 2012 near-miss deserves its own video" |

SFX/music cues are in the studio's `08_sound/cue_sheet.json` (ambience,
impact, music per shot — mix bus 5.1, runtime `00:00:16:11` @ 24 fps).

## Production record

- 50-agent studio, 23 agents assigned, 25 tasks, 38+ artifacts, QC PASS
  (QC now gates on the master file existing, having an audio track, and
  caption coverage)
- Effects by beat: nebula → fire (hero) → caustics → tunnel → aurora →
  fire at 1.8x intensity (crisis peak), with scene art burned in: sun disc
  + corona (flare beat), horizon line (energy wave), telegraph-pole
  silhouettes (aurora beat), radial white burst (crisis peak)
- Every plate finished with grade + film grain + vignette
  (`vfx_forge.video_fx.finish`); luma stats per shot in QC report, no flags
- Full project (screenplay, storyboard, previz, 3D scripts, EDL, grade
  recipes, cue sheet, soundtrack WAV, QC) reproducible with:

```bash
python -m studio.cli run \
  --brief "In 1859 a solar storm so vast sets telegraph wires on fire and auroras blaze over the equator" \
  --shots 6 --seed 1859 --width 1080 --height 1920 --quality good \
  --hook-stamp "SEPTEMBER 1, 1859" \
  --vo-file vo_lines.txt
```

(`vo_lines.txt` = the six VO lines above, one per shot. Omit `--vo-file`
for the studio's generic per-beat narration.)
