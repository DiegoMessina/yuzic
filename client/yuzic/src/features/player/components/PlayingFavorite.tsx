import React, { useCallback } from 'react';
import { StyleSheet } from 'react-native';
import { CirclePlus, Heart } from 'lucide-react-native';
import { useTranslation } from 'react-i18next';

import Touchable from '@/components/Touchable';
import { notify } from '@/components/toast';
import { hitSlopFor, iconSize, onDark, spacing, statusColor } from '@/constants/design';
import type { Song } from '@/domain/entities/Song';
import { useIsOffline } from '@/features/connectivity/useIsOffline';
import { useStarredSongs } from '@/features/library/useStarredSongs';
import { useStarSong } from '@/features/library/useStarSong';
import { useUnstarSong } from '@/features/library/useUnstarSong';

/**
 * The button beside the playing track's title: a plus while it is not a
 * favourite, a red heart once it is. Pressing it again takes it out.
 */
const PlayingFavorite: React.FC<{ song: Song }> = ({ song }) => {
  const { t } = useTranslation();
  const isOffline = useIsOffline();
  const { songs: starredSongs } = useStarredSongs();
  const star = useStarSong();
  const unstar = useUnstarSong();
  const isFavorite = starredSongs.some(s => s.localId === song.localId);

  const toggle = useCallback(async () => {
    try {
      await (isFavorite ? unstar : star).mutateAsync(song.nativeId);
      const done = isFavorite ? 'removedFromFavorites' : 'addedToFavorites';
      notify.success(t(`playing.actions.${done}${isOffline ? 'Offline' : ''}`, { title: song.title }));
    } catch {
      notify.error(t('playing.actions.updateFavoritesFailed'));
    }
  }, [isFavorite, isOffline, song.nativeId, song.title, star, unstar, t]);

  return (
    <Touchable
      accessibilityRole="button"
      accessibilityLabel={t(isFavorite ? 'a11y.player.removeFromFavorites' : 'a11y.player.addToFavorites')}
      accessibilityState={{ selected: isFavorite }}
      onPress={toggle}
      style={styles.button}
      hitSlop={hitSlopFor(iconSize.large)}
    >
      {isFavorite
        ? <Heart size={iconSize.large} color={statusColor.favorite} fill={statusColor.favorite} />
        : <CirclePlus size={iconSize.large} color={onDark.text} />}
    </Touchable>
  );
};

export default PlayingFavorite;

const styles = StyleSheet.create({
  button: {
    padding: spacing.tight,
  },
});
