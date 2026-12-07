# Eight more picture models (2026-11-30)

The owner asked whether the top picture models of the day were offered with a key; five were. Each provider's own
model pages and request schemas were read (fal.ai's queue OpenAPI and `llms.txt`, WaveSpeed's `request_schema` on the
model page, Runware's model docs); the prices are list prices that day. The same day the owner approved one paid run
per offer ("Yes, run it"), below.

## What was added

| Model | Cheapest offer (1K) | The other offer | Jobs |
|---|---|---|---|
| GPT Image 2.6 Sunburst | WaveSpeed `openai/gpt-image-2.6-sunburst/text-to-image`, $0.06 at high | fal.ai `openai/gpt-image-2.6/sunburst/text-to-image`, by tokens (about $0.07, an estimate) | make, change, combine, paint over |
| GPT Image 2.6 Flare | WaveSpeed `openai/gpt-image-2.6-flare/text-to-image`, $0.06 at high | fal.ai `openai/gpt-image-2.6/flare/text-to-image`, by tokens (about $0.07, an estimate) | make, change, combine, paint over |
| Nano Banana Pro | Runware `google:4@2`, $0.138 | WaveSpeed `google/nano-banana-pro/text-to-image`, $0.14 | make, change, combine (14) |
| FLUX.3 | Runware `bfl:flux@3-image`, $0.048 | fal.ai `blackforestlabs/flux-3/text-to-image`, $0.048 | make, change, combine (10) |
| MAI-Image-2.7 | fal.ai `microsoft/mai-image-2.7/text-to-image`, about $0.035 by tokens | WaveSpeed, $0.07 | make, change, combine (5) |
| MAI-Image-2.7 Flash | fal.ai `microsoft/mai-image-2.7/flash/text-to-image`, about $0.010 by tokens | WaveSpeed, $0.025 | make, change, combine (5) |
| Qwen-Image 2.1 | Runware `alibaba:qwen-image@2.1-turbo`, $0.0141 | fal.ai `alibaba/qwen-image-2.1/text-to-image`, $0.02 | make, change, combine (10) |
| Ideogram 4.6 | Runware `ideogram:4.6@0`, $0.06 (paint over: `ideogram:4.6@precise-edit`) | fal.ai `ideogram/v4.6`, $0.06 | make, change, combine, paint over |

GPT Image is sent at high quality, as 2.5 is (WaveSpeed's own default for 2.6 is medium, $0.05).

## How the requests differ (from the schemas)

- **GPT Image 2.6:** 2.5's fields. Its mask on fal.ai is white where it changes and black where it stays (2.5's is
  clear where it changes), so ours goes as it is; WaveSpeed takes either. It takes no seed.
- **FLUX.3 on fal.ai:** `aspect_ratio` and `resolution` ("1k"), not `image_size`; no seed; JPEG unless `output_format`
  is "png". Up to 10 pictures to change or combine.
- **MAI-Image-2.7 and Flash:** on fal.ai `image_size` with at least 768 a side and up to 5 `image_urls`, no seed; on
  WaveSpeed `aspect_ratio` and `resolution` to make, and only `prompt` and `images` (up to 5) to change, with no
  format or seed field.
- **Qwen-Image 2.1 on fal.ai:** `image_size` in multiples of 32, a seed, up to 10 `image_urls`; no mask.
- **Ideogram 4.6 on fal.ai:** `image_size` in multiples of 32 and `quality`; no `output_format`. Its edit takes one
  `image_url`, up to 4 `reference_image_urls` (3 with a mask) and a `mask_url` black where it changes.
- **Runware:** the same `imageInference` task as the other Runware models (references for change and combine, seed
  image and mask to paint over), with two differences the real run found: FLUX.3 refuses a `seed` ("not recognized or
  supported"), and Ideogram's `precise-edit` refuses `width` (it keeps the picture's own size), so neither is sent.

## Not added

- **Nano Banana 2:** Nano Banana 2.1 is already offered. **GPT Image 2.5 Flare:** 2.6 Flare is newer. **FLUX.2 pro,
  flex, dev:** FLUX.3 is newer at about the same price.
- **Recraft V4.1:** makes pictures only (no change or combine on any of the three); its strength is design and vectors.
- **Midjourney:** none of the three sells it (Runware lists no provider; WaveSpeed's pages answer 404; fal.ai never
  had it).

## The real run (2026-11-30)

The owner's Runware, WaveSpeed and fal.ai keys, read from the app's keychain store, ran through the app's own
`OfferRunner` and recipes, one offer at a time: a 1024x1024 picture ("A red fox in a snowy birch forest at dawn"), a
change of it ("Make it night with a full moon and stars") and, on the six offers that paint over, a cabin in a
centred square a third of each side. About $2.40 in all (list prices; Runware's `includeCost` agreed with its list
price on every job, $0.1391 against $0.138 for one Nano Banana Pro change).

- **All 16 offers make and change a picture at 1024x1024, and all six paint over** once the two Runware fields above
  were dropped. Times: 13 to 75 s to make, 19 to 62 s to change, 21 to 184 s to paint over (GPT 2.6 Flare on WaveSpeed).
- **The mask conventions are right:** the cabin lands in the painted square on all six. Outside it the picture is
  unchanged to the pixel on WaveSpeed (GPT 2.6), on Ideogram on fal.ai and on Runware; GPT 2.6 on fal.ai redraws the
  whole picture slightly (a mean change of 9 to 13 out of 255 outside the square), as GPT Image does.
- **Runware answered 500 now and then:** Nano Banana Pro, Qwen-Image 2.1, FLUX.3 and Ideogram each failed once with a
  bare 500 and passed on the next try. The video run the same day showed why: Runware answers a look at a task still
  under way (`getResponse`) with HTTP 500 and `"status": "processing"` in its rows, and the app took that as a failure.
  It now looks again until the task is done or the time runs out (`RunwareTasks._poll_rows`); an error Runware names,
  or a 4xx, still ends the job. Those jobs had run, so they were most likely charged.
- **How well a change follows the words is the model's:** Qwen-Image 2.1 (both providers) and Nano Banana Pro on
  Runware kept the picture and tinted it blue instead of making it night; the others made it night.
- Pictures and the log are kept outside the repository (the session's scratchpad), not in My creations.

## Not checked

- Only one reference picture was sent, so the reference counts (Runware: Ideogram 4, Qwen 10, Nano Banana Pro 14,
  FLUX.3 10) are from the docs, not seen. Combine (two pictures) was not run.
- fal.ai and WaveSpeed do not say what a job cost, so their token-billed prices (GPT Image 2.6 about $0.07 on fal.ai,
  MAI-Image-2.7) are still the list estimates; the providers' billing pages would show them.
- The Tauri window itself: the Images Cloud tab was walked in the window served by Vite on its own engine (this
  branch, a throwaway data folder reading the same keychain keys; `ui-audit.sh light images-cloud`), where all 13
  models are listed with their cheapest provider (`docs/ui-audit/desktop/images-cloud*.png`). The owner's own window
  runs from the main checkout and does not have them until this branch is merged.
