import { AccessibilityInfo, Animated, Easing } from 'react-native'
import type {
  StackCardInterpolatedStyle,
  StackCardInterpolationProps,
  StackCardStyleInterpolator,
  StackNavigationOptions,
} from 'expo-router/js-stack'
import { KITSUNE_COLORS, KITSUNE_MOTION } from '../theme/tokens'
import type { NavigationDirection } from './navigationHistory'
import {
  STACK_EASING_BEZIER,
  STACK_TRANSITION_DURATION_MS,
  STACK_UNDERLAY_PARALLAX_FACTOR,
  createBookPageTurnInterpolatorWithAnimated,
  resolveReplaceAnimationType,
  type InterpolatorInputProps,
} from './stackTransitionSpec'

let cachedReduceMotion = false

if (typeof AccessibilityInfo?.isReduceMotionEnabled === 'function') {
  AccessibilityInfo.isReduceMotionEnabled()
    .then((enabled) => {
      cachedReduceMotion = Boolean(enabled)
    })
    .catch(() => {})

  AccessibilityInfo.addEventListener?.('reduceMotionChanged', (enabled) => {
    cachedReduceMotion = Boolean(enabled)
  })
}

export interface BookStackOptionsInput {
  readonly actionDirection?: NavigationDirection
  readonly reducedMotion?: boolean
  readonly gestureEnabled?: boolean
}

/**
 * Custom JSStack card interpolator:
 * - Forward (closing = 0): new screen glides in from right (+screen.width -> 0) while underlay shifts gently left.
 * - Backward / Dismiss (closing = 1): outgoing screen glides completely LEFT (0 -> -screen.width).
 * - Never mutates `scale`, eliminating center-point shrink/collapse artifacts across Web, Android, and iOS.
 */
export function forLeftExitHorizontalSlide({
  current,
  next,
  closing,
  layouts: { screen },
}: StackCardInterpolationProps): StackCardInterpolatedStyle {
  const openDelta = current.progress.interpolate({
    inputRange: [0, 1],
    outputRange: [screen.width, 0],
    extrapolate: 'clamp',
  })

  const directionMultiplier = closing.interpolate({
    inputRange: [0, 1],
    outputRange: [1, -1],
    extrapolate: 'clamp',
  })

  const translateFocused = Animated.multiply(openDelta, directionMultiplier)

  const translateUnfocused = next
    ? next.progress.interpolate({
        inputRange: [0, 1],
        outputRange: [0, -screen.width * STACK_UNDERLAY_PARALLAX_FACTOR],
        extrapolate: 'clamp',
      })
    : 0

  const overlayOpacity = current.progress.interpolate({
    inputRange: [0, 1],
    outputRange: [0, 0.08],
    extrapolate: 'clamp',
  })

  return {
    containerStyle: {
      flex: 1,
      width: '100%',
      height: '100%',
    },
    cardStyle: {
      flex: 1,
      width: '100%',
      height: '100%',
      transform: [
        {
          translateX: next
            ? Animated.add(translateFocused, translateUnfocused)
            : translateFocused,
        },
      ],
    },
    overlayStyle: {
      opacity: overlayOpacity,
    },
  }
}

export function createBookPageTurnInterpolator(
  options: Pick<BookStackOptionsInput, 'actionDirection' | 'reducedMotion'> = {},
): StackCardStyleInterpolator {
  type RNAnimatedScalar = Parameters<typeof Animated.multiply>[0]
  const reducedMotion = options.reducedMotion ?? cachedReduceMotion
  const coreInterpolator = createBookPageTurnInterpolatorWithAnimated<RNAnimatedScalar>(
    {
      multiply: (a, b) => Animated.multiply(a, b),
      add: (a, b) => Animated.add(a, b),
    },
    {
      actionDirection: options.actionDirection ?? 'forward',
      reducedMotion,
    },
  )

  return (props: StackCardInterpolationProps): StackCardInterpolatedStyle =>
    coreInterpolator(
      props as unknown as InterpolatorInputProps<RNAnimatedScalar>,
    ) as unknown as StackCardInterpolatedStyle
}

export const forBookPageTurnSlide: StackCardStyleInterpolator =
  createBookPageTurnInterpolator({
    actionDirection: 'forward',
    reducedMotion: false,
  })

const transitionConfig = {
  animation: 'timing' as const,
  config: {
    duration: STACK_TRANSITION_DURATION_MS,
    easing: Easing.bezier(
      STACK_EASING_BEZIER[0],
      STACK_EASING_BEZIER[1],
      STACK_EASING_BEZIER[2],
      STACK_EASING_BEZIER[3],
    ),
  },
}

export function buildKitsuneStackScreenOptions(
  animationTypeForReplace: 'push' | 'pop' = 'push',
): StackNavigationOptions {
  return {
    headerShown: false,
    animation: 'default',
    detachPreviousScreen: false,
    gestureEnabled: false,
    gestureDirection: 'horizontal',
    cardOverlayEnabled: true,
    animationTypeForReplace,
    transitionSpec: {
      open: transitionConfig,
      close: transitionConfig,
    },
    cardStyleInterpolator: forLeftExitHorizontalSlide,
    cardStyle: {
      flex: 1,
      width: '100%',
      height: '100%',
      backgroundColor: KITSUNE_COLORS.washiCream,
    },
  }
}

export function buildKitsuneBookStackOptions(
  input?: BookStackOptionsInput | NavigationDirection,
): StackNavigationOptions {
  const normalized: BookStackOptionsInput =
    typeof input === 'string' ? { actionDirection: input } : (input ?? {})
  const actionDirection = normalized.actionDirection ?? 'forward'
  const reducedMotion = normalized.reducedMotion ?? cachedReduceMotion
  const gestureEnabled = normalized.gestureEnabled ?? true
  const book = KITSUNE_MOTION.bookPageTurn

  const bookTransitionSpec = {
    animation: 'timing' as const,
    config: {
      duration: reducedMotion
        ? KITSUNE_MOTION.reducedMotion.durationMs
        : book.durationMs,
      easing: Easing.bezier(
        book.easingBezier[0],
        book.easingBezier[1],
        book.easingBezier[2],
        book.easingBezier[3],
      ),
    },
  }

  return {
    headerShown: false,
    animation: 'default',
    detachPreviousScreen: false,
    gestureEnabled,
    gestureDirection: 'horizontal',
    cardOverlayEnabled: !reducedMotion,
    animationTypeForReplace: resolveReplaceAnimationType(actionDirection),
    transitionSpec: {
      open: bookTransitionSpec,
      close: bookTransitionSpec,
    },
    cardStyleInterpolator: createBookPageTurnInterpolator({
      actionDirection,
      reducedMotion,
    }),
    cardStyle: {
      flex: 1,
      width: '100%',
      height: '100%',
      backgroundColor: KITSUNE_COLORS.washiCream,
    },
  }
}

export const KITSUNE_STACK_SCREEN_OPTIONS: StackNavigationOptions =
  buildKitsuneStackScreenOptions('push')
