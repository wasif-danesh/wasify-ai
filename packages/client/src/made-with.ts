// What made a creation (ADR-0111): the model, where it ran, what a cloud run cost and how long it took, as the
// products' routes send it (`made_with`; `MadeWith.to_json` in the platform SDK). Absent or null on items made
// before there was one. On the web the price is sent to admins only.

/** Another model the job used, such as the text model that wrote a song's words. */
export type MadeWithHelper = { role: string; model: string; title?: string };

export type MadeWith = {
  /** the app's id for the model: a local id or the cloud catalogue's */
  model?: string;
  /** its name when the item was made */
  title?: string;
  where: "local" | "cloud";
  /** a cloud run's provider id and name */
  provider?: string;
  provider_title?: string;
  /** US dollars, a cloud run only (and on the web, admins only) */
  cost?: number;
  /** the provider said what it charged, or it is the catalogue's list price */
  cost_from?: "charged" | "list";
  /** how long the job took */
  seconds?: number;
  helpers?: MadeWithHelper[];
};

/** A run's `made_with`, when it is one (a record has `where`); null otherwise. */
export function madeWithOf(value: unknown): MadeWith | null {
  if (!value || typeof value !== "object") return null;
  const where = (value as { where?: unknown }).where;
  return where === "local" || where === "cloud" ? (value as MadeWith) : null;
}
