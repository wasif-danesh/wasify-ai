---
action: video.animate_audio
screen: musicvideo
synonyms: [make a picture sing to a song, move a picture to music, a scene from a slice of a song, lip sync a picture to a song with motion]
---
# Make a scene move to its sound

Action: `video.animate_audio`

## What it is for

Make a picture move, and sing or speak, to a slice of a sound: part of a song or a speech of your Library, or silence. The lips and the motion follow the real sound. Music Video makes every scene with it; each clip goes into Your videos.

## Steps in the app

1. Open **Music Video** and open a project.
2. Choose **Make scenes** (drafts first) or **Finish** for the sharp ones.
3. Each scene is made from its own picture and its own stretch of the song.

## Fields

- `image_id`: The picture the scene starts from.
- `prompt`: What it shows and how it moves.
- `sound_kind`: `track`, `speech` or `silence`.
- `sound_id`: The song or speech.
- `start`: Where in the sound the scene begins.
- `seconds`: From 1 to 10.
- `last_picture_id`: A picture to end on.
- `setting`: `draft` (quick, half size), `final` (sharp) or `smooth` (also 48 frames a second).
- `seed`: The same seed makes the same scene; Finish uses it.

## Limits

- On a 64 GB Mac a 5-second scene takes a few minutes as a draft and 12 to 14 minutes final; a 3-minute song is hours of work.
- The clip's own sound is not used in the finished video: the original song is laid under it.

## Needs

- The LTX-2.5 video model, set up on the **Video** screen or with Set up Music Video.

## Examples

- Make this picture sing the first five seconds of my song.

## Problems

- *"No model here can make a picture move to a sound."* Set up the LTX-2.5 video model.
- *"A scene is from 1 to 10 seconds long."* Choose a shorter or longer stretch.
