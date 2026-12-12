"use client";
// One Music Video project (ADR-0112): the song, the timeline of scenes with the beats under it, the chosen scene's
// panel (what it shows, who is in it, its pictures, its sound, how it takes the frame, its takes), and the bar that
// makes pictures and scenes, finishes them, joins the preview and exports the video. Nothing is made without a click,
// and before scenes are made the panel says how many, how long and how much disk.
import {
  type CreationsApi,
  type MusicVideoApi,
  type MvAnchor,
  type MvEdit,
  type MvEstimate,
  type MvFit,
  type MvPerson,
  type MvProject,
  type MvScene,
  type MvSetting,
  type MvShape,
  type MvSoundKind,
  type MvTake,
  gigabytes,
} from "@wasifyai/client";
import { ArrowLeft, Redo2, Scissors, Undo2 } from "lucide-react";
import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Badge } from "../components/badge";
import { Button } from "../components/button";
import { Checkbox } from "../components/checkbox";
import { Modal } from "../components/dialog";
import { Field } from "../components/field";
import { Input } from "../components/input";
import { Notice } from "../components/notice";
import { Bar } from "../components/progress-bar";
import { Segmented } from "../components/segmented";
import { Select } from "../components/select";
import { Slider } from "../components/slider";
import { Textarea } from "../components/textarea";
import type { CreativeSong } from "../creative/Creative";
import { minutes } from "../creative/MotionPanel";
import { actions, hint, panel } from "../styles";
import { type MusicVideoSpeech, SHAPES, seconds } from "./MusicVideo";

const POLL_MS = 1500;
const SETTINGS = [
  { value: "draft", label: "Draft (quick, half size)" },
  { value: "final", label: "Final (sharp)" },
  { value: "smooth", label: "Smooth (sharp, 48 fps)" },
];
const SOUNDS = [
  { value: "song", label: "The song" },
  { value: "track", label: "Another song" },
  { value: "speech", label: "A speech" },
  { value: "silence", label: "Silence" },
];
const CAMERAS = [
  { value: "", label: "Any" },
  { value: "close", label: "Close" },
  { value: "medium", label: "Medium" },
  { value: "wide", label: "Wide" },
];
const ANCHORS = [
  { value: "center", label: "Middle" },
  { value: "top", label: "Top" },
  { value: "bottom", label: "Bottom" },
  { value: "left", label: "Left" },
  { value: "right", label: "Right" },
];
const RUN_WORDS: Record<string, string> = {
  analyse: "Finding the beats",
  plan: "Writing the plan",
  pictures: "Pictures",
  scenes: "Scenes",
  finish: "Finishing",
  preview: "Preview",
  export: "The video",
};

type Links = {
  images: Record<string, string>;
  videos: Record<string, { url: string; poster: string | null }>;
};

