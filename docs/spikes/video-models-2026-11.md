# Four more video models (2026-11-30)

The owner asked whether the best video models of the day were offered with a key. Five were (Seedance 2.5, Gemini Omni
Flash 1.2, MiniMax H3 Max and Turbo, Grok Imagine Video 1.5 lite); the boards that week were led by Wan 3.0 (Artificial
Analysis) and Kling 3.0 (the Arena blind vote), with HappyHorse 1.0 and Utopai X close. Each provider's request schema
was read: Runware's `schema.json` per model, WaveSpeed's model pages, fal.ai's queue OpenAPI; the prices are list
prices that day, per second at 720p. The same day the owner approved one paid run ("Yes, run it"), below.

## What was added

| Model | Cheapest offer | The other offer | Jobs |
|---|---|---|---|
| Kling 3.0 (Standard) | Runware `klingai:kling-video@3-standard`, $0.084 | WaveSpeed `kwaivgi/kling-v3.0-std/...`, $0.084 | make, animate; 3 to 15 s |
| Wan 3.0 | Runware `alibaba:wan@3.0`, $0.10 | fal.ai `alibaba/wan-3.0/...`, $0.10 | make, animate; 2 to 30 s |
| HappyHorse 1.0 | WaveSpeed `alibaba/happyhorse-1.0/...`, $0.14 | fal.ai `alibaba/happy-horse/...`, $0.14 | make, animate, extend (WaveSpeed); 3 to 15 s |
| LTX-2.5 Fast | fal.ai `lightricks/ltx-2.5/.../fast`, $0.09 | WaveSpeed `wavespeed-ai/ltx-2.5/...`, $0.10 | make, animate; 6 to 20 s |

They come after the first five, so the default video model is unchanged. The app id for LTX is `ltx-2.5-fast`, apart from
the LTX-2.5 this computer runs. On a tie Runware, then WaveSpeed, then fal.ai is picked (ADR-0100 decision 4).

## How the requests differ (`cloud_recipes.py`)

- **Kling 3.0 on Runware:** no `seed` and no `resolution`; to make, a `width` and `height` from its three 720p sizes
  (1280x720, 960x960, 720x1280), left out with a first frame. Its sound switch is `providerSettings.klingai.sound`.
- **Wan 3.0 on Runware:** `resolution` only with a first frame, else a size from its five 720p ones; `settings.audio`
  off (it is on by default), a seed.
- **Kling 3.0 on WaveSpeed:** no resolution field (Standard is 720p) and no seed; `sound` off; three ratios.
- **Wan 3.0 on fal.ai:** the first frame is `start_image_url`; `audio` off; five ratios; a seed.
- **HappyHorse 1.0:** no sound switch on either provider (fal.ai: "synchronized native audio"), so its clips have
  sound. On WaveSpeed, Extend's `duration` is the new part and the answer is the whole clip ("combines the retained
  source clip with the newly generated extension"), as the video product's join expects; it is billed on the new part
  only.
- **LTX-2.5 Fast on fal.ai:** `duration` is 6 to 20 s in steps of 2 (an ask is rounded to the nearest), `fps` 24,
  `generate_audio` off, no seed. On WaveSpeed: 5 to 20 s, always with sound, `seed` -1 for random.

## Not added

- **Utopai X:** no public API; it runs only inside Utopai's own app (PAI). It is MiniMax H3 retrained, which is offered.
- **Kling 3.0 Pro, Turbo and 4K, Wan 3.0 Prime, LTX-2.5 Pro:** 1.3 to 5 times the price of the version added.
- **HappyHorse on Runware** (`alibaba:happyhorse@1.0`, $0.14): offered, but two offers per model are kept (decision 5),
  and Runware's has no extend.

## The real run (2026-11-30)

The owner's keys, read from the app's keychain store, ran through the app's own `OfferRunner` and recipes: a 5 s clip
("A red fox trots through a snowy birch forest"), the same picture animated (a FLUX.3 fox, cropped to 1280x720), and on
HappyHorse with WaveSpeed an Extend of the clip made. About $9.30 for the clips made (the owner approved about $3 more
for the last three fal.ai offers), plus up to $1.26 for three Kling jobs on Runware that ran but were taken for failures
(below).

| Offer | Make | Animate | Extend | What came back |
|---|---|---|---|---|
| Kling 3.0, Runware | 261 s, $0.42 | 84 s, $0.42 | | 1280x720, 24 fps, no sound |
| Kling 3.0, WaveSpeed | 91 s | 106 s | | 1280x720, 24 fps, no sound |
| Wan 3.0, Runware | 299 s, $0.50 | 135 s, $0.50 | | 1280x720, **30 fps**, no sound |
| HappyHorse 1.0, WaveSpeed | 95 s | 105 s | 118 s | 1280x720 (Extend 1262x730, the whole 10 s clip), 24 fps, sound |
| LTX-2.5 Fast, WaveSpeed | 66 s | 30 s | | 1280x704, 24 fps, sound |
| LTX-2.5 Fast, fal.ai | 33 s, $0.54 (6 s) | 49 s | | 1280x720, 24 fps, no sound |
| Wan 3.0, fal.ai | 191 s | 108 s | | 1280x720, **30 fps**, no sound |
| HappyHorse 1.0, fal.ai | 101 s | 108 s | | 1280x720, 24 fps, sound |

Runware's charged cost (`includeCost`) was the list price for each.

- **Runware answers 500 while a task runs.** Kling's first three jobs on Runware all "failed" after 24 to 83 s: its
  `getResponse` answered HTTP 500 with `"status": "processing"` in its rows. The app now looks again until the task is
  done or the time runs out (`RunwareTasks._poll_rows`, tested); the picture run's "now and then" 500s were the same
  thing. Those three jobs had run, so they were most likely charged.
- **Passing refusals on submit.** In the run with all eight offers at once, every fal.ai job was refused within seconds
  ("Error while forwarding the request", "Internal server error"), and Wan's make on Runware answered 500 to the task
  itself. The same requests, sent again minutes later, worked (all three fal.ai offers, Wan on Runware). fal.ai's
  refusal came back each time two or more jobs were sent to it at the same moment, never for one alone. A 5xx at submit is
  not handed to the next offer (ADR-0100 decision 5), so the person sees the provider's words and makes it again.
- **The clips are right:** each animate starts from the picture given, each make follows the words, and HappyHorse's
  Extend answers the clip it was sent with the new part after it, which the video product's join expects. Wan on Runware
  and on fal.ai answers 30 frames a second; the join brings a clip to 24, and a clip that is only made is kept at 30.
- Clips and the log are kept outside the repository (the session's scratchpad), not in My creations.

## Not checked

- fal.ai and WaveSpeed do not say what a job cost, so their prices are the list prices; whether turning sound off
  changes Wan's or LTX's price is not known. HappyHorse's Extend on a one-second clip was not tried.
- The Video screen's Cloud tab with these models in the window (the picture one was walked; `images-cloud`).
