"use client";

import { videoDownload, webCreations, webImages, webMusicVideo, webVoice } from "@/lib/library";
import { ModelSelect, MusicVideo, useChoicesFor } from "@wasifyai/ui";
import { useRouter } from "next/navigation";

const songs = async () =>
  (await webVoice.tracks({ limit: 200 })).map((t) => ({
    id: t.id,
    title: t.title,
    seconds: t.seconds,
    lyrics: t.lyrics,
    url: t.audio_url,
  }));

const speeches = async () =>
  (await webVoice.speeches(200)).map((s) => ({
    id: s.id,
    title: s.text.slice(0, 80),
    seconds: s.seconds,
  }));

const pictures = async () =>
  (await webImages.list({ limit: 60 })).images.map((i) => ({
    id: i.id,
    url: i.thumb_url,
    title: i.prompt,
  }));

const addSound = async (file: File) => ({ id: (await webCreations.addRecording(file)).id });

/** The finished video, through the browser's own download (the desktop saves it with its Save As box). */
async function saveVideo(videoId: string) {
  const link = document.createElement("a");
  link.href = videoDownload({ videoId });
  link.download = "";
  link.click();
  return { name: `${videoId}.mp4`, path: "your browser's downloads" };
}

/** Music Video (ADR-0112, MU7): the shared screen (also the desktop's), talking to the BFF. Pictures are made by the
 * image product; each scene on the cloud LTX-2.5 the admin chose for Video. */
export function MusicVideoScreen({ open = null }: { open?: string | null }) {
  const router = useRouter();
  const imageChoices = useChoicesFor("images");
  return (
    <div data-workspace className="flex h-[calc(100dvh-3rem)] min-h-[32rem] flex-col">
      <MusicVideo
        api={webMusicVideo}
        open={open}
        songs={songs}
        speeches={speeches}
        creations={webCreations}
        pictures={pictures}
        addSound={addSound}
        model={imageChoices ? <ModelSelect group="images" api={imageChoices} /> : undefined}
        saveVideo={saveVideo}
        onMakeSong={() => router.push("/voice/music")}
        onSetUp={() => router.push("/video")}
      />
    </div>
  );
}
