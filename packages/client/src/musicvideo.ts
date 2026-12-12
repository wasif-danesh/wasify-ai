// Music Video (ADR-0112): a song and a timeline of scenes, each scene made from its own slice of the song. A project
// keeps ids only; pictures and clips are items of the Library (read their links with the creations cards).
import { HttpError, type Transport, errorMessage } from "./transport";

export const MUSICVIDEO_PRODUCT_ID = "wasifyai-musicvideo";

export type MvShape = "landscape" | "portrait" | "square";
export type MvSoundKind = "song" | "track" | "speech" | "silence";
export type MvFit = "fill" | "fit";
export type MvAnchor = "center" | "top" | "bottom" | "left" | "right";
export type MvCamera = "" | "close" | "medium" | "wide";
export type MvSetting = "draft" | "final" | "smooth";

export type MvSound = { kind: MvSoundKind; id: string | null; start: number; under: number };
export type MvPerson = { name: string; look: string; pictures: string[] };
export type MvScene = {
  id: string;
  start: number;
  end: number;
  shows: string;
  who: string[];
  camera: MvCamera;
  picture: string | null;
  last_picture: string | null;
  ends_on_next: boolean;
  sound: MvSound;
  fit: MvFit;
  anchor: MvAnchor;
};
export type MvSong = { track_id: string; title: string; seconds: number };
export type MvDoc = {
  song: MvSong | null;
  start: number;
  end: number;
  shape: MvShape;
  style: string;
  cast: MvPerson[];
  scenes: MvScene[];
};

export type MvTake = {
  id: string;
  kind: "picture" | "clip";
  item_id: string;
  setting: string;
  seed: number | null;
  prompt: string;
  took_s: number | null;
  created_at: string;
  out_of_date: boolean;
  chosen: boolean;
};
export type MvSceneState = {
  takes: MvTake[];
  /** the picture it starts from: the person's own, or the chosen take's */
  picture: string | null;
  last_picture: string | null;
  clip: MvTake | null;
};
export type MvView = {
  scenes: Record<string, MvSceneState>;
  no_picture: string[];
  no_clip: string[];
  out_of_date: string[];
};
export type MvRun = {
  kind: "analyse" | "plan" | "pictures" | "scenes" | "finish" | "preview" | "export";
  status: "running" | "done" | "failed" | "stopped" | "interrupted";
  stage: string;
  finished: number;
  total: number;
  failed: number;
  error: string | null;
};
export type MvVideo = {
  url: string | null;
  current: boolean;
  seconds: number;
  bytes: number;
  took_s: number;
  /** scenes shown black: nothing to show yet */
  empty: number;
  fps: number;
  created_at: string;
};
export type MvFacts = {
  seconds?: number;
  bpm?: number;
  beats?: number[];
  downbeats?: number[];
  sections?: { start: number; end: number; label?: string; energy?: number }[];
  lines?: { text: string; start: number | null; end: number | null }[];
  lines_timed?: boolean;
};
export type MvHistory = {
  revision: number;
  can_undo: boolean;
  can_redo: boolean;
  undo_note: string;
  redo_note: string;
};

export type MvBrief = {
  id: string;
  title: string;
  song: MvSong | null;
  shape: MvShape;
  scenes: number;
  updated_at: string;
  created_at: string;
  run: MvRun | null;
  live: boolean;
};
export type MvProject = MvBrief & {
  doc: MvDoc;
  problems: string[];
  span: [number, number];
  facts: MvFacts;
  /** how good a place for a cut each moment is (0 to 1) */
  scores: { t: number; score: number }[];
  history: MvHistory;
  view: MvView;
  videos: { preview?: MvVideo; export?: MvVideo };
  exports: { video_id: string; title: string; created_at: string }[];
};

export type MvEstimate = {
  count: number;
  seconds: number;
  seconds_low: number;
  seconds_high: number;
  bytes: number;
  free_bytes: number;
  fit: "fits" | "tight" | "too_big";
  measured: boolean;
  setting: MvSetting;
  scenes: string[];
  no_picture: number;
  ready: boolean;
  step: string | null;
  /** made in the cloud (MU7): the model and the price of these scenes */
  cloud?: { model: string; dollars: number };
};

export type MvStatus = {
  analysis_ready: boolean;
  analysis_problem: string | null;
  scenes: { ready: boolean; step: string | null };
  pictures: { ready: boolean; step: string | null };
  running: string | null;
};

/** One change; the server keeps the timeline whole or refuses all of them. */
export type MvEdit =
  | ({ op: "set_scene"; scene: string } & Partial<Omit<MvScene, "id" | "start" | "end">>)
  | { op: "set_cut"; scene: string; at: number }
  | { op: "move_cut"; scene: string; by: number }
  | { op: "split"; scene: string; at?: number }
  | { op: "merge"; scene: string }
  | { op: "set_cast"; cast: MvPerson[] }
  | { op: "set_project"; shape?: MvShape; style?: string; start?: number; end?: number }
  | { op: "clear_scenes" };

