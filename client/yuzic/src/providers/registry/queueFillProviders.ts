import { useMemo } from 'react';
import { useSelector } from 'react-redux';

import type { ApiAdapter } from '@/providers/contracts/ServerAdapter';
import {
  createFlowRadioQueueFillProvider,
  createSimilarityServiceQueueFillProvider,
  createNativeSimilarityQueueFillProvider,
  createLibraryQueueFillProvider,
  type QueueFillProvider,
} from '@/features/playback/queueProviders';
import { selectFlowradioServerUrl, useIsFlowradioConfigured } from '@/state/redux/selectors/flowradioSelectors';
import { useSimilarityService } from './similarityService';

/**
 * Where Autoplay, Smart Shuffle and Play Similar look for tracks nobody
 * chose, strongest first: the similarity service's acoustic matches when one
 * is connected, the server's own similar-songs, then the library itself.
 *
 * Declared here with the other provider declarations, so playback asks for
 * "the fill sources" without naming any of them.
 */
export function useQueueFillProviders(api: ApiAdapter): QueueFillProvider[] {
  const similarity = useSimilarityService();
  const flowradioConfigured = useIsFlowradioConfigured();
  const flowradioUrl = useSelector(selectFlowradioServerUrl);

  return useMemo(() => [
    ...(flowradioConfigured ? [createFlowRadioQueueFillProvider(flowradioUrl, api)] : []),
    ...(similarity ? [createSimilarityServiceQueueFillProvider(similarity, api)] : []),
    createNativeSimilarityQueueFillProvider(api),
    createLibraryQueueFillProvider(api),
  ], [api, flowradioConfigured, flowradioUrl, similarity]);
}
