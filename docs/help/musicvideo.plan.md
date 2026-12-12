---
action: musicvideo.plan
screen: musicvideo
synonyms: [plan it for me, plan my music video, write the scenes, fill in the scenes, what should each scene show, make a plan from my idea]
---
# Plan a music video for me

Action: `musicvideo.plan`

## What it is for

From one sentence, in any language, your chosen chat model writes what every scene shows, who of the cast is in
it and its camera. It follows the song's sections and words: the singer's close ups fall where a line is sung. The
scenes keep their times, sounds and pictures. Nothing is made.

## Steps in the app

1. Open **Music Video**, open a project whose song is cut into scenes.
2. Write your idea under **Plan it for me** and, if you like, the places, then choose **Plan it**.
3. Read the scenes; change any of them, or choose **Undo** to take the whole plan back.

## Fields

- `project_id`: The project.
- `idea`: What the video is about.
- `places`: Where it happens, in order; the model suggests some when left out.
- `cast`: The people the idea is about, each with a name and how they look. Only the cast can be in a scene, so give them when the project has no cast yet; one Undo takes them back with the plan.

## Limits

- About a minute with an 8B chat model, longer with a larger one.
- The model writes one plain sentence a scene; a sentence that does not pass the checks becomes the part's idea, for you to rewrite.
- It writes what each scene shows; it does not change the cuts.
- With no cast, it finds the people of the idea first and makes them the cast.
- The time of day or light the idea names ("at sunset", "on a rainy night") is kept in every scene.

## Needs

- A chat model (the model button on Home, or your own key).

## Examples

- Plan my music video: a woman drives home along the coast at dawn.
- Plan it for me: dancers on a rooftop at night, then the sunrise.

## Problems

- *Refused: choose a chat model first.* Choose one with the model button on Home.
- *Refused: cut the song into scenes first.* Choose **Cut on the beats**.