/** The links of the pictures and clips a project uses, from the Library's cards. */
function useLinks(
  creations: Pick<CreationsApi, "cards"> | undefined,
  project: MvProject | null,
): Links {
  const [links, setLinks] = useState<Links>({ images: {}, videos: {} });
  const key = useMemo(() => {
    if (!project) return "";
    const images = new Set<string>();
    const videos = new Set<string>();
    for (const s of Object.values(project.view.scenes)) {
      for (const t of s.takes) (t.kind === "picture" ? images : videos).add(t.item_id);
      if (s.picture) images.add(s.picture);
      if (s.last_picture) images.add(s.last_picture);
    }
    for (const p of project.doc.cast) for (const id of p.pictures) images.add(id);
    return JSON.stringify([[...images].sort(), [...videos].sort()]);
  }, [project]);
  useEffect(() => {
    if (!creations || !key) return;
    const [images, videos] = JSON.parse(key) as [string[], string[]];
    if (!images.length && !videos.length) return;
    let live = true;
    const parts: Promise<unknown>[] = [];
    const found: Links = { images: {}, videos: {} };
    for (let i = 0; i < Math.max(images.length, videos.length); i += 50) {
      parts.push(
        creations
          .cards({ image: images.slice(i, i + 50), video: videos.slice(i, i + 50) })
          .then((f) => {
            for (const im of f.images?.images ?? []) found.images[im.id] = im.thumb_url;
            for (const v of f.videos?.videos ?? [])
              if (v.video_url) found.videos[v.id] = { url: v.video_url, poster: v.poster_url };
          }),
      );
    }
    Promise.all(parts)
      .then(() => live && setLinks(found))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [creations, key]);
  return links;
}

function settingWord(t: MvTake | null): string {
  if (!t) return "";
  return t.setting === "draft" ? "Draft" : t.setting === "final" ? "Final" : "Smooth";
}

/** The timeline: each scene a block as long as its time, its picture in it, the places good for a cut under it. */
function Timeline({
  project,
  links,
  selected,
  onSelect,
}: {
  project: MvProject;
  links: Links;
  selected: string | null;
  onSelect: (id: string) => void;
}) {
  const [a, b] = project.span;
  const length = Math.max(b - a, 0.001);
  const at = (t: number) => `${((t - a) / length) * 100}%`;
  return (
    <div className="grid gap-1">
      <ol
        className="relative m-0 flex h-24 list-none overflow-hidden rounded-md border p-0"
        aria-label="Scenes"
      >
        {project.doc.scenes.map((s, n) => {
          const state = project.view.scenes[s.id];
          const picture = state?.picture ? links.images[state.picture] : undefined;
          const clip = state?.clip ?? null;
          return (
            <li
              key={s.id}
              style={{ width: `${((s.end - s.start) / length) * 100}%` }}
              className="min-w-0"
            >
              <button
                type="button"
                aria-pressed={selected === s.id}
                aria-label={`Scene ${n + 1}, ${seconds(s.start)} to ${seconds(s.end)}`}
                onClick={() => onSelect(s.id)}
                className={`relative h-full w-full cursor-pointer overflow-hidden border-e bg-muted bg-center bg-cover p-1 text-start ${
                  selected === s.id ? "outline outline-2 outline-primary -outline-offset-2" : ""
                }`}
                style={picture ? { backgroundImage: `url(${picture})` } : undefined}
              >
                <span className="rounded bg-background/80 px-1 font-semibold text-xs">{n + 1}</span>
                {clip ? (
                  <span
                    className={`absolute end-1 bottom-1 rounded px-1 text-[0.65rem] ${
                      clip.out_of_date ? "bg-amber-200 text-amber-950" : "bg-background/80"
                    }`}
                  >
                    {clip.out_of_date ? "Changed" : settingWord(clip)}
                  </span>
                ) : null}
                {s.sound.kind !== "song" ? (
                  <span className="absolute start-1 bottom-1 rounded bg-background/80 px-1 text-[0.65rem]">
                    {SOUNDS.find((x) => x.value === s.sound.kind)?.label}
                  </span>
                ) : null}
              </button>
            </li>
          );
        })}
      </ol>
      <div className="relative h-3" aria-hidden>
        {project.scores
          .filter((x) => x.t >= a && x.t <= b && x.score >= 0.3)
          .map((x) => (
            <span
              key={x.t}
              className="absolute top-0 w-px bg-primary"
              style={{
                left: at(x.t),
                height: `${Math.round(x.score * 12)}px`,
                opacity: 0.3 + x.score * 0.7,
              }}
            />
          ))}
      </div>
      <p className={`${hint} m-0`}>
        The marks under the scenes are the good places for a cut: downbeats, new sections and new
        lines are taller.
      </p>
    </div>
  );
}

function Takes({
  takes,
  kind,
  links,
  onChoose,
}: {
  takes: MvTake[];
  kind: "picture" | "clip";
  links: Links;
  onChoose: (id: string) => void;
}) {
  const mine = takes.filter((t) => t.kind === kind);
  if (!mine.length) return null;
  return (
    <ul
      className="m-0 flex list-none flex-wrap gap-2 p-0"
      aria-label={kind === "picture" ? "Pictures" : "Clips"}
    >
      {mine.map((t, n) => (
        <li key={t.id} className="grid gap-1">
          {kind === "picture" ? (
            <button
              type="button"
              aria-pressed={t.chosen}
              aria-label={`Picture ${n + 1}${t.chosen ? ", used" : ""}`}
              onClick={() => onChoose(t.id)}
              className={`h-16 w-24 cursor-pointer rounded border bg-muted bg-center bg-cover ${t.chosen ? "outline outline-2 outline-primary" : ""}`}
              style={
                links.images[t.item_id]
                  ? { backgroundImage: `url(${links.images[t.item_id]})` }
                  : undefined
              }
            />
          ) : (
            <>
              {/* biome-ignore lint/a11y/useMediaCaption: the scene's own sound, no words to caption */}
              <video
                className={`h-24 w-40 rounded border bg-black ${t.chosen ? "outline outline-2 outline-primary" : ""}`}
                src={links.videos[t.item_id]?.url}
                poster={links.videos[t.item_id]?.poster ?? undefined}
                controls
                preload="none"
              />
              <Button
                type="button"
                size="xs"
                variant={t.chosen ? "secondary" : "outline"}
                disabled={t.chosen}
                onClick={() => onChoose(t.id)}
              >
                {t.chosen ? "Used" : "Use this"} · {settingWord(t)}
              </Button>
            </>
          )}
          {t.out_of_date ? <span className={hint}>Made before a change</span> : null}
        </li>
      ))}
    </ul>
  );
}

export type MvLibraryPicture = { id: string; url: string; title: string };

/** A picture of the person's Library, chosen in a window of thumbnails. */
function PickPicture({
  label,
  pictures,
  onPick,
}: {
  label: string;
  pictures: () => Promise<MvLibraryPicture[]>;
  onPick: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [list, setList] = useState<MvLibraryPicture[] | null>(null);
  useEffect(() => {
    if (!open) return;
    let live = true;
    pictures()
      .then((found) => live && setList(found))
      .catch(() => live && setList([]));
    return () => {
      live = false;
    };
  }, [open, pictures]);
  return (
    <>
      <Button type="button" size="sm" variant="outline" onClick={() => setOpen(true)}>
        {label}
      </Button>
      {open ? (
        <Modal label={label} onClose={() => setOpen(false)}>
          <h2 className="m-0 mb-3 font-semibold text-lg">{label}</h2>
          {list === null ? (
            <p className="m-0 text-muted-foreground">Reading your pictures…</p>
          ) : null}
          {list?.length === 0 ? (
            <p className="m-0 text-muted-foreground">There are no pictures in your Library yet.</p>
          ) : null}
          <ul className="m-0 grid max-h-[60vh] list-none grid-cols-4 gap-2 overflow-auto p-0">
            {(list ?? []).map((pic) => (
              <li key={pic.id}>
                <button
                  type="button"
                  aria-label={pic.title || "A picture"}
                  className="aspect-video w-full cursor-pointer rounded border bg-muted bg-center bg-cover"
                  style={{ backgroundImage: `url(${pic.url})` }}
                  onClick={() => {
                    setOpen(false);
                    onPick(pic.id);
                  }}
                />
              </li>
            ))}
          </ul>
        </Modal>
      ) : null}
    </>
  );
}

/** The chosen scene: everything a person can change about it. Text is saved when the field is left. */
function ScenePanel({
  api,
  project,
  scene,
  number,
  links,
  songs,
  speeches,
  pictures,
  addSound,
  busy,
  edit,
  act,
}: {
  api: MusicVideoApi;
  project: MvProject;
  scene: MvScene;
  number: number;
  links: Links;
  songs: CreativeSong[];
  speeches: MusicVideoSpeech[];
  pictures?: () => Promise<MvLibraryPicture[]>;
  addSound?: (file: File) => Promise<{ id: string }>;
  busy: boolean;
  edit: (edits: MvEdit[], note?: string) => Promise<void>;
  act: (work: () => Promise<MvProject>) => Promise<void>;
}) {
  const [shows, setShows] = useState(scene.shows);
  useEffect(() => setShows(scene.shows), [scene.shows]);
  const state = project.view.scenes[scene.id];
  const id = project.id;
  const last = project.doc.scenes.length === number;
  const set = (change: Partial<MvScene>, note: string) =>
    edit([{ op: "set_scene", scene: scene.id, ...change }], note);
  const soundChoices =
    scene.sound.kind === "track" ? songs : scene.sound.kind === "speech" ? speeches : [];
  return (
    <section className={`${panel} gap-4`} aria-label={`Scene ${number}`}>
      <header className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="m-0 font-semibold text-lg">
          Scene {number}{" "}
          <span className="font-normal text-muted-foreground text-sm">
            {seconds(scene.start)} to {seconds(scene.end)} · {(scene.end - scene.start).toFixed(1)}{" "}
            s
          </span>
        </h2>
        <div className={actions}>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={number === 1}
            onClick={() =>
              edit(
                [{ op: "move_cut", scene: project.doc.scenes[number - 2]?.id ?? "", by: -1 }],
                "Moved a cut",
              )
            }
          >
            Start a beat earlier
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={last}
            onClick={() => edit([{ op: "move_cut", scene: scene.id, by: 1 }], "Moved a cut")}
          >
            End a beat later
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={last}
            onClick={() => edit([{ op: "move_cut", scene: scene.id, by: -1 }], "Moved a cut")}
          >
            End a beat sooner
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => edit([{ op: "split", scene: scene.id }], "Split a scene")}
          >
            <Scissors aria-hidden /> Split
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={last}
            onClick={() => edit([{ op: "merge", scene: scene.id }], "Joined two scenes")}
          >
            Join with the next
          </Button>
        </div>
      </header>
      <Field
        label="What it shows"
        hint="In any language: who does what, where, and how the camera moves."
      >
        {({ id: fid }) => (
          <Textarea
            id={fid}
            value={shows}
            maxLength={480}
            rows={3}
            onChange={(e) => setShows(e.target.value)}
            onBlur={() =>
              shows !== scene.shows && void set({ shows }, "Changed what a scene shows")
            }
          />
        )}
      </Field>
      <div className="flex flex-wrap gap-6">
        {project.doc.cast.length ? (
          <fieldset className="m-0 grid gap-1 border-0 p-0">
            <legend className="mb-1 font-semibold text-sm">Who is in it</legend>
            {project.doc.cast.map((p) => (
              <Checkbox
                key={p.name}
                label={p.name}
                checked={scene.who.includes(p.name)}
                onCheckedChange={(on) =>
                  void set(
                    { who: on ? [...scene.who, p.name] : scene.who.filter((w) => w !== p.name) },
                    "Changed who is in a scene",
                  )
                }
              />
            ))}
          </fieldset>
        ) : null}
        <Field label="Camera">
          {({ id: fid }) => (
            <Select
              id={fid}
              value={scene.camera}
              onValueChange={(v) =>
                void set({ camera: v as MvScene["camera"] }, "Changed the camera")
              }
              options={CAMERAS}
            />
          )}
        </Field>
      </div>

      <div className="grid gap-2">
        <h3 className="m-0 font-semibold text-base">First picture</h3>
        {state?.picture && !state.takes.some((t) => t.kind === "picture") ? (
          <div
            className="h-16 w-24 rounded border bg-center bg-cover"
            style={
              links.images[state.picture]
                ? { backgroundImage: `url(${links.images[state.picture]})` }
                : undefined
            }
            role="img"
            aria-label="The scene's picture"
          />
        ) : null}
        <Takes
          takes={state?.takes ?? []}
          kind="picture"
          links={links}
          onChoose={(t) => void act(() => api.choose(id, t))}
        />
        <div className={actions}>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={busy}
            onClick={() => void act(() => api.makePictures(id, [scene.id]))}
          >
            {state?.takes.some((t) => t.kind === "picture")
              ? "Make another picture"
              : "Make the picture"}
          </Button>
          {pictures ? (
            <PickPicture
              label="Use a picture of your Library"
              pictures={pictures}
              onPick={(pic) => void set({ picture: pic }, "Chose a scene's picture")}
            />
          ) : null}
          {scene.picture ? (
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={() => void set({ picture: null }, "Went back to the made picture")}
            >
              Use the made pictures
            </Button>
          ) : null}
        </div>
      </div>

      <div className="grid gap-2">
        <h3 className="m-0 font-semibold text-base">Last picture</h3>
        <Checkbox
          label="End on the next scene's picture, so the two join"
          checked={scene.ends_on_next}
          disabled={last}
          onCheckedChange={(on) => void set({ ends_on_next: on }, "Changed how a scene ends")}
        />
        {state?.last_picture && links.images[state.last_picture] ? (
          <div
            className="h-16 w-24 rounded border bg-center bg-cover"
            style={{ backgroundImage: `url(${links.images[state.last_picture]})` }}
            role="img"
            aria-label="The picture it ends on"
          />
        ) : null}
        {pictures && !scene.ends_on_next ? (
          <PickPicture
            label="End on a picture of your Library"
            pictures={pictures}
            onPick={(pic) => void set({ last_picture: pic }, "Chose a last picture")}
          />
        ) : null}
        {scene.last_picture ? (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={() => void set({ last_picture: null }, "Took off a last picture")}
          >
            Take off the last picture
          </Button>
        ) : null}
      </div>

      <div className="grid gap-2">
        <h3 className="m-0 font-semibold text-base">Sound</h3>
        <Segmented
          label="What the scene moves to"
          value={scene.sound.kind}
          onValueChange={(v) =>
            void set(
              {
                sound: {
                  ...scene.sound,
                  kind: v as MvSoundKind,
                  id: v === scene.sound.kind ? scene.sound.id : null,
                  start: 0,
                },
              },
              "Changed a scene's sound",
            )
          }
          options={SOUNDS}
        />
        {scene.sound.kind === "track" && addSound ? (
          <label className="w-fit text-sm">
            <span className="me-2">Or add a sound file of your own:</span>
            <input
              type="file"
              accept="audio/*"
              disabled={busy}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                void addSound(file).then((added) =>
                  set({ sound: { ...scene.sound, id: added.id, start: 0 } }, "Added a sound file"),
                );
              }}
            />
          </label>
        ) : null}
        {scene.sound.kind === "track" || scene.sound.kind === "speech" ? (
          <div className="flex flex-wrap items-end gap-4">
            <Field label={scene.sound.kind === "track" ? "Song" : "Speech"}>
              {({ id: fid }) => (
                <Select
                  id={fid}
                  value={scene.sound.id ?? undefined}
                  onValueChange={(v) =>
                    void set({ sound: { ...scene.sound, id: v } }, "Chose a scene's sound")
                  }
                  options={soundChoices.map((s) => ({ value: s.id, label: s.title || "Untitled" }))}
                />
              )}
            </Field>
            <Field label="From second">
              {({ id: fid }) => (
                <Input
                  id={fid}
                  type="number"
                  min={0}
                  step={0.5}
                  className="w-24"
                  defaultValue={scene.sound.start}
                  onBlur={(e) => {
                    const v = Math.max(0, Number(e.target.value) || 0);
                    if (v !== scene.sound.start)
                      void set({ sound: { ...scene.sound, start: v } }, "Moved a scene's sound");
                  }}
                />
              )}
            </Field>
          </div>
        ) : null}
        {scene.sound.kind !== "song" ? (
          <Slider
            label="How loud the song stays under it"
            shown="Song under it"
            value={Math.round(scene.sound.under * 100)}
            min={0}
            max={100}
            step={5}
            format={(v) => `${v}%`}
            onValueChange={(v) =>
              void set(
                { sound: { ...scene.sound, under: v / 100 } },
                "Changed the song under a scene",
              )
            }
          />
        ) : null}
      </div>

      <div className="grid gap-2">
        <h3 className="m-0 font-semibold text-base">Framing</h3>
        <div className="flex flex-wrap items-end gap-4">
          <Segmented
            label="How a picture of another shape takes the frame"
            value={scene.fit}
            onValueChange={(v) => void set({ fit: v as MvFit }, "Changed the framing")}
            options={[
              { value: "fill", label: "Fill the frame" },
              { value: "fit", label: "Show all of it" },
            ]}
          />
          {scene.fit === "fill" ? (
            <Field label="Keep">
              {({ id: fid }) => (
                <Select
                  id={fid}
                  value={scene.anchor}
                  onValueChange={(v) => void set({ anchor: v as MvAnchor }, "Changed the framing")}
                  options={ANCHORS}
                />
              )}
            </Field>
          ) : null}
        </div>
      </div>

      <div className="grid gap-2">
        <h3 className="m-0 font-semibold text-base">Clip</h3>
        <Takes
          takes={state?.takes ?? []}
          kind="clip"
          links={links}
          onChoose={(t) => void act(() => api.choose(id, t))}
        />
        <div className={actions}>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={busy || !state?.picture}
            onClick={() => void act(() => api.makeScenes(id, "draft", [scene.id], true))}
          >
            Make a draft of this scene
          </Button>
          {state?.clip ? (
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => void act(() => api.makeScenes(id, "final", [scene.id], true))}
            >
              Make it final
            </Button>
          ) : null}
        </div>
        {!state?.picture ? (
          <p className={`${hint} m-0`}>A scene needs its first picture before it can move.</p>
        ) : null}
      </div>
    </section>
  );
}

