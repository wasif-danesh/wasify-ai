import { describe, expect, it } from "vitest";
import { madeByAnother } from "./ImageWorkspace";

const preset = { prompt: "a fox", size: "square", seed: 1, loras: [] };

describe("make it again names the model that made the picture (ADR-0111)", () => {
  it("names a cloud model, which the person chooses themself", () => {
    const made = { model: "nano-banana-pro", title: "Nano Banana Pro", where: "cloud" as const };
    expect(madeByAnother({ ...preset, madeWith: made }, "flux2-klein-4b")).toEqual(made);
  });

  it("says nothing for the local model in use, or a picture from before", () => {
    const made = { model: "flux2-klein-4b", title: "FLUX.2 klein 4B", where: "local" as const };
    expect(madeByAnother({ ...preset, madeWith: made }, "flux2-klein-4b")).toBeNull();
    expect(madeByAnother({ ...preset, madeWith: made }, "z-image-turbo")).toEqual(made);
    expect(madeByAnother(preset, "z-image-turbo")).toBeNull();
  });
});
