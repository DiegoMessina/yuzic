/** Lower case and without accents, so "frate" finds "fraté". */
const fold = (text: string) => text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();

/**
 * A matcher for what was typed in a search field: every word has to be found,
 * not necessarily all in the same part. Null for a blank query.
 */
export function wordMatcher(query: string): ((...parts: string[]) => boolean) | null {
  const words = fold(query).split(/\s+/).filter(Boolean);
  if (words.length === 0) return null;
  return (...parts) => {
    const text = fold(parts.join(' '));
    return words.every(word => text.includes(word));
  };
}
