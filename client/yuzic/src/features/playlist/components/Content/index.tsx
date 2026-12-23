import React, { useCallback, useMemo, useRef, useState } from 'react';
import { StyleSheet, TextInput, View } from 'react-native';
import { BottomSheetModal } from '@gorhom/bottom-sheet';
import { FlashList } from '@shopify/flash-list';
import { useTranslation } from 'react-i18next';
import { CalendarDays } from 'lucide-react-native';

import type { Playlist } from '@/domain/entities/Playlist';
import type { Song } from '@/domain/entities/Song';
import SongRow from '@/components/rows/SongRow';
import LoadingSongRow from '@/components/rows/SongRow/Loading';
import SectionEmptyState from '@/features/home/components/SectionEmptyState';
import { useStarredSongs } from '@/features/library/useStarredSongs';
import { filterPlaylistSongs } from '@/features/playlist/filterPlaylistSongs';
import Touchable from '@/components/Touchable';
import { useTheme } from '@/features/theme/useTheme';
import { useIconSize } from '@/features/theme/useIconSize';
import { hitSlopFor, spacing, typography } from '@/constants/design';

import Header, { PlaylistHeaderBar } from '../Header';
import RecommendedSection from '../RecommendedSection';
import PlaylistEditList from '../EditList';
import PlaylistOptions from '@/components/options/PlaylistOptions';
import { DetailScreen } from '@/components/DetailHeader';
import { useScrollClearance } from '@/features/theme/useScrollClearance';
import { useContentInset } from '@/features/layout/useContentInset';

type Props = {
  playlist: Playlist;
  songs: Song[];
  songsLoading?: boolean;
};

type SongItem = { type: 'song'; song: Song };
type SkeletonItem = { type: 'skeleton'; id: string };
type ListItem = SongItem | SkeletonItem;

const PlaylistContent: React.FC<Props> = ({ playlist, songs, songsLoading }) => {
  const scrollClearance = useScrollClearance();
  const { listInset, fullBleed } = useContentInset();
  const { t, i18n } = useTranslation();
  const { colors } = useTheme();
  const icons = useIconSize();
  const [query, setQuery] = useState('');
  const [showDates, setShowDates] = useState(false);
  const visibleSongs = useMemo(() => filterPlaylistSongs(songs, query), [songs, query]);
  const { songs: starredSongs } = useStarredSongs();
  const optionsRef = useRef<BottomSheetModal>(null);
  const [editing, setEditing] = useState(false);
  const startEditing = useCallback(() => setEditing(true), []);
  const stopEditing = useCallback(() => setEditing(false), []);
  const starredSongIds = useMemo(
    () => new Set(starredSongs.map(song => song.localId)),
    [starredSongs]
  );
  const items = useMemo<ListItem[]>(() => {
    if (songsLoading) {
      return Array.from({ length: 8 }, (_, i) => ({ type: 'skeleton' as const, id: `sk-${i}` }));
    }

    return visibleSongs.map(song => ({ type: 'song', song }));
  }, [visibleSongs, songsLoading]);

  // Hoisted for the reason given in the album screen: a literal here is a
  // guaranteed miss on `SongRow`'s memo.
  const collection = useMemo(() => ({ playlist, songs }), [playlist, songs]);

  const renderItem = useCallback(({ item }: { item: ListItem }) => {
    if (item.type === 'skeleton') {
      return <LoadingSongRow />;
    }

    return (
      <SongRow
        song={item.song}
        collection={collection}
        showDownloadedDot
        isFavorite={starredSongIds.has(item.song.localId)}
        detail={showDates && item.song.addedAt
          ? new Date(item.song.addedAt).toLocaleDateString(i18n.language)
          : undefined}
      />
    );
  }, [starredSongIds, collection, showDates, i18n.language]);

  if (editing && !songsLoading) {
    return <PlaylistEditList playlist={playlist} songs={songs} onDone={stopEditing} />;
  }

  return (
    <DetailScreen
      bar={<PlaylistHeaderBar playlist={playlist} onOptions={() => optionsRef.current?.present()} />}
    >
      {scroll => (
        <>
      <FlashList<ListItem>
        data={items}
        keyExtractor={(item, index) => item.type === 'song' ? `${item.song.localId}:${index}` : item.id}
        renderItem={renderItem}
        ListHeaderComponent={
          <View style={fullBleed}>
            <Header playlist={playlist} songs={songs} showNavigation={false} onOptions={() => optionsRef.current?.present()} />
            <View style={styles.searchRow}>
              <TextInput
                value={query}
                onChangeText={setQuery}
                placeholder={t('playlist.search')}
                placeholderTextColor={colors.subtext}
                accessibilityLabel={t('playlist.search')}
                autoCorrect={false}
                clearButtonMode="while-editing"
                returnKeyType="search"
                style={[styles.searchInput, { color: colors.text, borderColor: colors.subtext }]}
              />
              <Touchable
                accessibilityRole="button"
                accessibilityLabel={t('playlist.showDates')}
                accessibilityState={{ selected: showDates }}
                onPress={() => setShowDates(shown => !shown)}
                hitSlop={hitSlopFor(icons.row)}
              >
                <CalendarDays size={icons.row} color={showDates ? colors.text : colors.subtext} />
              </Touchable>
            </View>
          </View>
        }
        ListFooterComponent={
          <View style={fullBleed}>
            {!query && <RecommendedSection playlist={playlist} songs={songs} />}
          </View>
        }
        ListEmptyComponent={songsLoading ? null : <SectionEmptyState message={t(query ? 'playlist.noMatches' : 'playlist.empty')} />}
        contentContainerStyle={{ paddingBottom: scrollClearance, ...listInset }}
        showsVerticalScrollIndicator={false}
        {...scroll}
      />
      <PlaylistOptions ref={optionsRef} playlist={playlist} hideGoToPlaylist onEditSongs={startEditing} />
        </>
      )}
    </DetailScreen>
  );
};

export default PlaylistContent;

const styles = StyleSheet.create({
  searchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingHorizontal: spacing.lg,
    marginBottom: spacing.sm,
  },
  searchInput: {
    ...typography.rowSubtitle,
    flex: 1,
    borderWidth: StyleSheet.hairlineWidth,
    borderRadius: spacing.sm,
    padding: spacing.sm,
  },
});
