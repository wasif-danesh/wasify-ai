// The details' three "made with" rows (ADR-0111): Model, Ran on and Took, from an item's record. Every kind of
// creation shows them the same way, where there is something to say.
import type { MadeWith } from "@wasifyai/client";
import { MADE_WITH_WORDS } from "../words";

/** "$0.14"; a price under a cent keeps two figures ("$0.0036") so it does not read as free. */
export function priceText(dollars: number): string {
  if (dollars >= 0.01 || dollars === 0) return `$${dollars.toFixed(2)}`;
  return `$${Number(dollars.toPrecision(2))}`;
}

/** "21 s", "1 min 12 s", "1 h 4 min": how long a job took. */
export function tookText(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  const minutes = Math.floor(s / 60);
  if (minutes < 60) return s % 60 ? `${minutes} min ${s % 60} s` : `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  return minutes % 60 ? `${hours} h ${minutes % 60} min` : `${hours} h`;
}

/** The rows for an item's record, or none for an item made before there was one. */
export function madeWithRows(record: MadeWith | null | undefined): [string, string][] {
  if (!record) return [];
  const rows: [string, string][] = [];
  const name = record.title || record.model;
  const helpers = (record.helpers ?? []).map(
    (h) => `${MADE_WITH_WORDS.helper[h.role] ?? h.role} ${h.title || h.model}`,
  );
  if (name) rows.push([MADE_WITH_WORDS.model, [name, ...helpers].join(" · ")]);
  if (record.where === "local") {
    rows.push([MADE_WITH_WORDS.ranOn, MADE_WITH_WORDS.thisComputer]);
  } else {
    const where = record.provider_title || record.provider;
    const listed = record.cost_from === "list" ? ` ${MADE_WITH_WORDS.listPrice}` : "";
    const price = record.cost != null ? `${priceText(record.cost)}${listed}` : "";
    const ranOn = [where, price].filter(Boolean).join(" · ");
    if (ranOn) rows.push([MADE_WITH_WORDS.ranOn, ranOn]);
  }
  if (record.seconds != null) rows.push([MADE_WITH_WORDS.took, tookText(record.seconds)]);
  return rows;
}

/** The rows as one short line under a result: "FLUX.2 klein 4B · This computer · 47 s". */
export function madeWithLine(record: MadeWith | null | undefined): string {
  return madeWithRows(record)
    .map(([, value]) => value)
    .join(" · ");
}
