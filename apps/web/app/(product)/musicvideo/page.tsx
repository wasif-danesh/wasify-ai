import { MusicVideoScreen } from "@/components/musicvideo/MusicVideoScreen";
import type { Metadata } from "next";

export const metadata: Metadata = { title: "Music Video" };

/** `?open=<id>` opens one project, as the Library's card does. */
export default async function Page({ searchParams }: { searchParams: Promise<{ open?: string }> }) {
  return <MusicVideoScreen open={(await searchParams).open ?? null} />;
}