/** Before scenes are made: how many, how many seconds, how long, how much disk, whether it fits. */
function MakeScenesPanel({
  api,
  project,
  onStart,
  onCancel,
  finish,
}: {
  api: MusicVideoApi;
  project: MvProject;
  onStart: (setting: MvSetting) => void;
  onCancel: () => void;
  finish: boolean;
}) {
  const [setting, setSetting] = useState<MvSetting>(finish ? "final" : "draft");
  const [ask, setAsk] = useState<MvEstimate | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    api
      .estimate(project.id, setting)
      .then((found) => {
        if (!live) return;
        setAsk(found);
        setProblem(null);
      })
      .catch((e) => live && setProblem(e instanceof Error ? e.message : "No estimate."));
    return () => {
      live = false;
    };
  }, [api, project.id, setting]);
  return (
    <section className={`${panel} gap-3`} aria-label={finish ? "Finish" : "Make scenes"}>
      <h2 className="m-0 font-semibold text-lg">
        {finish ? "Finish the scenes" : "Make the scenes"}
      </h2>
      <p className="m-0 text-muted-foreground text-sm">
        {finish
          ? "Each scene is made again sharp, with the seed of the take you chose, so it is the same scene."
          : "Each scene's picture moves and sings to its own slice of the song. Make drafts first: they are quick."}
      </p>
      <Segmented
        label="Setting"
        value={setting}
        onValueChange={(v) => setSetting(v as MvSetting)}
        options={finish ? SETTINGS.slice(1) : SETTINGS}
      />
      {problem ? (
        <Notice tone="error" title="No estimate">
          {problem}
        </Notice>
      ) : null}
      {ask ? (
        <div className="grid gap-1 text-sm">
          <span>
            {ask.count} scenes, {ask.seconds} seconds of video: about {minutes(ask.seconds_low)} to{" "}
            {minutes(ask.seconds_high)}
            {ask.cloud
              ? " in the cloud"
              : ask.measured
                ? " (measured on this computer)"
                : " (measured on a 64 GB Mac)"}
            .
          </span>
          {ask.cloud ? (
            ask.cloud.model ? (
              <span className="text-muted-foreground">
                Made with {ask.cloud.model}: about ${ask.cloud.dollars.toFixed(2)}. Every setting
                costs the same there.
              </span>
            ) : null
          ) : (
            <span className="text-muted-foreground">
              About {gigabytes(ask.bytes)} on the disk; {gigabytes(ask.free_bytes)} free.
            </span>
          )}
          {ask.no_picture ? (
            <span>{ask.no_picture} scenes have no picture yet and are left out.</span>
          ) : null}
          {ask.fit === "too_big" ? (
            <Notice tone="error" title="Not enough room on the disk">
              Make room, then try again.
            </Notice>
          ) : null}
          {ask.fit === "tight" ? (
            <Notice tone="warn" title="The disk is nearly full">
              It fits, only just.
            </Notice>
          ) : null}
          {!ask.ready ? (
            <Notice tone="warn" title="No video model for the scenes">
              {ask.step ?? "Set up LTX-2.5 on the Video screen."}
            </Notice>
          ) : null}
        </div>
      ) : null}
      <div className={actions}>
        <Button
          type="button"
          disabled={!ask || !ask.ready || !ask.count || ask.fit === "too_big"}
          onClick={() => onStart(setting)}
        >
          Start
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </section>
  );
}

