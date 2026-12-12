---
action: musicvideo.make_scenes
screen: musicvideo
synonyms: [make the scenes, make the scenes in the cloud, make the drafts, animate my music video, make the video move, make the clips]
---
# Make a music video's scenes

Action: `musicvideo.make_scenes`

## What it is for

Make each scene's clip: its picture moves and sings to its own slice of the song. Drafts are quick and half size; make them first, then Finish.

## Steps in the app

1. Open **Music Video** and open a project.
2. Choose **Make scenes** and read what it will take: the scenes and the time, and the disk here or the price in the cloud.
3. Choose **Start**; **Stop** keeps what was made and **Go on** makes only what is missing.

## Fields

- `project_id`: The project.
- `setting`: draft, final or smooth.
- `scenes`: Only these scenes.
- `redo`: Make again what is out of date.

## Limits

- On a 64 GB Mac a 5-second scene takes a few minutes as a draft and 12 to 14 minutes final; a 3-minute song is hours of work.
- In the cloud (LTX-2.5 Fast on fal.ai, LTX-2.5 Pro on Runware) a scene takes about 40 to 90 s and costs $0.13 (Fast) or $0.17 (Pro) a second of song; draft, final and smooth are the same there. A scene is 2 to 20 s on Fast, 2 to 10 s on Pro.
- Every clip is a video in Your videos.

## Needs

- The LTX-2.5 video model: set up on this computer on the **Video** screen or with Set up Music Video, or LTX-2.5 Fast or Pro chosen for Video in the model button's Cloud tab. On the web an admin chooses it in Admin › Media.
- Each scene needs its picture first.

## Examples

- Make drafts of every scene.
- Make scene 4 again.

## Problems

- **Refused: make the pictures first.** Choose **Make pictures**.
- **Refused for room on the disk.** Make room, then start again.
