// SPDX-License-Identifier: AGPL-3.0-only
// Music Video (ADR-0112): the shared screen on this window's engine. The picture model button is the Images
// screen's; the scenes are made with LTX-2.5, set up on the Video screen.
import { ModelSelect, type ModelSelectHandle, MusicVideo, useChoicesFor } from "@wasifyai/ui";
import { useRef } from "react";
import { creationsApi, voiceApi } from "../api";
import { images } from "../images";
import { musicvideo } from "../musicvideo";
import type { Route } from "../router";
import { videos } from "../videos";

const songs = async () => {
  const tracks = await voiceApi.tracks({ limit: 200 });
  return tracks.map((t) => ({
    id: t.id,
    title: t.title,
    seconds: t.seconds,
    lyrics: t.lyrics,
    url: t.audio_url,
  }));
};

const speeches = async () =>
  (await voiceApi.speeches(200)).map((s) => ({
    id: s.id,
    title: s.text.slice(0, 80),
    seconds: s.seconds,
  }));

const pictures = async () =>
  (await images.list({ limit: 60 })).images.map((i) => ({
    id: i.id,
    url: i.thumb_url,
    title: i.prompt,
  }));

const addSound = async (file: File) => ({ id: (await creationsApi.addRecording(file)).id });

export function MusicVideoPage({ go }: { go: (r: Route) => void }) {
  const imageChoices = useChoicesFor("images");
  const imagePicker = useRef<ModelSelectHandle>(null);
  return (
    <MusicVideo
      api={musicvideo}
      songs={songs}
      speeches={speeches}
      creations={creationsApi}
      pictures={pictures}
      addSound={addSound}
      model={<ModelSelect group="images" api={imageChoices} handleRef={imagePicker} />}
      saveVideo={(id) => videos.exportCopy(id)}
      onMakeSong={() => go("music")}
      onSetUp={() => go("video")}
    />
  );
}
