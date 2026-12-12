---
action: musicvideo.make_pictures
screen: musicvideo
synonyms: [make the pictures, draw the scenes, make a picture for every scene, make the first pictures]
---
# Make a music video's pictures

Action: `musicvideo.make_pictures`

## What it is for

Make the picture every scene starts from, for the scenes that have none. People of the cast with words but no pictures get two portraits first, so every scene shows the same face. Each picture goes into your Library.

## Steps in the app

1. Open **Music Video** and open a project.
2. Choose **Make pictures**.
3. Choose **Stop** at any time: what was made is kept.

## Fields

- `project_id`: The project.
- `scenes`: Only these scenes.
- `redo`: Make again those whose scene changed.

## Limits

- About 35 to 40 seconds a picture on a Mac.
- A scene with a picture of your own chosen is left alone.

## Needs

- A picture model (the **Images** screen).

## Examples

- Make the pictures for my music video.

## Problems

- **Stops after three failures in a row.** Something is wrong with the picture model; what was made is kept.