export type MusicVideoApi = {
  status(): Promise<MvStatus>;
  list(limit?: number): Promise<MvBrief[]>;
  byIds(ids: string[]): Promise<MvBrief[]>;
  get(id: string): Promise<MvProject>;
  add(ask: {
    title?: string;
    track_id?: string;
    shape?: MvShape;
    style?: string;
  }): Promise<MvProject>;
  rename(id: string, title: string): Promise<MvProject>;
  remove(id: string): Promise<void>;
  chooseSong(id: string, trackId: string, lyrics?: string | null): Promise<MvProject>;
  analyse(id: string): Promise<MvProject>;
  layOut(id: string, cutSpeed: number, empty?: boolean): Promise<MvProject>;
  edit(id: string, edits: MvEdit[], note?: string): Promise<MvProject>;
  /** Plan it for me: every scene's words from one sentence; follow it with get */
  plan(
    id: string,
    idea: string,
    places?: string[],
    cast?: { name: string; look?: string }[],
  ): Promise<MvProject>;
  undo(id: string): Promise<MvProject>;
  redo(id: string): Promise<MvProject>;
  makePictures(id: string, scenes?: string[] | null, redo?: boolean): Promise<MvProject>;
  estimate(
    id: string,
    setting: MvSetting,
    scenes?: string[] | null,
    redo?: boolean,
  ): Promise<MvEstimate>;
  makeScenes(
    id: string,
    setting: MvSetting,
    scenes?: string[] | null,
    redo?: boolean,
  ): Promise<MvProject>;
  finish(id: string, setting: "final" | "smooth"): Promise<MvProject>;
  choose(id: string, take: string): Promise<MvProject>;
  preview(id: string): Promise<MvProject>;
  exportVideo(id: string): Promise<MvProject>;
  keep(id: string, title: string): Promise<MvProject & { video_id: string }>;
  stop(id: string): Promise<MvProject>;
};

export function createMusicVideoApi(transport: Transport): MusicVideoApi {
  const root = `/products/${MUSICVIDEO_PRODUCT_ID}/musicvideo`;
  const base = `${root}/projects`;
  async function json<T>(path: string, init?: RequestInit): Promise<T> {
    const res = await transport.fetch(path, init);
    if (res.status === 401) transport.onUnauthorized?.();
    if (!res.ok) throw new HttpError(res.status, await errorMessage(res));
    return (await res.json()) as T;
  }
  const post = <T>(path: string, body: unknown = {}, method = "POST") =>
    json<T>(path, {
      method,
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
  const one = (id: string) => `${base}/${encodeURIComponent(id)}`;
  const only = (scenes?: string[] | null) => (scenes?.length ? scenes : null);

  return {
    status: () => json<MvStatus>(`${root}/status`),
    list: async (limit = 50) => (await json<{ items: MvBrief[] }>(`${base}?limit=${limit}`)).items,
    byIds: async (ids) =>
      ids.length
        ? (await json<{ items: MvBrief[] }>(`${base}?ids=${ids.map(encodeURIComponent).join(",")}`))
            .items
        : [],
    get: (id) => json<MvProject>(one(id)),
    add: (ask) => post<MvProject>(base, ask),
    rename: (id, title) => post<MvProject>(one(id), { title }, "PATCH"),
    remove: async (id) => {
      const res = await transport.fetch(one(id), { method: "DELETE" });
      if (!res.ok) throw new HttpError(res.status, await errorMessage(res));
    },
    chooseSong: (id, trackId, lyrics) =>
      post<MvProject>(`${one(id)}/song`, { track_id: trackId, lyrics: lyrics || null }),
    analyse: (id) => post<MvProject>(`${one(id)}/analyse`),
    layOut: (id, cutSpeed, empty = false) =>
      post<MvProject>(`${one(id)}/layout`, { cut_speed: cutSpeed, empty }),
    edit: (id, edits, note) =>
      post<MvProject>(`${one(id)}/edits`, note ? { edits, note } : { edits }),
    plan: (id, idea, places, cast) =>
      post<MvProject>(
        `${one(id)}/plan`,
        cast?.length ? { idea, places: places ?? [], cast } : { idea, places: places ?? [] },
      ),
    undo: (id) => post<MvProject>(`${one(id)}/undo`),
    redo: (id) => post<MvProject>(`${one(id)}/redo`),
    makePictures: (id, scenes, redo = false) =>
      post<MvProject>(`${one(id)}/pictures`, { scenes: only(scenes), redo }),
    estimate: (id, setting, scenes, redo = false) => {
      const q = new URLSearchParams({ setting, redo: redo ? "true" : "false" });
      if (only(scenes)) q.set("scenes", (scenes ?? []).join(","));
      return json<MvEstimate>(`${one(id)}/estimate?${q}`);
    },
    makeScenes: (id, setting, scenes, redo = false) =>
      post<MvProject>(`${one(id)}/scenes`, { setting, scenes: only(scenes), redo }),
    finish: (id, setting) => post<MvProject>(`${one(id)}/finish`, { setting }),
    choose: (id, take) => post<MvProject>(`${one(id)}/choose`, { take }),
    preview: (id) => post<MvProject>(`${one(id)}/preview`),
    exportVideo: (id) => post<MvProject>(`${one(id)}/export`),
    keep: (id, title) => post<MvProject & { video_id: string }>(`${one(id)}/keep`, { title }),
    stop: (id) => post<MvProject>(`${one(id)}/stop`),
  };
}
