"use client";
// Music Video (ADR-0112): the projects, a new one from a song of the Library, and one project's timeline.
import type { CreationsApi, MusicVideoApi, MvBrief, MvShape } from "@wasifyai/client";
import { Music2, Plus, Trash2 } from "lucide-react";
import { type FormEvent, type ReactNode, useCallback, useEffect, useState } from "react";
import { Badge } from "../components/badge";
import { Button } from "../components/button";
import { ConfirmDialog } from "../components/dialog";
import { EmptyState } from "../components/empty-state";
import { Field } from "../components/field";
import { Input } from "../components/input";
import { Notice } from "../components/notice";
import { Segmented } from "../components/segmented";
import { Select } from "../components/select";
import type { CreativeSong } from "../creative/Creative";
import { actions, panel } from "../styles";
import { PageHeader, TopBarSlot } from "../window-bar";
import { MusicVideoProject, type MvLibraryPicture } from "./MusicVideoProject";

const POLL_LIST_MS = 3000;

export type MusicVideoSpeech = { id: string; title: string; seconds: number };

export type MusicVideoProps = {
  api: MusicVideoApi;
  songs: () => Promise<CreativeSong[]>;
  /** the speeches of the Library, for a scene's own sound */
  speeches?: () => Promise<MusicVideoSpeech[]>;
  /** the Library's cards, for the pictures and clips of each scene */
  creations?: Pick<CreationsApi, "cards">;
  /** the pictures of the Library, for a scene's first or last picture */
  pictures?: () => Promise<MvLibraryPicture[]>;
  /** add a sound file of the person's own to their music, for a scene's own sound */
  addSound?: (file: File) => Promise<{ id: string }>;
  /** the picture model button */
  model?: ReactNode;
  /** a project to open at once, from the Library */
  open?: string | null;
  onMakeSong?: () => void;
  /** Save a copy of a video kept in Your videos */
  saveVideo?: (videoId: string) => Promise<{ name: string; path: string }>;
  /** where the video model is set up */
  onSetUp?: () => void;
};

type View = { at: "list" } | { at: "new" } | { at: "project"; id: string };

export const SHAPES = [
  { value: "landscape", label: "Landscape 16:9" },
  { value: "portrait", label: "Portrait 9:16" },
  { value: "square", label: "Square" },
];

export function seconds(s: number): string {
  const m = Math.floor(s / 60);
  const r = s - m * 60;
  return `${m}:${r.toFixed(1).padStart(4, "0")}`;
}

function runWords(p: MvBrief): string {
  if (p.live && p.run) return p.run.stage || "Working";
  if (p.run?.status === "failed") return "Stopped on a problem";
  return `${p.scenes} scenes`;
}

function NewProject({
  api,
  songs,
  onMakeSong,
  onCancel,
  onMade,
}: {
  api: MusicVideoApi;
  songs: () => Promise<CreativeSong[]>;
  onMakeSong?: () => void;
  onCancel: () => void;
  onMade: (id: string) => void;
}) {
  const [list, setList] = useState<CreativeSong[] | null>(null);
  const [song, setSong] = useState<string>();
  const [title, setTitle] = useState("");
  const [style, setStyle] = useState("");
  const [shape, setShape] = useState<MvShape>("landscape");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    songs()
      .then(setList)
      .catch(() => setList([]));
  }, [songs]);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!song) return;
    setBusy(true);
    setProblem(null);
    try {
      const made = await api.add({
        track_id: song,
        title: title.trim(),
        shape,
        style: style.trim(),
      });
      onMade(made.id);
    } catch (err) {
      setProblem(err instanceof Error ? err.message : "The project could not be made.");
      setBusy(false);
    }
  };
  return (
    <form className={`${panel} gap-4`} onSubmit={submit}>
      <h2 className="m-0 font-semibold text-lg">A new music video</h2>
      {list && list.length === 0 ? (
        <Notice
          title="There are no songs in your Library yet"
          actions={
            onMakeSong ? (
              <Button type="button" variant="outline" onClick={onMakeSong}>
                Make a song
              </Button>
            ) : null
          }
        >
          Make a song on the Music screen or add one of your own, then come back.
        </Notice>
      ) : null}
      <Field label="Song">
        {({ id }) => (
          <Select
            id={id}
            value={song}
            onValueChange={setSong}
            placeholder={list ? "Choose a song" : "Reading your songs…"}
            options={(list ?? []).map((s) => ({
              value: s.id,
              label: s.title || "A song",
              hint: seconds(s.seconds),
            }))}
          />
        )}
      </Field>
      <Field label="Name" optional hint="The song's title when left empty.">
        {({ id }) => (
          <Input id={id} value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
        )}
      </Field>
      <Field
        label="Style"
        optional
        hint="A look for every picture, such as warm film photo, golden hour."
      >
        {({ id }) => (
          <Input id={id} value={style} maxLength={200} onChange={(e) => setStyle(e.target.value)} />
        )}
      </Field>
      <Segmented
        label="Shape"
        value={shape}
        onValueChange={(v) => setShape(v as MvShape)}
        options={SHAPES}
      />
      {problem ? (
        <Notice tone="error" title="Not made">
          {problem}
        </Notice>
      ) : null}
      <div className={actions}>
        <Button type="submit" disabled={!song || busy}>
          {busy ? "Starting…" : "Start"}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
      <p className="m-0 text-muted-foreground text-sm">
        The beats and the words of the song are found, then it is cut into scenes. Nothing is made
        until you ask.
      </p>
    </form>
  );
}

