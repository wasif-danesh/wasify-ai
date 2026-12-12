// @vitest-environment jsdom
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { MusicVideoApi, MvProject, MvScene } from "@wasifyai/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MusicVideo } from "./MusicVideo";

const scene = (n: number, start: number, end: number, over: Partial<MvScene> = {}): MvScene => ({
  id: `s${n}`,
  start,
  end,
  shows: "",
  who: [],
  camera: "",
  picture: null,
  last_picture: null,
  ends_on_next: false,
  sound: { kind: "song", id: null, start: 0, under: 0.25 },
  fit: "fill",
  anchor: "center",
  ...over,
});

function projectOf(over: Partial<MvProject> = {}): MvProject {
  const scenes = [scene(1, 0, 4), scene(2, 4, 8), scene(3, 8, 12)];
  return {
    id: "p1",
    title: "Dawn",
    song: { track_id: "song", title: "Dawn", seconds: 12 },
    shape: "landscape",
    scenes: scenes.length,
    updated_at: "2026-12-09T10:00:00Z",
    created_at: "2026-12-09T10:00:00Z",
    run: null,
    live: false,
    doc: {
      song: { track_id: "song", title: "Dawn", seconds: 12 },
      start: 0,
      end: 0,
      shape: "landscape",
      style: "",
      cast: [{ name: "Mira", look: "short dark hair", pictures: [] }],
      scenes,
    },
    problems: [],
    span: [0, 12],
    facts: { beats: [0, 0.5, 1], downbeats: [0, 2] },
    scores: [
      { t: 0, score: 0.8 },
      { t: 4, score: 0.5 },
    ],
    history: { revision: 2, can_undo: true, can_redo: false, undo_note: "Edited", redo_note: "" },
    view: {
      scenes: Object.fromEntries(
        scenes.map((s) => [
          s.id,
          {
            takes: [],
            picture: s.id === "s3" ? null : `pic-${s.id}`,
            last_picture: null,
            clip: null,
          },
        ]),
      ),
      no_picture: ["s3"],
      no_clip: ["s1", "s2", "s3"],
      out_of_date: [],
    },
    videos: {},
    exports: [],
    ...over,
  };
}

function fakeApi(project: MvProject) {
  const api = {
    list: vi.fn(async () => [project]),
    get: vi.fn(async () => project),
    edit: vi.fn(async () => project),
    undo: vi.fn(async () => project),
    makePictures: vi.fn(async () => ({ ...project, live: true })),
    estimate: vi.fn(async () => ({
      count: 2,
      seconds: 8,
      seconds_low: 360,
      seconds_high: 560,
      bytes: 2_000_000,
      free_bytes: 200_000_000_000,
      fit: "fits" as const,
      measured: false,
      setting: "draft" as const,
      scenes: ["s1", "s2"],
      no_picture: 1,
      ready: true,
      step: null,
    })),
    makeScenes: vi.fn(async () => project),
    finish: vi.fn(async () => project),
    plan: vi.fn(async () => ({ ...project, live: true })),
  };
  return api as typeof api & MusicVideoApi;
}

const songs = async () => [
  { id: "song", title: "Dawn", seconds: 12, lyrics: "", url: "/song.wav" },
];

afterEach(() => vi.restoreAllMocks());

describe("MusicVideo", () => {
  it("opens a project as a timeline of scenes and changes a scene's sound", async () => {
    const user = userEvent.setup();
    const api = fakeApi(projectOf());
    render(<MusicVideo api={api} songs={songs} />);
    await user.click(await screen.findByRole("button", { name: /^Dawn/ }));
    const scenes = await screen.findByRole("list", { name: "Scenes" });
    expect(scenes.querySelectorAll("li")).toHaveLength(3);
    await user.click(screen.getByRole("button", { name: /^Scene 2,/ }));
    expect(screen.getByRole("heading", { name: /Scene 2/ })).toBeTruthy();
    await user.click(screen.getByRole("radio", { name: "Silence" }));
    expect(api.edit).toHaveBeenCalledWith(
      "p1",
      [
        {
          op: "set_scene",
          scene: "s2",
          sound: { kind: "silence", id: null, start: 0, under: 0.25 },
        },
      ],
      "Changed a scene's sound",
    );
    await user.click(screen.getByRole("button", { name: "End a beat later" }));
    expect(api.edit).toHaveBeenLastCalledWith(
      "p1",
      [{ op: "move_cut", scene: "s2", by: 1 }],
      "Moved a cut",
    );
  });

  it("says what making the scenes will take before anything starts", async () => {
    const user = userEvent.setup();
    const api = fakeApi(projectOf());
    render(<MusicVideo api={api} songs={songs} open="p1" />);
    await user.click(await screen.findByRole("button", { name: "Make scenes" }));
    expect(await screen.findByText(/2 scenes, 8 seconds of video: about 6 min/)).toBeTruthy();
    expect(screen.getByText(/1 scenes have no picture yet/)).toBeTruthy();
    expect(api.makeScenes).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Start" }));
    expect(api.makeScenes).toHaveBeenCalledWith("p1", "draft");
    // Finish waits until every scene has its clip
    expect((screen.getByRole("button", { name: "Finish" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
  });

  it("plans every scene from one sentence", async () => {
    const user = userEvent.setup();
    const api = fakeApi(projectOf());
    render(<MusicVideo api={api} songs={songs} open="p1" />);
    await user.type(await screen.findByLabelText("Idea"), "Mira drives home at dawn");
    await user.type(screen.getByLabelText(/Places/), "coast road, harbour");
    await user.click(screen.getByRole("button", { name: "Plan it" }));
    expect(api.plan).toHaveBeenCalledWith("p1", "Mira drives home at dawn", [
      "coast road",
      "harbour",
    ]);
  });

  it("makes only the missing pictures and shows the run with its Stop", async () => {
    const user = userEvent.setup();
    const running = projectOf({
      live: true,
      run: {
        kind: "pictures",
        status: "running",
        stage: "Making the picture of scene 3",
        finished: 0,
        total: 1,
        failed: 0,
        error: null,
      },
    });
    const api = fakeApi(projectOf());
    api.makePictures.mockResolvedValue(running);
    render(<MusicVideo api={api} songs={songs} open="p1" />);
    await user.click(await screen.findByRole("button", { name: "Make pictures (1)" }));
    expect(api.makePictures).toHaveBeenCalledWith("p1");
    await waitFor(() => expect(screen.getByText(/Making the picture of scene 3/)).toBeTruthy());
    expect(screen.getByRole("button", { name: "Stop" })).toBeTruthy();
  });
});
