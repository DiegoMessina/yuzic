import { wordMatcher } from '@/components/matchesWords';
import type { LibraryItem } from './librarySort';

/** What each kind of entry can be found by. */
function searchableParts(item: LibraryItem): string[] {
  switch (item.kind) {
    case 'album': return [item.data.title, item.data.artist.name];
    case 'artist': return [item.data.name];
    case 'playlist': return [item.data.title];
    case 'track': return [item.data.title, item.data.artist.name, item.data.album.title];
  }
}

export function filterLibraryItems(items: LibraryItem[], query: string): LibraryItem[] {
  const matches = wordMatcher(query);
  if (!matches) return items;
  return items.filter(item => matches(...searchableParts(item)));
}
