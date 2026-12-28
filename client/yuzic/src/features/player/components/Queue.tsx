import React, { useState, useCallback, memo, useEffect } from 'react';
import { useSelector } from 'react-redux';
import FavoriteMark from '@/components/FavoriteMark';
import { useTranslation } from 'react-i18next';
import { View, StyleSheet } from 'react-native';
import { Text } from '@/components/Text';
import ReorderableList, { reorderItems, useReorderableDrag } from 'react-native-reorderable-list';
import { GripVertical, ChevronLeft, Pause, Play, SkipForward } from 'lucide-react-native';
import { usePlayingState, usePlayingActions, usePlayingQueueVersion } from '@/features/playback/PlayingContext';
import {
  energiaMedia,
  origineDaMostrare,
  percentualeSomiglianza,
  puntiEnergia,
  type OrigineFlowRadio,
} from '@/features/playback/origineFlowRadio';
import { selectMostraEnergia, selectMostraSomiglianza } from '@/state/redux/selectors/flowradioSelectors';
import { MediaImage } from '@/components/MediaImage';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useAlbumsById } from '@/features/album/useAlbumsById';
import type { Song } from '@/domain/entities/Song';
import Touchable from '@/components/Touchable';
import SkeletonListRow from '@/components/SkeletonListRow';
import { iconSize, onDark, spacing, typography, veil } from '@/constants/design';
import { useRadius } from '@/features/theme/useRadius';
import { useListDensity } from '@/features/theme/useListDensity';
import { ASPETTO } from './origineAspetto';
import MisureBrano from './MisureBrano';
import OrigineCoda from './OrigineCoda';
import RigaNuova from './RigaNuova';
import { useLottoNuovo } from './useLottoNuovo';

/** Un brano della coda, con il perché FlowRadio ce l'ha messo se è suo. */
type Voce = { song: Song; origine: OrigineFlowRadio | null };

/** Le righe nuove si animano una dopo l'altra; oltre queste sono fuori dallo schermo. */
const PASSO_MS = 60;
const RIGHE_IN_FILA = 10;

type QueueItemProps = {
  item: Song;
  index: number;
  isCurrent: boolean;
  /** Quanto somiglia al brano di partenza, da 0 a 100; null se non si mostra. */
  percentuale: number | null;
  /** Punti di energia rispetto al brano di partenza; null se non si mostrano. */
  energia: number | null;
  /** Dopo quanti ms si anima, se è appena arrivata. */
  ritardo: number | null;
  colore: string;
  onPress: (index: number) => void;
};

function queueItemPropsAreEqual(prev: QueueItemProps, next: QueueItemProps) {
  return (
    prev.item.localId === next.item.localId &&
    prev.item.title === next.item.title &&
    prev.item.artist.name === next.item.artist.name &&
    prev.index === next.index &&
    prev.isCurrent === next.isCurrent &&
    prev.percentuale === next.percentuale &&
    prev.energia === next.energia &&
    prev.ritardo === next.ritardo &&
    prev.colore === next.colore &&
    prev.onPress === next.onPress
  );
}

const QueueItem = memo(
  ({ item, index, isCurrent, percentuale, energia, ritardo, colore, onPress }: QueueItemProps) => {
    const rad = useRadius();
    const density = useListDensity();
    // The drag handle comes from the list rather than being threaded down as a
    // prop, so it stays out of the memo comparison above.
    const drag = useReorderableDrag();
    return (
    <RigaNuova ritardo={ritardo} colore={colore}>
    <Touchable
      onPress={() => onPress(index)}
      onLongPress={drag}
      style={[
        styles.queueItem,
        { borderRadius: rad.md, paddingVertical: density.trackRowPadding },
        isCurrent && styles.activeQueueItem,
      ]}
    >
      <MediaImage
        cover={item.cover}
        size="thumb"
        style={[styles.artwork, { borderRadius: rad.md }]}
      />

      <View style={styles.metadata}>
        <Text
          style={[styles.title, isCurrent && styles.titleActive]}
          numberOfLines={1}
        >
          {item.title}
        </Text>
        <Text style={styles.artist} numberOfLines={1}>
          {item.artist.name}
        </Text>
      </View>

      <MisureBrano percentuale={percentuale} energia={energia} />
      <FavoriteMark songId={item.localId} />
      <GripVertical color={onDark.mutedText} />
    </Touchable>
    </RigaNuova>
    );
  },
  queueItemPropsAreEqual
);