/** Plan it for me: one sentence, and the chat model writes every scene's words. */
function PlanPanel({
  onPlan,
  busy,
}: { onPlan: (idea: string, places: string[]) => void; busy: boolean }) {
  const [idea, setIdea] = useState("");
  const [places, setPlaces] = useState("");
  return (
    <form
      className={`${panel} gap-3`}
      aria-label="Plan it for me"
      onSubmit={(e) => {
        e.preventDefault();
        if (idea.trim().length < 3) return;
        onPlan(
          idea.trim(),
          places
            .split(",")
            .map((p) => p.trim())
            .filter(Boolean)
            .slice(0, 6),
        );
      }}
    >
      <h2 className="m-0 font-semibold text-lg">Plan it for me</h2>
      <p className="m-0 text-muted-foreground text-sm">
        Say what the video is about. Your chat model writes what every scene shows, following the
        song; nothing is made, and Undo takes it all back.
      </p>
      <Field label="Idea">
        {({ id }) => (
          <Textarea
            id={id}
            rows={2}
            maxLength={600}
            value={idea}
            onChange={(e) => setIdea(e.target.value)}
          />
        )}
      </Field>
      <Field label="Places" optional hint="In order, with commas: coast road, harbour, lighthouse.">
        {({ id }) => <Input id={id} value={places} onChange={(e) => setPlaces(e.target.value)} />}
      </Field>
      <div className={actions}>
        <Button type="submit" variant="outline" disabled={busy || idea.trim().length < 3}>
          Plan it
        </Button>
      </div>
    </form>
  );
}

