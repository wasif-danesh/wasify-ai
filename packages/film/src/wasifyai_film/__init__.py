# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""The parts of making a video from shots that Creative Studio (ADR-0090) and Music Video (ADR-0112) share, one owner
each (ADR-0112 decision 13): where the cuts fall on a song (`layout`), the cut and its ffmpeg call (`cut`), what a
shot's still and a person's portraits are asked for (`stills`), the takes of a shot and their estimates (`motion`), and
the quick preview over the song (`preview`). Everything here is pure except `preview.run_ffmpeg`; a product keeps its
own store, routes and jobs."""
