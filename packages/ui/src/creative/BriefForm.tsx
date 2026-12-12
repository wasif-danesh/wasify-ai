"use client";
// The brief of a project: the story, the idea, who is in it and where. The story is read aloud by saved
// voices, and its reading times the plan. Music videos are made in Music Video (ADR-0112).
import type {
  CastMember,
  CreativeApi,
  CreativeBrief,
  CreativeShape,
  FixedWords,
} from "@wasifyai/client";
import { Plus, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "../components/button";
import { Checkbox } from "../components/checkbox";
import { Modal } from "../components/dialog";
import { Field } from "../components/field";
import { Input } from "../components/input";
import { Notice } from "../components/notice";
import { Segmented } from "../components/segmented";
import { Select } from "../components/select";
import { Textarea } from "../components/textarea";
import { actions, hint, panel } from "../styles";

const CUT_SPEEDS = [
  { value: "-2", label: "Slowest" },
  { value: "-1", label: "Slow" },
  { value: "0", label: "Medium" },
  { value: "1", label: "Fast" },
  { value: "2", label: "Fastest" },
];
const STORY_MIN = 40;
const STORY_MAX = 12000;
const BUILT_IN = "built-in";

/** A saved voice of the person's, to read a story or say a person's words. */
export type CreativeVoice = { id: string; name: string };

const SHAPES = [
  { value: "landscape", label: "Landscape" },
  { value: "portrait", label: "Portrait" },
  { value: "square", label: "Square" },
];

export type LibraryPicture = { id: string; url: string; title: string };

/** Up to three pictures of a person from the library. With none, two are made from their words. */
function PicturesOf({
  name,
  chosen,
  pictures,
  onChange,
}: {
  name: string;
  chosen: string[];
  pictures: () => Promise<LibraryPicture[]>;
  onChange: (next: string[]) => void;
}) {
  const [found, setFound] = useState<LibraryPicture[] | null>(null);
  const open = () => {
    setFound([]);
    pictures()
      .then(setFound)
      .catch(() => setFound([]));
  };
  return (
    <>
      <Button type="button" variant="outline" size="sm" onClick={open}>
        Pictures{chosen.length ? ` (${chosen.length})` : ""}
      </Button>
      {found ? (
        <Modal label={`Pictures of ${name}`} onClose={() => setFound(null)} wide>
          <div className="grid max-h-[70dvh] gap-3 overflow-auto">
            <p className={`${hint} m-0`}>
              Choose up to three. With none, two are made from their words when the stills start.
            </p>
            {found.length === 0 ? (
              <p className={`${hint} m-0`}>There are no pictures in your Library yet.</p>
            ) : null}
            <ul className="m-0 grid list-none grid-cols-[repeat(auto-fill,minmax(7rem,1fr))] gap-2 p-0">
              {found.map((p) => {
                const on = chosen.includes(p.id);
                return (
                  <li key={p.id}>
                    <button
                      type="button"
                      aria-pressed={on}
                      aria-label={p.title}
                      disabled={!on && chosen.length >= 3}
                      className={`w-full cursor-pointer rounded-md border-2 p-0.5 outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:cursor-default disabled:opacity-50 ${on ? "border-primary" : "border-transparent"}`}
                      onClick={() =>
                        onChange(on ? chosen.filter((c) => c !== p.id) : [...chosen, p.id])
                      }
                    >
                      <img
                        src={p.url}
                        alt=""
                        className="aspect-square w-full rounded object-cover"
                      />
                    </button>
                  </li>
                );
              })}
            </ul>
            <div className={actions}>
              <Button type="button" onClick={() => setFound(null)}>
                Done
              </Button>
            </div>
          </div>
        </Modal>
      ) : null}
    </>
  );
}

const EMPTY: CreativeBrief = {
  skill: "story",
  track_id: "",
  story: null,
  narrator: null,
  idea: "",
  style: "",
  cast: [],
  places: [],
  fixed: [],
  shape: "landscape",
  cut_speed: 0,
};

export function BriefForm({
  api,
  initial,
  initialTitle = "",
  submitLabel,
  onSubmit,
  onCancel,
  pictures,
  voices,
}: {
  api: CreativeApi;
  /** the person's saved voices, for a story's narrator and people */
  voices?: () => Promise<CreativeVoice[]>;
  /** the pictures of the library a person can be drawn from */
  pictures?: () => Promise<LibraryPicture[]>;
  initial?: CreativeBrief;
  initialTitle?: string;
  submitLabel: string;
  onSubmit: (title: string, brief: CreativeBrief) => Promise<void>;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState(initialTitle);
  const [brief, setBrief] = useState<CreativeBrief>(initial ?? EMPTY);
  const [places, setPlaces] = useState((initial?.places ?? []).join("\n"));
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const change = (part: Partial<CreativeBrief>) => setBrief((b) => ({ ...b, ...part }));
  const person = (i: number, part: Partial<CastMember>) =>
    change({ cast: brief.cast.map((p, k) => (k === i ? { ...p, ...part } : p)) });
  const fixed = brief.fixed ?? [];
  const fixedRow = (i: number, part: Partial<FixedWords>) =>
    change({ fixed: fixed.map((f, k) => (k === i ? { ...f, ...part } : f)) });
  const [known, setKnown] = useState<CastMember[]>([]);
  useEffect(() => {
    api
      .characters()
      .then(setKnown)
      .catch(() => setKnown([]));
  }, [api]);
  const usable = known.filter((k) => !brief.cast.some((p) => p.name === k.name));
  const [saved, setSaved] = useState<CreativeVoice[]>([]);
  useEffect(() => {
    voices?.()
      .then(setSaved)
      .catch(() => setSaved([]));
  }, [voices]);
  const voiceOptions = [
    { value: BUILT_IN, label: "The model's own voice" },
    ...saved.map((v) => ({ value: v.id, label: v.name })),
  ];

  const missingName = brief.cast.some((p) => !p.name.trim());
  const sourceReady = (brief.story ?? "").trim().length >= STORY_MIN;
  const canGo = sourceReady && brief.idea.trim().length >= 3 && !missingName && !busy;

  const submit = async () => {
    setBusy(true);
    setProblem(null);
    try {
      await onSubmit(title.trim(), {
        ...brief,
        skill: "story",
        idea: brief.idea.trim(),
        style: brief.style.trim(),
        story: (brief.story ?? "").trim(),
        narrator: brief.narrator ?? null,
        track_id: initial ? brief.track_id : "",
        places: places
          .split("\n")
          .map((p) => p.trim())
          .filter(Boolean),
      });
    } catch (e) {
      setProblem(e instanceof Error ? e.message : "The plan did not start.");
      setBusy(false);
    }
  };

  return (
    <form
      className="grid gap-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (canGo) void submit();
      }}
    >
      <header className="grid gap-1.5">
        <h1 className="m-0 font-semibold text-xl">
          {initial ? "Change the brief" : "New project"}
        </h1>
        <p className="m-0 text-muted-foreground">
          Your story is read aloud first, a line at a time, then planned shot by shot. Only the
          reading and words are made at this stage.
        </p>
      </header>
      <div className={panel}>
        <Field
          label="The story"
          hint="What the narrator reads. Leave a blank line between paragraphs. Words in quotes are said by the person named in the same sentence, in their voice."
        >
          {({ id, describedBy }) => (
            <Textarea
              id={id}
              aria-describedby={describedBy}
              rows={8}
              maxLength={STORY_MAX}
              value={brief.story ?? ""}
              onChange={(e) => change({ story: e.target.value })}
            />
          )}
        </Field>
        <Field
          label="Who reads it"
          hint={
            saved.length
              ? "A saved voice, or the model's own."
              : "You have no saved voices yet: make one under Voices, or the model's own voice reads it."
          }
        >
          {({ id, describedBy }) => (
            <Select
              id={id}
              aria-describedby={describedBy}
              value={brief.narrator || BUILT_IN}
              onValueChange={(v) => change({ narrator: v === BUILT_IN ? null : v })}
              options={voiceOptions}
            />
          )}
        </Field>
        <Field label="What is the video about?" hint="A line is enough.">
          {({ id, describedBy }) => (
            <Textarea
              id={id}
              aria-describedby={describedBy}
              rows={2}
              maxLength={600}
              value={brief.idea}
              onChange={(e) => change({ idea: e.target.value })}
            />
          )}
        </Field>
        <Field label="Name" optional hint="Left empty, it is named after the idea.">
          {({ id, describedBy }) => (
            <Input
              id={id}
              aria-describedby={describedBy}
              maxLength={200}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          )}
        </Field>
        <Field label="The look" optional hint="Warm film photo, for instance.">
          {({ id, describedBy }) => (
            <Input
              id={id}
              aria-describedby={describedBy}
              maxLength={120}
              value={brief.style}
              onChange={(e) => change({ style: e.target.value })}
            />
          )}
        </Field>
      </div>
      <section className={panel} aria-labelledby="creative-people">
        <h2 id="creative-people" className="m-0 font-semibold text-base">
          People
        </h2>
        <p className={`${hint} m-0`}>
          Only these people appear in the plan. Their words for how they look are used in every
          picture, so they stay the same person. Choose the voice that says the words in quotes
          after their name.
        </p>
        {brief.cast.map((p, i) => (
          <div key={`person-${i.toString()}`} className="grid gap-2 sm:grid-cols-[1fr_2fr_auto]">
            <Input
              aria-label={`Name of person ${i + 1}`}
              placeholder="Name"
              maxLength={60}
              value={p.name}
              onChange={(e) => person(i, { name: e.target.value })}
            />
            <Input
              aria-label={`How ${p.name || `person ${i + 1}`} looks`}
              placeholder="How they look"
              maxLength={240}
              value={p.look}
              onChange={(e) => person(i, { look: e.target.value })}
            />
            <Select
              aria-label={`Voice of ${p.name || `person ${i + 1}`}`}
              className="sm:col-span-2"
              value={p.voice || BUILT_IN}
              onValueChange={(v) => person(i, { voice: v === BUILT_IN ? null : v })}
              options={[
                { value: BUILT_IN, label: "The narrator says their words" },
                ...saved.map((v) => ({ value: v.id, label: v.name })),
              ]}
            />
            <div className="flex items-center gap-2">
              <Checkbox
                label="Only in photos"
                checked={p.photos_only}
                onCheckedChange={(v) => person(i, { photos_only: v })}
              />
              {pictures ? (
                <PicturesOf
                  name={p.name || `person ${i + 1}`}
                  chosen={p.pictures ?? []}
                  pictures={pictures}
                  onChange={(next) => person(i, { pictures: next })}
                />
              ) : null}
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label={`Remove ${p.name || `person ${i + 1}`}`}
                onClick={() => change({ cast: brief.cast.filter((_, k) => k !== i) })}
              >
                <X aria-hidden />
              </Button>
            </div>
          </div>
        ))}
        {brief.cast.length < 8 ? (
          <div className="flex flex-wrap items-center gap-2">
            {usable.length ? (
              <Select
                aria-label="Someone you have used before"
                className="w-56"
                value=""
                placeholder="Someone you have used"
                options={usable.map((k) => ({ value: k.name, label: k.name }))}
                onValueChange={(name) => {
                  const found = usable.find((k) => k.name === name);
                  if (found) change({ cast: [...brief.cast, found] });
                }}
              />
            ) : null}
            <Button
              type="button"
              variant="outline"
              onClick={() =>
                change({ cast: [...brief.cast, { name: "", look: "", photos_only: false }] })
              }
            >
              <Plus aria-hidden /> Add a person
            </Button>
          </div>
        ) : null}
      </section>
      <section className={`${panel} grid gap-3`} aria-labelledby="creative-fixed">
        <h2 id="creative-fixed" className="m-0 font-semibold text-base">
          Objects and places that stay the same
        </h2>
        <p className={`${hint} m-0`}>
          Things do not carry over from one picture to the next by themselves. These words are used
          in every shot that names the thing.
        </p>
        {fixed.map((f, i) => (
          <div key={`fixed-${i.toString()}`} className="grid gap-2 sm:grid-cols-[1fr_2fr_auto]">
            <Input
              aria-label={`Name of thing ${i + 1}`}
              placeholder="The car"
              maxLength={60}
              value={f.name}
              onChange={(e) => fixedRow(i, { name: e.target.value })}
            />
            <Input
              aria-label={`How ${f.name || `thing ${i + 1}`} looks`}
              placeholder="An old red estate car with a dent in the door"
              maxLength={200}
              value={f.words}
              onChange={(e) => fixedRow(i, { words: e.target.value })}
            />
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Remove ${f.name || `thing ${i + 1}`}`}
              onClick={() => change({ fixed: fixed.filter((_, k) => k !== i) })}
            >
              <X aria-hidden />
            </Button>
          </div>
        ))}
        {fixed.length < 12 ? (
          <div>
            <Button
              type="button"
              variant="outline"
              onClick={() => change({ fixed: [...fixed, { name: "", words: "" }] })}
            >
              <Plus aria-hidden /> Add an object or place
            </Button>
          </div>
        ) : null}
      </section>
      <div className={panel}>
        <Field
          label="Places"
          optional
          hint="One on each line, in the order the story visits them. Left empty, the writer chooses."
        >
          {({ id, describedBy }) => (
            <Textarea
              id={id}
              aria-describedby={describedBy}
              rows={3}
              value={places}
              onChange={(e) => setPlaces(e.target.value)}
            />
          )}
        </Field>
        <Field label="Shape">
          <Segmented
            label="Shape"
            value={brief.shape}
            onValueChange={(v) => change({ shape: v as CreativeShape })}
            options={SHAPES}
          />
        </Field>
        <Field label="How fast it cuts" hint="Changing this later means planning again.">
          <Segmented
            label="How fast it cuts"
            value={String(brief.cut_speed)}
            onValueChange={(v) => change({ cut_speed: Number(v) })}
            options={CUT_SPEEDS}
          />
        </Field>
      </div>
      {problem ? (
        <Notice tone="error" title="That did not work">
          {problem}
        </Notice>
      ) : null}
      <div className={actions}>
        <Button type="submit" size="lg" disabled={!canGo}>
          {submitLabel}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Back
        </Button>
      </div>
    </form>
  );
}