function CastPanel({
  cast,
  edit,
}: { cast: MvPerson[]; edit: (edits: MvEdit[], note?: string) => Promise<void> }) {
  const [name, setName] = useState("");
  const [look, setLook] = useState("");
  return (
    <section className={`${panel} gap-3`} aria-label="Cast">
      <h2 className="m-0 font-semibold text-lg">Cast</h2>
      <p className="m-0 text-muted-foreground text-sm">
        The people of the video. Their words are used in every picture of them, and they get two
        portraits first so every scene shows the same face.
      </p>
      <ul className="m-0 grid list-none gap-1 p-0">
        {cast.map((p) => (
          <li key={p.name} className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">{p.name}</span>
            <span className="min-w-0 flex-1 truncate text-muted-foreground text-sm">{p.look}</span>
            <Button
              type="button"
              size="xs"
              variant="ghost"
              onClick={() =>
                void edit(
                  [{ op: "set_cast", cast: cast.filter((x) => x.name !== p.name) }],
                  "Took someone out of the cast",
                )
              }
            >
              Remove
            </Button>
          </li>
        ))}
      </ul>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (!name.trim()) return;
          void edit(
            [
              {
                op: "set_cast",
                cast: [...cast, { name: name.trim(), look: look.trim(), pictures: [] }],
              },
            ],
            "Added someone to the cast",
          ).then(() => {
            setName("");
            setLook("");
          });
        }}
      >
        <Field label="Name">
          {({ id }) => (
            <Input id={id} value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
          )}
        </Field>
        <Field label="How they look" className="min-w-64 flex-1">
          {({ id }) => (
            <Input id={id} value={look} maxLength={240} onChange={(e) => setLook(e.target.value)} />
          )}
        </Field>
        <Button type="submit" variant="outline" disabled={!name.trim() || cast.length >= 6}>
          Add
        </Button>
      </form>
    </section>
  );
}

