---
action: musicvideo.edit
screen: musicvideo
synonyms: [change a scene, move a cut, split a scene, join two scenes, change the sound of a scene, put silence on a scene, fit the picture, add a person to the cast]
---
# Change a music video's timeline

Action: `musicvideo.edit`

## What it is for

Change what a scene shows (in any language), who of the cast is in it, its first and last pictures, its sound (the song, another song, a speech or silence), how it takes the frame; move a cut by beats or to a time, split or join scenes, set the cast.

## Steps in the app

1. Open **Music Video** and open a project.
2. Choose a scene on the timeline and change it in the panel, or drag a cut.
3. Choose **Undo** to take a change back.

## Fields

- `project_id`: The project.
- `edits`: The changes, all or none.

## Limits

- Scenes always cover the chosen part of the song with no gap, and are 1 to 10 seconds.
- Only people of the cast can be in a scene.
- A changed scene's clip is out of date until it is made again.

## Needs

- A Music Video project.

## Examples

- Make scene 3 show her dancing on a rooftop.
- Put silence on the last scene.

## Problems

- **Refused: at least 1 second.** A cut cannot leave a scene shorter than a second.
- **Refused: not in the cast.** Add the person to the cast first.