export function MusicVideo({
  api,
  songs,
  speeches,
  creations,
  pictures,
  addSound,
  model,
  open = null,
  onMakeSong,
  saveVideo,
  onSetUp,
}: MusicVideoProps) {
  const [view, setView] = useState<View>(open ? { at: "project", id: open } : { at: "list" });
  const [projects, setProjects] = useState<MvBrief[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [gone, setGone] = useState<MvBrief | null>(null);

  const refresh = useCallback(async () => {
    try {
      setProjects(await api.list());
      setProblem(null);
    } catch (e) {
      setProblem(e instanceof Error ? e.message : "The engine did not answer.");
    }
  }, [api]);

  useEffect(() => {
    if (view.at !== "list") return;
    void refresh();
    const timer = setInterval(() => void refresh(), POLL_LIST_MS);
    return () => clearInterval(timer);
  }, [view.at, refresh]);

  if (view.at === "project") {
    return (
      <TopBarSlot>
        <MusicVideoProject
          api={api}
          id={view.id}
          songs={songs}
          speeches={speeches}
          creations={creations}
          pictures={pictures}
          addSound={addSound}
          model={model}
          saveVideo={saveVideo}
          onSetUp={onSetUp}
          onBack={() => setView({ at: "list" })}
        />
      </TopBarSlot>
    );
  }

  return (
    <TopBarSlot>
      {model ? (
        <PageHeader className="flex h-14 shrink-0 items-center gap-4 border-b px-6 pt-1">
          <div className="flex min-w-0 items-center gap-2 ps-2 text-sm">{model}</div>
        </PageHeader>
      ) : null}
      <div className="mx-auto grid w-full max-w-5xl gap-5 p-[clamp(1rem,3vw,2rem)]">
        {view.at === "list" ? (
          <>
            <header className="flex flex-wrap items-start justify-between gap-3">
              <div className="grid gap-1.5">
                <h1 className="m-0 font-semibold text-xl">Music Video</h1>
                <p className="m-0 text-muted-foreground">
                  A song cut into scenes on its beats. Each scene moves and sings to its own slice
                  of the song: make quick drafts, then finish them sharp and export the video.
                </p>
              </div>
              <Button type="button" onClick={() => setView({ at: "new" })}>
                <Plus aria-hidden /> New music video
              </Button>
            </header>
            {problem ? (
              <Notice tone="error" title="Music Video could not be reached">
                {problem}
              </Notice>
            ) : null}
            {projects && projects.length === 0 ? (
              <EmptyState
                icon={Music2}
                title="No music videos yet"
                text="A music video starts from a song in your Library."
                action={
                  <Button type="button" onClick={() => setView({ at: "new" })}>
                    New music video
                  </Button>
                }
              />
            ) : null}
            <ul className="m-0 grid list-none gap-2 p-0">
              {(projects ?? []).map((p) => (
                <li key={p.id} className={`${panel} flex flex-wrap items-center gap-3`}>
                  <button
                    type="button"
                    className="grid min-w-0 flex-1 cursor-pointer gap-0.5 bg-transparent p-0 text-start"
                    onClick={() => setView({ at: "project", id: p.id })}
                  >
                    <span className="truncate font-semibold">{p.title}</span>
                    <span className="truncate text-muted-foreground text-sm">
                      {p.song?.title ?? "No song"} ·{" "}
                      {SHAPES.find((s) => s.value === p.shape)?.label}
                    </span>
                  </button>
                  <Badge variant={p.live ? "secondary" : "outline"}>{runWords(p)}</Badge>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Delete ${p.title}`}
                    onClick={() => setGone(p)}
                  >
                    <Trash2 aria-hidden />
                  </Button>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <NewProject
            api={api}
            songs={songs}
            onMakeSong={onMakeSong}
            onCancel={() => setView({ at: "list" })}
            onMade={(id) => setView({ at: "project", id })}
          />
        )}
      </div>
      {gone ? (
        <ConfirmDialog
          title={`Delete "${gone.title}"?`}
          message="The project and its preview go. The song, and the pictures and clips made for it, stay in your Library."
          onCancel={() => setGone(null)}
          onConfirm={() => {
            const id = gone.id;
            setGone(null);
            void api.remove(id).then(refresh);
          }}
        />
      ) : null}
    </TopBarSlot>
  );
}
