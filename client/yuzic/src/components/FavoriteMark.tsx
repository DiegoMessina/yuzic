import React from 'react';
import { Heart } from 'lucide-react-native';

import { statusColor } from '@/constants/design';
import { useIsFavoriteSong } from '@/features/library/useIsFavoriteSong';
import { useIconSize } from '@/features/theme/useIconSize';

/** The red heart a song row carries when the song is a favourite. */
const FavoriteMark: React.FC<{ songId: string | undefined }> = ({ songId }) => {
  const icons = useIconSize();
  if (!useIsFavoriteSong(songId)) return null;
  return <Heart size={icons.inline} color={statusColor.favorite} fill={statusColor.favorite} />;
};

export default FavoriteMark;
