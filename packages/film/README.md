# wasifyai-film

The shared parts of making a video from shots (ADR-0112 decision 13), used by Creative Studio (`products/wasifyai-creative`)
and Music Video (`products/wasifyai-musicvideo`, from stage MU2).

- `layout.py` works out where the cuts fall from the song's beats, or from a story's lines.
- `cut.py` is the Cut document, its edits, the captions file and the ffmpeg call that makes the video.
- `stills.py` is what a shot's still and a person's portraits are asked for (the cast, their look, the fixed words).
- `motion.py` is the takes of a shot: clips and sung clips, which are up to date, and what making them will take.
- `preview.py` is the quick preview over the song and the one ffmpeg runner both products use.

Everything is pure except `preview.run_ffmpeg`. The products keep their own stores, routes, jobs and screens; the
tests of these modules are still in `products/wasifyai-creative/tests` (`test_cut.py`, `test_motion.py`, `test_story.py`).