export function MusicVideoProject({
  api: given,
  id,
  songs,
  speeches,
  creations,
  pictures,
  addSound,
  model,
  saveVideo,
  onSetUp,
  onBack,
}: {
  api: MusicVideoApi;
  id: string;
  songs: () => Promise<CreativeSong[]>;
  speeches?: () => Promise<MusicVideoSpeech[]>;
  creations?: Pick<CreationsApi, "cards">;
  pictures?: () => Promise<MvLibraryPicture[]>;
  addSound?: (file: File) => Promise<{ id: string }>;
  model?: ReactNode;
  saveVideo?: (videoId: string) => Promise<{ name: string; path: string }>;
  onSetUp?: () => void;
  onBack: () => void;
}) {
  const [project, setProject] = useState<MvProject | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [asking, setAsking] = useState<"scenes" | "finish" | null>(null);
  const [keeping, setKeeping] = useState(false);
  const [kept, setKept] = useState<string | null>(null);
  const [songList, setSongList] = useState<CreativeSong[]>([]);
  const [speechList, setSpeechList] = useState<MusicVideoSpeech[]>([]);
  const [cutSpeed, setCutSpeed] = useState(0);
  const links = useLinks(creations, project);
  const live = project?.live ?? false;
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const read = useCallback(async () => {
    try {
      setProject(await given.get(id));
    } catch (e) {
      setProblem(e instanceof Error ? e.message : "The project could not be read.");
    }
  }, [given, id]);

  useEffect(() => {
    void read();
    songs()
      .then(setSongList)
      .catch(() => undefined);
    speeches?.()
      .then(setSpeechList)
      .catch(() => undefined);
  }, [read, songs, speeches]);

  useEffect(() => {
    if (!live) return;
    timer.current = setInterval(() => void read(), POLL_MS);
    return () => {
      if (timer.current) clearInterval(timer.current);
    };
  }, [live, read]);

  const act = useCallback(async (work: () => Promise<MvProject>) => {
    setProblem(null);
    try {
      setProject(await work());
    } catch (e) {
      setProblem(e instanceof Error ? e.message : "That did not work.");
    }
  }, []);
  const edit = useCallback(
    (edits: MvEdit[], note?: string) => act(() => given.edit(id, edits, note)),
    [act, given, id],
  );

  if (!project) {
    return (
      <div className="grid gap-4 p-6">
        <Button type="button" variant="ghost" className="w-fit" onClick={onBack}>
          <ArrowLeft aria-hidden /> Music videos
        </Button>
        {problem ? (
          <Notice tone="error" title="Not found">
            {problem}
          </Notice>
        ) : (
          <p className="m-0 text-muted-foreground">Opening…</p>
        )}
      </div>
    );
  }

  const doc = project.doc;
  const scenes = doc.scenes;
  const scene = scenes.find((s) => s.id === selected) ?? null;
  const run = project.run;
  const song = songList.find((s) => s.id === doc.song?.track_id);
  const noBeats = !project.facts.beats?.length;
  const ready = !project.view.no_clip.length && scenes.length > 0;

  return (
    <div className="mx-auto grid w-full max-w-6xl gap-4 p-[clamp(1rem,3vw,2rem)]">
      <header className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          aria-label="Back to the music videos"
          onClick={onBack}
        >
          <ArrowLeft aria-hidden />
        </Button>
        <div className="grid min-w-0 flex-1 gap-0.5">
          <h1 className="m-0 truncate font-semibold text-xl">{project.title}</h1>
          <span className="text-muted-foreground text-sm">
            {doc.song?.title ?? "No song"} · {scenes.length} scenes ·{" "}
            {seconds(project.span[1] - project.span[0])}
          </span>
        </div>
        {model}
        <Button
          type="button"
          variant="ghost"
          size="icon"
          aria-label={`Undo ${project.history.undo_note}`.trim()}
          disabled={!project.history.can_undo || live}
          onClick={() => void act(() => given.undo(id))}
        >
          <Undo2 aria-hidden />
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          aria-label={`Redo ${project.history.redo_note}`.trim()}
          disabled={!project.history.can_redo || live}
          onClick={() => void act(() => given.redo(id))}
        >
          <Redo2 aria-hidden />
        </Button>
      </header>

      {problem ? (
        <Notice tone="error" title="That did not work">
          {problem}
        </Notice>
      ) : null}
      {project.problems.length ? (
        <Notice tone="warn" title="Something to fix">
          {project.problems.join(" ")}
        </Notice>
      ) : null}

      {run && (live || run.status !== "done") ? (
        <section className={`${panel} gap-2`} aria-label="What is being made" aria-live="polite">
          <div className="flex flex-wrap items-center gap-3">
            <Badge variant={live ? "secondary" : "outline"}>
              {RUN_WORDS[run.kind] ?? run.kind}
            </Badge>
            <span className="min-w-0 flex-1 text-sm">
              {live
                ? `${run.stage || "Working"}${run.total > 1 ? ` · ${run.finished} of ${run.total}` : ""}`
                : run.status === "stopped"
                  ? "Stopped. What was made is kept."
                  : run.status === "interrupted"
                    ? "Stopped when the app closed. What was made is kept."
                    : run.error}
            </span>
            {live ? (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => void act(() => given.stop(id))}
              >
                Stop
              </Button>
            ) : null}
          </div>
          {live && run.total > 1 ? <Bar value={(run.finished / run.total) * 100} /> : null}
        </section>
      ) : null}

      {song?.url ? (
        // biome-ignore lint/a11y/useMediaCaption: the song itself; its words are on the Music screen
        <audio className="w-full" src={song.url} controls preload="none" aria-label="The song" />
      ) : null}

      {scenes.length ? (
        <Timeline project={project} links={links} selected={selected} onSelect={setSelected} />
      ) : (
        <section className={`${panel} gap-3`} aria-label="Scenes">
          <h2 className="m-0 font-semibold text-lg">Cut the song into scenes</h2>
          {noBeats ? (
            <Notice
              tone={live ? "info" : "warn"}
              title={
                live
                  ? "Finding the beats and the words…"
                  : "The beats of the song are not found yet"
              }
              actions={
                live ? null : (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => void act(() => given.analyse(id))}
                  >
                    Find the beats
                  </Button>
                )
              }
            >
              {live
                ? "This takes a moment."
                : "Finding them needs the song analysis part: set it up in Settings, under Optional parts. Or start with even scenes."}
            </Notice>
          ) : null}
          <Slider
            label="How fast the cuts come"
            shown="Cuts"
            value={cutSpeed}
            min={-2}
            max={2}
            step={1}
            format={(v) => ["Few", "Fewer", "Even", "More", "Many"][v + 2] ?? ""}
            onValueChange={setCutSpeed}
          />
          <div className={actions}>
            <Button
              type="button"
              disabled={noBeats || live}
              onClick={() => void act(() => given.layOut(id, cutSpeed))}
            >
              Cut on the beats
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={live}
              onClick={() => void act(() => given.layOut(id, 0, true))}
            >
              Start with even scenes
            </Button>
          </div>
        </section>
      )}

      {scenes.length ? (
        <div className={`${panel} gap-3`}>
          <div className={actions}>
            <Button
              type="button"
              disabled={live || !project.view.no_picture.length}
              onClick={() => void act(() => given.makePictures(id))}
            >
              {project.view.no_picture.length
                ? `Make pictures (${project.view.no_picture.length})`
                : "Every scene has its picture"}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={live}
              onClick={() => setAsking("scenes")}
            >
              Make scenes
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={live || !ready}
              onClick={() => setAsking("finish")}
            >
              Finish
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={live}
              onClick={() => void act(() => given.preview(id))}
            >
              Preview
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={live || !ready}
              onClick={() => void act(() => given.exportVideo(id))}
            >
              Export
            </Button>
          </div>
          <p className={`${hint} m-0`}>
            {project.view.no_clip.length
              ? `${project.view.no_clip.length} scenes have no clip yet. The preview shows their pictures.`
              : "Every scene has its clip."}
            {project.view.out_of_date.length
              ? ` ${project.view.out_of_date.length} changed since their clip was made.`
              : ""}
          </p>
          {onSetUp ? (
            <Button type="button" variant="link" className="w-fit p-0" onClick={onSetUp}>
              Set up the video model
            </Button>
          ) : null}
        </div>
      ) : null}

      {asking ? (
        <MakeScenesPanel
          api={given}
          project={project}
          finish={asking === "finish"}
          onCancel={() => setAsking(null)}
          onStart={(setting) => {
            setAsking(null);
            void act(() =>
              asking === "finish" && setting !== "draft"
                ? given.finish(id, setting)
                : given.makeScenes(id, setting),
            );
          }}
        />
      ) : null}

      {project.videos.preview || project.videos.export ? (
        <section className="grid gap-4 md:grid-cols-2" aria-label="Videos">
          {(["preview", "export"] as const).map((kind) =>
            project.videos[kind] ? (
              <div key={kind} className={`${panel} gap-2`}>
                <h2 className="m-0 font-semibold text-base">
                  {kind === "preview" ? "Preview" : "The finished video"}{" "}
                  {project.videos[kind]?.current ? null : (
                    <Badge variant="outline">Made before a change</Badge>
                  )}
                </h2>
                {/* biome-ignore lint/a11y/useMediaCaption: the song's video */}
                <video
                  className="w-full rounded bg-black"
                  src={project.videos[kind]?.url ?? undefined}
                  controls
                  preload="metadata"
                />
                {kind === "export" ? (
                  <div className={actions}>
                    <Button type="button" size="sm" onClick={() => setKeeping(true)}>
                      Save to Your videos
                    </Button>
                    {kept && saveVideo ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => void saveVideo(kept)}
                      >
                        Save a copy
                      </Button>
                    ) : null}
                  </div>
                ) : null}
              </div>
            ) : null,
          )}
        </section>
      ) : null}

      {scene ? (
        <ScenePanel
          api={given}
          key={scene.id}
          project={project}
          scene={scene}
          number={scenes.indexOf(scene) + 1}
          links={links}
          songs={songList}
          speeches={speechList}
          pictures={pictures}
          addSound={
            addSound
              ? async (file) => {
                  const added = await addSound(file);
                  setSongList(await songs());
                  return added;
                }
              : undefined
          }
          busy={live}
          edit={edit}
          act={act}
        />
      ) : scenes.length ? (
        <p className="m-0 text-muted-foreground">Choose a scene on the timeline to change it.</p>
      ) : null}

      {scenes.length ? (
        <PlanPanel
          busy={live}
          onPlan={(idea, places) => void act(() => given.plan(id, idea, places))}
        />
      ) : null}

      <div className="grid gap-4 md:grid-cols-2">
        <CastPanel cast={doc.cast} edit={edit} />
        <section className={`${panel} gap-3`} aria-label="The video">
          <h2 className="m-0 font-semibold text-lg">The video</h2>
          <Segmented
            label="Shape"
            value={doc.shape}
            onValueChange={(v) =>
              void edit([{ op: "set_project", shape: v as MvShape }], "Changed the shape")
            }
            options={SHAPES}
          />
          <Field label="Style" hint="A look for every picture.">
            {({ id: fid }) => (
              <Input
                id={fid}
                defaultValue={doc.style}
                maxLength={200}
                onBlur={(e) =>
                  e.target.value.trim() !== doc.style &&
                  void edit(
                    [{ op: "set_project", style: e.target.value.trim() }],
                    "Changed the style",
                  )
                }
              />
            )}
          </Field>
        </section>
      </div>

      {keeping ? (
        <KeepDialog
          initial={project.title}
          onCancel={() => setKeeping(false)}
          onSubmit={(title) => {
            setKeeping(false);
            void act(async () => {
              const done = await given.keep(id, title);
              setKept(done.video_id);
              return done;
            });
          }}
        />
      ) : null}
    </div>
  );
}

function KeepDialog({
  initial,
  onSubmit,
  onCancel,
}: { initial: string; onSubmit: (title: string) => void; onCancel: () => void }) {
  const [title, setTitle] = useState(initial);
  return (
    <Modal label="Save to Your videos" onClose={onCancel}>
      <form
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (title.trim()) onSubmit(title.trim());
        }}
      >
        <h2 className="m-0 font-semibold text-lg">Save to Your videos</h2>
        <Field label="Name">
          {({ id }) => (
            <Input
              id={id}
              value={title}
              maxLength={120}
              onChange={(e) => setTitle(e.target.value)}
            />
          )}
        </Field>
        <div className={actions}>
          <Button type="submit" disabled={!title.trim()}>
            Save
          </Button>
          <Button type="button" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </form>
    </Modal>
  );
}
