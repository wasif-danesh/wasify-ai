---
action: musicvideo.new
screen: musicvideo
synonyms: [make a music video, start a music video, music video of my song, cut my song into scenes, new music video project]
---
# Start a music video

Action: `musicvideo.new`

## What it is for

Start a project from a song of your Library, or a part of it. The beats and the sung lines are found, then the song is cut into scenes on its downbeats and sections, each up to 5 seconds. Nothing is made yet.

## Steps in the app

1. Open **Music Video** and choose **New**.
2. Choose a song, the shape and, if you like, a style and the part of the song.
3. Wait a moment for the beats: the timeline shows the scenes.

## Fields

- `track_id`: The song.
- `title`: The project's name.
- `shape`: landscape, portrait or square.
- `style`: A look for every picture.
- `start`: Use the song from this second.
- `end`: Up to this second; 0 is its end.
- `cut_speed`: -2 few long scenes ... +2 many short ones.
- `lyrics`: The words, for a song not made here.

## Limits

- A scene is from 1 to 10 seconds; the cut lays them out at up to 5 seconds, what was measured on a 64 GB Mac.
- Without the beat finder the scenes are even.

## Needs

- A song in your Library. Finding the beats needs the song analysis part (Set up Music Video).

## Examples

- Make a music video of Dawn drive.
- Start a portrait music video of the chorus of my song.

## Problems

- *Even scenes, not on the beats.* The song analysis part is not set up; set it up and choose **Find the beats**.
