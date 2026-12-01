import { describe, expect, it } from "vitest";
import { madeWithRows, priceText, tookText } from "./made-with";

describe("made with rows (ADR-0111)", () => {
  it("says nothing for an item made before there was a record", () => {
    expect(madeWithRows(null)).toEqual([]);
    expect(madeWithRows(undefined)).toEqual([]);
  });

  it("names a model on this computer", () => {
    expect(
      madeWithRows({
        where: "local",
        model: "flux2-klein-4b",
        title: "FLUX.2 klein 4B",
        seconds: 47.2,
      }),
    ).toEqual([
      ["Model", "FLUX.2 klein 4B"],
      ["Ran on", "This computer"],
      ["Took", "47 s"],
    ]);
  });

  it("names the provider and the price of a cloud run", () => {
    expect(
      madeWithRows({
        where: "cloud",
        model: "nano-banana-pro",
        title: "Nano Banana Pro",
        provider: "runware",
        provider_title: "Runware",
        cost: 0.138,
        cost_from: "charged",
        seconds: 21,
      }),
    ).toEqual([
      ["Model", "Nano Banana Pro"],
      ["Ran on", "Runware · $0.14"],
      ["Took", "21 s"],
    ]);
  });

  it("says when a price is the list price, and adds a helper", () => {
    const rows = madeWithRows({
      where: "cloud",
      title: "MiniMax Music 3",
      provider: "fal",
      provider_title: "fal.ai",
      cost: 0.4,
      cost_from: "list",
      seconds: 72,
      helpers: [{ role: "words", model: "claude-sonnet-5-5", title: "Claude Sonnet 5.5" }],
    });
    expect(rows).toEqual([
      ["Model", "MiniMax Music 3 · words by Claude Sonnet 5.5"],
      ["Ran on", "fal.ai · $0.40 (list price)"],
      ["Took", "1 min 12 s"],
    ]);
  });

  it("shows the provider alone when the price is not sent (the web, not an admin)", () => {
    expect(
      madeWithRows({ where: "cloud", provider: "wavespeed", provider_title: "WaveSpeed" }),
    ).toEqual([["Ran on", "WaveSpeed"]]);
  });

  it("formats small prices and long times", () => {
    expect(priceText(0.0036)).toBe("$0.0036");
    expect(priceText(0)).toBe("$0.00");
    expect(tookText(120)).toBe("2 min");
    expect(tookText(3840)).toBe("1 h 4 min");
  });

  it("names a meeting's speaker model and a talking video's voice", () => {
    const rows = madeWithRows({
      model: "parakeet",
      title: "Parakeet",
      where: "local",
      helpers: [{ role: "speakers", model: "sortformer-4spk-v2.1", title: "Sortformer 4spk v2.1" }],
    });
    expect(rows[0]).toEqual(["Model", "Parakeet · speakers by Sortformer 4spk v2.1"]);
    const clip = madeWithRows({
      title: "MuseTalk",
      where: "local",
      helpers: [{ role: "voice", model: "kokoro-82m", title: "Kokoro 82M" }],
    });
    expect(clip[0]?.[1]).toBe("MuseTalk · voice by Kokoro 82M");
  });
});
