/**
 * The agent cites sources by their storage key, e.g.
 *   "(Source: documents/585b9435-ae20-481e-8ad3-5df40822ce8a_report.pdf)"
 * These helpers turn keys into readable file names and collect the sources
 * so they can be shown as chips under the answer.
 */
const KEY_RE =
  /documents\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}_(.+?\.(?:pdf|docx?|txt|png|jpe?g|webp))/gi;

/** Replace storage keys with their original file names (rendered in italics). */
export function cleanCitations(text: string): string {
  return text.replace(KEY_RE, (_match, name: string) => `*${name}*`);
}

/** Unique file names cited in the text, in order of first appearance. */
export function extractSources(text: string): string[] {
  const seen = new Set<string>();
  for (const match of text.matchAll(KEY_RE)) seen.add(match[1]);
  return [...seen];
}