QueueItem.displayName = 'QueueItem';

const QueueSkeleton = () => (
  <>
    {Array.from({ length: 5 }, (_, i) => <SkeletonListRow key={i} artSize={styles.artwork.width} />)}
  </>
);

const Queue: React.FC<{ onBack: () => void; width: number; visible: boolean }> = ({
  onBack,
  width,
  visible,
}) => {
  const { t } = useTranslation();
  const rad = useRadius();
  const { currentSong, currentIndex, isPlaying, findingSimilar } = usePlayingState();
  const { getQueue, getOriginiFlowRadio, skipTo, moveTrack, pauseSong, resumeSong, skipToNext } = usePlayingActions();
  const queueVersion = usePlayingQueueVersion();

  const albumsById = useAlbumsById();
  const insets = useSafeAreaInsets();

  const mostraEnergia = useSelector(selectMostraEnergia);
  const mostraSomiglianza = useSelector(selectMostraSomiglianza);

  const [queue, setQueue] = useState<Voce[]>([]);

  useEffect(() => {
    const origini = getOriginiFlowRadio();
    setQueue(getQueue().map((song, i) => ({ song, origine: origini[i] })));
  }, [getOriginiFlowRadio, getQueue, queueVersion]);

  const origini = queue.map(voce => voce.origine);
  const origine = origineDaMostrare(origini, currentIndex);

  const lottoNuovo = useLottoNuovo(origine?.lotto ?? null, visible);

  const currentAlbum = currentSong?.album.nativeId ? albumsById.get(currentSong.album.nativeId) : undefined;

  const handleSongClick = useCallback(
    (index: number) => {
      skipTo(index);
    },
    [skipTo]
  );

  const handleReorder = useCallback(
    ({ from, to }: { from: number; to: number }) => {
      setQueue(current => reorderItems(current, from, to));
      moveTrack(from, to);
    },
    [moveTrack]
  );

  const renderItem = useCallback(
    ({ item: { song, origine: sua }, index }: { item: Voce; index: number }) => (
      <QueueItem
        item={song}
        index={index}
        isCurrent={song.localId === currentSong?.localId}
        percentuale={mostraSomiglianza && sua?.somiglianza !== undefined
          ? percentualeSomiglianza(sua.somiglianza)
          : null}
        energia={mostraEnergia && sua?.differenzaEnergia !== undefined
          ? puntiEnergia(sua.differenzaEnergia)
          : null}
        ritardo={lottoNuovo !== null && sua?.lotto === lottoNuovo
          ? Math.min(Math.max(index - currentIndex - 1, 0), RIGHE_IN_FILA) * PASSO_MS
          : null}
        colore={ASPETTO[sua?.tipo ?? 'radio'].colore}
        onPress={handleSongClick}
      />
    ),
    [currentIndex, currentSong?.localId, handleSongClick, lottoNuovo, mostraEnergia, mostraSomiglianza]
  );

  return (
    <View testID="playing-queue" style={[styles.container, { width }]}>
      {/* Header */}
      <View style={[styles.header, { paddingTop: insets.top + 12 }]}>
        <Touchable
          testID="queue-back-button"
          accessibilityRole="button"
          accessibilityLabel={t('a11y.queueBackToPlayer')}
          onPress={onBack}
          style={styles.backButton}
        >
          <ChevronLeft size={iconSize.large} color={onDark.text} />
        </Touchable>

        {currentSong && (
          <MediaImage
            cover={currentSong.cover}
            size="thumb"
            style={[styles.headerImage, { borderRadius: rad.md }]}
          />
        )}

        <View style={styles.headerTextContainer}>
          <Text
            style={styles.nowPlayingTitle}
            numberOfLines={1}
          >
            {currentSong?.title}
          </Text>
          <Text
            style={styles.nowPlayingArtist}
            numberOfLines={1}
          >
            {currentSong?.artist.name}
          </Text>
        </View>

        <FavoriteMark songId={currentSong?.localId} />

        <View style={styles.playControls}>
          <Touchable
            accessibilityRole="button"
            accessibilityLabel={isPlaying ? t('a11y.player.pause') : t('a11y.player.play')}
            onPress={isPlaying ? pauseSong : resumeSong}
            style={[styles.controlButton, { borderRadius: rad.md }]}
          >
            {isPlaying
              ? <Pause size={iconSize.control} color={onDark.text} fill={onDark.text} />
              : <Play size={iconSize.control} color={onDark.text} fill={onDark.text} />
            }
          </Touchable>

          <Touchable
            accessibilityRole="button"
            accessibilityLabel={t('a11y.player.next')}
            onPress={skipToNext}
            style={[styles.controlButton, { borderRadius: rad.md }]}
          >
            <SkipForward size={iconSize.control} color={onDark.text} fill={onDark.text} />
          </Touchable>
        </View>
      </View>

      <Text style={styles.sectionLabel}>{t('playing.queue.title')}</Text>
      {origine ? (
        <OrigineCoda
          origine={origine}
          evidenzia={lottoNuovo !== null}
          energia={mostraEnergia ? energiaMedia(origini, currentIndex, origine) : null}
        />
      ) : (
        <Text style={styles.subLabel}>
          {currentAlbum
            ? t('playing.queue.playingFromAlbum', { album: currentAlbum.title })
            : t('playing.queue.playingFromQueue')}
        </Text>
      )}

      {/* List */}
      <ReorderableList
        data={queue}
        keyExtractor={item => item.song.localId}
        onReorder={handleReorder}
        renderItem={renderItem}
        // Righe vuote al posto dei simili che la voce FlowRadio sta ancora cercando.
        ListFooterComponent={findingSimilar ? QueueSkeleton : null}
        showsVerticalScrollIndicator={false}
        contentContainerStyle={{
          paddingBottom: insets.bottom + 160,
        }}
        initialNumToRender={12}
        maxToRenderPerBatch={10}
        windowSize={7}
      />
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.xxl
  },

  header: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: spacing.xl,
  },

  backButton: {
    padding: spacing.sm,
    marginRight: spacing.sm,
    marginLeft: -8,
  },

  playControls: {
    flexDirection: 'row',
    alignItems: 'center',
    marginLeft: spacing.md,
  },

  controlButton: {
    padding: spacing.tight,
    marginLeft: spacing.tight,
    backgroundColor: veil.rowSelected,
  },

  headerImage: {
    width: 60,
    height: 60,
    marginRight: spacing.md,
  },

  headerTextContainer: {
    flex: 1,
  },

  nowPlayingTitle: {
    ...typography.navigationTitle,
    fontWeight: '500',
    color: onDark.text,
  },

  nowPlayingArtist: {
    ...typography.rowSubtitle,
    color: onDark.subtext,
  },

  sectionLabel: {
    ...typography.rowTitle,
    color: onDark.text,
    marginBottom: spacing.xxs,
  },

  subLabel: {
    ...typography.caption,
    color: onDark.mutedText,
    marginBottom: spacing.md,
  },

  // Vertical padding comes from the density setting at render, not from here:
  // the queue is a whole record's worth of track rows and was the one primary
  // list in the app that held still when the setting changed.
  queueItem: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.md,
  },

  activeQueueItem: {
    backgroundColor: veil.row,
  },

  artwork: {
    width: 50,
    height: 50,
    marginRight: spacing.md,
  },

  metadata: {
    flex: 1,
  },

  title: {
    ...typography.body,
    color: onDark.text,
  },

  titleActive: {
    fontWeight: '500',
  },

  artist: {
    ...typography.rowSubtitle,
    color: onDark.subtext,
  },
});

export default Queue;
