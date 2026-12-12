# MU0: a song-driven LTX-2.5 scene on this Mac (ADR-0112)

**Date:** 2026-12-09. **Machine:** the 64 GB Apple-silicon Mac, ComfyUI 0.44.2 from the desktop app (a separate instance on
port 8199, freshly started, nothing else loaded in it). **Status:** measured; **waits for the owner to watch the clips
and say go or no** (ADR-0112, answer 3).

## What was run

One 5 s scene (121 frames at 24 fps, 704x896) from one still and seconds 10 to 15 of a song, four ways. The still is
`first-picture.jpg` (klein 9B, a woman in a burgundy top). The song is `docs/listening/samples/music-ace-song.wav`
(ACE-Step 1.5, pop, female voice, guitar); its singing is loudest in seconds 0 to 20.

The workflow is the app's own `ltx-2.5-i2v.json` (LTX-2.5 22B distilled int8, two passes: 8 steps at half size, the
x2 spatial upscaler, 3 refine steps) with one change: **the song slice is encoded with LTX-2.5's audio VAE and frozen**
(`LTXVAudioVAEEncode` then `LTXVFreezeLatent`), in both passes, instead of the empty audio latent the model fills with
its own sound. This is the recipe of ComfyUI's own image+audio-to-video template for LTX-2.3
(`video_ltx2_3_ia2v`, which uses a zero noise mask). **Every node used is in ComfyUI's core; no custom node and no
HappyLatent code.** `musicvideo-mu0/build_a2v.py` builds and runs each variant; seed 42 throughout.

| Run | What | Took | Memory peak (ComfyUI process) | Clip |
|---|---|---|---|---|
| A | First picture, song slice frozen | **827 s** (models loaded from disk first) | 51 GB | `musicvideo-mu0/a-first-frame.mp4` |
| B | As A, plus audio guidance (`LTXVModalityGuidance`, scale 3) | **1078 s** | 53 GB | `musicvideo-mu0/b-first-frame-audio-guidance-3.mp4` |
| C | First and last picture (`LTXVAddGuide` at the last frame, cropped after each pass), no guidance | **747 s** (models already loaded) | 52 GB | `musicvideo-mu0/c-first-and-last.mp4` |
| D | As A, plus the x2 temporal upscaler before decoding (241 frames, 48 fps) | **1190 s** | 52 GB | `musicvideo-mu0/d-first-frame-48fps.mp4` |

`musicvideo-mu0/side-by-side-a-b-c.mp4` puts A, B and C next to each other (left to right) over the original song
slice: **the one file to watch.** Frame sheets (every 10th frame): `a-frames.jpg`, `b-frames.jpg`, `c-frames.jpg`.
The last picture for C (`last-picture.jpg`) was made from the first with klein 9B Edit (eyes closed, a high note), as
Music Video would make one.

Step times from the log: pass 1 about 11 s per step (8 steps), pass 2 about 40 s per step (3 steps); audio guidance
doubles pass 2 to about 80 s per step (one extra model pass). The rest is the text encoder, the upscale and the tiled
decode.

## What was seen (by me, from frames; the owner judges by watching)

- **She sings.** In every run the mouth opens and closes, breathes and holds notes; the head sways; the face stays the
  same person, a little drift mid-clip (nose and jaw slightly thinner in C).
- **The song drives the mouth.** A and B, same seed, show the same mouth shapes at the same moments (an "o" at frame
  30, closed lips at frame 40) although guidance changes the whole sampling; C, with a different guide, moves
  differently but still opens on the loud bars. Whether lips match the *words* needs watching with sound.
- **Audio guidance (B)** gives more head movement and a slight camera drift; no obvious gain in the mouth from the
  frames. It costs about 30 % more time per scene.
- **First and last (C)** reaches the last picture cleanly (eyes closed, mouth open on the last frame) and the path to it
  looks natural. No extra cost.
- **48 fps (D)** is scene A with in-between frames, smooth. It costs about 6 to 7 minutes more per scene.
- **The same seed gives the same scene** (D's frames match A's), so takes can be remade exactly.
- **The soundtrack stays the song.** The audio out of the model is the frozen slice passed through the audio VAE: the
  same loudness (-12.8 dB both) and a loudness envelope that follows it (correlation 0.72), but not the same waveform.
  Music Video's export should lay the original song under the scenes (ADR-0112 decision 8 already does).
- **No out-of-memory** in five jobs (four scenes and a klein Edit), unlike ADR-0097's MV4; this ComfyUI was freshly
  started and decodes in small tiles (384 px, 32 frames). A peak of 51 to 53 GB means a 64 GB Mac is the floor; a 32
  GB Mac cannot make song-driven scenes locally.

## What a whole song costs on this Mac

A 3-minute song in 5 s scenes is 36 scenes:

| Setting | Per scene | 36 scenes |
|---|---|---|
| First picture (A, C) | 12.5 to 14 min | **about 7.5 to 8.5 hours** |
| With audio guidance 3 (B) | about 18 min | about 11 hours |
| Plus 48 fps (D) | plus 6 to 7 min | plus about 4 hours |

So the screens must estimate honestly, show the cheap preview first, make scenes one at a time with stop and resume,
and let a person remake only the scenes they dislike.

## Answers to the questions in the plan

| Question | Answer |
|---|---|
| Can LTX-2.5 take a song slice through its audio VAE on this Mac? | **Yes**, with core ComfyUI nodes only |
| Does it move and sing in time? | It sings and follows the song's loud and quiet parts; **lip sync on the words: the owner's call from the clips** |
| Time and memory per 5 s scene | 12.5 to 14 min, 51 to 53 GB peak |
| Audio strength 1 vs 3 | 3 costs ~30 % more; no clear gain seen in frames. Recommendation: **off by default**, a choice for a scene that needs it, if the owner sees a gain |
| First and last pictures | **Works**, no extra cost |
| Temporal upscaler | 0.26 GB (downloaded with the owner's yes, to `AI-1TB/wasify-models/latent_upscale_models/`); smooth 48 fps; +6 to 7 min per scene. Recommendation: **a Finish choice, off by default** |
| A 3-minute song | about 8 hours at the default settings |

## Not done in MU0

- Lip sync was not measured by a tool (no mouth tracker); only by frames.
- One song, one voice, one picture, one seed. Not tried: a man's voice, rap, a non-English song, a wide shot, a
  drawing, two people, speech instead of singing.
- Not tried: the scene length limit (HappyLatent allows 20 s), a refine pass after the temporal upscale, a LoRA look.
- The web (MU7) was not looked at.

## Owner's decision

Watch `musicvideo-mu0/side-by-side-a-b-c.mp4` (and D if 48 fps matters), then: **go** (MU1 starts), **go with
changes**, or **no**.
