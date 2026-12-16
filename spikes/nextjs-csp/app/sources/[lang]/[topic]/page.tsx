import { readFileSync } from "node:fs";
import path from "node:path";

type Passage = { topic_id: string; title: string; body: string };

function load(lang: string): Passage[] {
  const file = path.join(process.cwd(), "..", "..", "data", "knowledge", `policies.${lang}.json`);
  return JSON.parse(readFileSync(file, "utf-8"));
}

export function generateStaticParams() {
  return ["en", "ja"].flatMap((lang) => load(lang).map((p) => ({ lang, topic: p.topic_id })));
}

export default async function Source({ params }: { params: Promise<{ lang: string; topic: string }> }) {
  const { lang, topic } = await params;
  const passage = load(lang).find((p) => p.topic_id === topic)!;
  return <main><h1>{passage.title}</h1><p>{passage.body}</p></main>;
}
