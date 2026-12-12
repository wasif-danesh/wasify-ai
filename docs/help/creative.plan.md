---
action: creative.plan
screen: creative
synonyms: [video of a story, story video, narrated story, read my story aloud, shot list, storyboard, plan shots, plan a video, creative studio]
---
# Plan a video of a story

Action: `creative.plan`

## What it is for

Make a video of a **story**: you write the story, a narrator reads it in a saved voice, and words in quotes
are said by the person named in the same sentence, in their own saved voice. The reading is kept in the
Library, its lines become the captions, and the cuts fall where the lines start. Each shot says what is
seen, who is in it, where, how the camera moves and whether it holds, moves or speaks. Only words are made
at this stage, no pictures or clips.

**Speaking.** A shot where someone of the cast speaks is a close up of them speaking, made with lip sync on
their part of the narration.

Music videos of a song are made in **Music Video** (`musicvideo.new`), not here.

## Steps in the app

1. Open **Creative Studio**.
2. Choose **New project**. Write the story, choose the narrator, say what the video is about, and add the
   look, the people and the places. Choose the shape and how fast it cuts.
3. Choose **Plan it**. You can stop at any time and go on later from where it stopped.
4. Read the plan, then change it: see `creative.edit_plan`.

## Fields

- `brief.skill`: `story`.
- `brief.story`: The story's text, at least a few sentences. Separate paragraphs with a blank line.
- `brief.narrator`: The saved voice that reads it (`voice.list`); left out, the model's own voice.
- `brief.track_id`: Filled in when the reading is made; leave it out.
- `brief.idea`: What the video is about.
- `brief.style`: The look, in your own words.
- `brief.cast`: The people, each with a `name`, fixed words for how they look (`look`),
  `photos_only` when they are only ever seen in photographs, and `voice`, a saved voice for what they
  say.
- `brief.places`: The places, in the order the story visits them.
- `brief.shape`: landscape, portrait or square.
- `brief.cut_speed`: From -2 (few long shots) to 2 (many short ones). 0 is the middle.
- `title`: A name for the project.

## Limits

- A story is read one part at a time before it is planned: a story of about 150 words (20 parts, 78 s read
  aloud) was read and planned in about 70 s on an M5 Pro with Qwen3-8B. On the web, a shorter one (8 parts)
  took 30 s.
- The writing is a first draft. Details can drift from shot to shot, and some lines cannot be filmed;
  expect to change some of them. A shot the model could not write gets plain words and a mark, so you
  can see which ones to rewrite.
- A quote is said by the person named in the same sentence, outside the quote. With nobody named, the
  narrator reads it.
- Changing how fast it cuts means planning again.
- Planning draws nothing. Make the stills, the clips and the cut on the Shots and Cut steps.
- A project planned from a song before music videos moved to Music Video still opens, cuts and exports,
  but cannot be planned again here.

## Needs

- A language model, chosen with the model button.
- A speech model, and saved voices for the narrator and the people (Voices).

## Examples

- Make a video of my story about Mira and Tom opening the old house, read by my Narrator voice.
- Plan a vertical video of this short story, with fast cuts.

## Problems

- **The plan stopped when the app closed** It keeps what it had. Open the project and choose **Go on**.
- **Choose a language model first** The plan is written by the model you chose.
- **Write the story, at least a few sentences** A story under about 40 characters is too short to plan.
- **Music videos are made in Music Video now** The project was planned from a song before the move. Start a
  music video of the song in Music Video.
- **It is very slow** Choose a smaller chat model with the model button; 8B is the size it was measured on.
- **Some shots are marked plain** The model's sentence did not pass the checks, so the shot says what the
  part says. Rewrite it, or choose **Try another idea** on that part.
- **A plan is already being made** One plan at a time. Wait for it or stop it.
