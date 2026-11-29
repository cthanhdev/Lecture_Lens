import { KITSUNE_MOTION } from '../theme/tokens.ts'
import type { NavigationDirection } from './navigationHistory.ts'

export const STACK_TRANSITION_DURATION_MS = KITSUNE_MOTION.stackSlide.durationMs
export const STACK_UNDERLAY_PARALLAX_FACTOR = KITSUNE_MOTION.stackSlide.underlayParallaxFactor
export const STACK_EASING_BEZIER = KITSUNE_MOTION.stackSlide.easingBezier
export const BOOK_PAGE_REST_PROGRESS_THRESHOLD = 0.999
export const BOOK_PAGE_REST_DRAG_EPSILON_PX = 0.5

export function isBookPageAtRest(
  progress: number,
  dragOffsetPx = 0,
): boolean {
  return (
    progress >= BOOK_PAGE_REST_PROGRESS_THRESHOLD &&
    Math.abs(dragOffsetPx) < BOOK_PAGE_REST_DRAG_EPSILON_PX
  )
}

export interface DirectionalSlideInput {
  readonly screenWidth: number
  readonly progress: number
  readonly nextProgress?: number
  readonly isClosing: boolean
}

export interface DirectionalSlideMetrics {
  readonly focusedTranslateX: number
  readonly unfocusedTranslateX: number
  readonly scale: number
  readonly opacity: number
}

function clampUnit(value: number): number {
  if (!Number.isFinite(value)) return 0
  if (value <= 0) return 0
  if (value >= 1) return 1
  return value
}

function normalizeZero(value: number): number {
  return Object.is(value, -0) ? 0 : value
}

/**
 * Pure directional horizontal slide kinematics for Stack routes:
 * - Forward push (isClosing = false): incoming page enters from +screenWidth -> 0.
 * - Backward pop/dismiss (isClosing = true): outgoing page exits completely LEFT (0 -> -screenWidth).
 * - Never animates scale (fixed at 1) to eliminate center-point shrink/collapse artifacts.
 */
export function computeDirectionalSlideMetrics(
  input: DirectionalSlideInput,
): DirectionalSlideMetrics {
  const width =
    Number.isFinite(input.screenWidth) && input.screenWidth > 0
      ? input.screenWidth
      : 390
  const progress = clampUnit(input.progress)
  const nextProgress = clampUnit(input.nextProgress ?? 0)

  const delta = (1 - progress) * width
  const focusedTranslateX = normalizeZero(
    input.isClosing ? -delta : delta,
  )
  const unfocusedTranslateX = normalizeZero(
    -nextProgress * width * STACK_UNDERLAY_PARALLAX_FACTOR,
  )

  return {
    focusedTranslateX,
    unfocusedTranslateX,
    scale: 1,
    opacity: 1,
  }
}

export function resolveReplaceAnimationType(
  direction?: 'push' | 'pop' | 'forward' | 'back' | null,
): 'push' | 'pop' {
  if (direction === 'back' || direction === 'pop') {
    return 'pop'
  }
  return 'push'
}

export interface BookPageTurnInput {
  readonly screenWidth: number
  readonly progress: number
  readonly nextProgress?: number
  readonly isClosing?: boolean
  readonly actionDirection: NavigationDirection
  readonly reducedMotion?: boolean
}

export interface BookPageTurnMetrics {
  readonly durationMs: number
  readonly easingBezier: readonly [number, number, number, number]
  readonly perspective: number
  readonly focusedTranslateX: number
  readonly unfocusedTranslateX: number
  readonly focusedRotateYDeg: number
  readonly unfocusedRotateYDeg: number
  readonly focusedScale: number
  readonly unfocusedScale: number
  readonly spineShadowOpacity: number
  readonly focusedOpacity: number
  readonly unfocusedOpacity: number
}

/**
 * Pure Kitsune Soft Book Page-Turn kinematics driven by `KITSUNE_MOTION.bookPageTurn`:
 * - `forward`: incoming page turns in from the right (+width -> 0, rotateY -7.5deg -> 0deg)
 *   while the underlying page shifts left with parallax (0.28), subtle 3D fold (+3.5deg), and scale (0.965).
 * - `back`: outgoing page peels away to the right when closing, or incoming page turns in from
 *   the left (-width -> 0, rotateY +7.5deg -> 0deg) for replace/pager transitions.
 * - `reducedMotion`: eliminates 3D rotation, parallax translation, and scale shrink; settles at 0ms.
 */
export function computeBookPageTurnMetrics(
  input: BookPageTurnInput,
): BookPageTurnMetrics {
  const book = KITSUNE_MOTION.bookPageTurn
  const width =
    Number.isFinite(input.screenWidth) && input.screenWidth > 0
      ? input.screenWidth
      : 390
  const progress = clampUnit(input.progress)
  const nextProgress = clampUnit(input.nextProgress ?? 0)

  if (input.reducedMotion) {
    return {
      durationMs: KITSUNE_MOTION.reducedMotion.durationMs,
      easingBezier: book.easingBezier,
      perspective: book.perspective,
      focusedTranslateX: 0,
      unfocusedTranslateX: 0,
      focusedRotateYDeg: 0,
      unfocusedRotateYDeg: 0,
      focusedScale: 1,
      unfocusedScale: 1,
      spineShadowOpacity: 0,
      focusedOpacity: progress,
      unfocusedOpacity: 1,
    }
  }

  const remaining = 1 - progress
  const isClosing = Boolean(input.isClosing)
  const enterFromRight =
    (input.actionDirection === 'forward' && !isClosing) ||
    (input.actionDirection === 'back' && isClosing)

  const focusSign = enterFromRight ? 1 : -1
  const focusedTranslateX = normalizeZero(focusSign * remaining * width)
  const focusedRotateYDeg = normalizeZero(
    focusSign * remaining * book.incomingRotateYDeg,
  )

  const underlayDirection = input.actionDirection === 'forward' ? -1 : 1
  const unfocusedTranslateX = normalizeZero(
    underlayDirection * nextProgress * width * book.underlayParallaxFactor,
  )
  const unfocusedRotateYDeg = normalizeZero(
    -underlayDirection * nextProgress * book.underlayRotateYDeg,
  )
  const unfocusedScale = normalizeZero(
    1 - nextProgress * (1 - book.underlayMinScale),
  )

  const spineShadowOpacity = normalizeZero(
    Math.sin(Math.PI * progress) * book.spineShadowMaxOpacity,
  )

  return {
    durationMs: book.durationMs,
    easingBezier: book.easingBezier,
    perspective: book.perspective,
    focusedTranslateX,
    unfocusedTranslateX,
    focusedRotateYDeg,
    unfocusedRotateYDeg,
    focusedScale: 1,
    unfocusedScale,
    spineShadowOpacity,
    focusedOpacity: 1,
    unfocusedOpacity: 1,
  }
}

export interface AnimatedScalar<TOut = unknown> {
  interpolate(config: {
    inputRange: number[]
    outputRange: number[]
    extrapolate?: 'clamp' | 'extend' | 'identity'
  }): TOut
  interpolate(config: {
    inputRange: number[]
    outputRange: string[]
    extrapolate?: 'clamp' | 'extend' | 'identity'
  }): TOut
}

export interface StackAnimatedOps<TNode = unknown> {
  readonly multiply: (a: TNode, b: TNode) => TNode
  readonly add: (a: TNode, b: TNode) => TNode
}

export interface InterpolatorInputProps<TNode = unknown> {
  readonly current: { readonly progress: AnimatedScalar<TNode> }
  readonly next?: { readonly progress: AnimatedScalar<TNode> } | undefined
  readonly closing: AnimatedScalar<TNode>
  readonly layouts: { readonly screen: { readonly width: number; readonly height: number } }
}

export function createBookPageTurnInterpolatorWithAnimated<TNode>(
  animatedOps: StackAnimatedOps<TNode>,
  options: {
    readonly actionDirection?: NavigationDirection
    readonly reducedMotion?: boolean
  } = {},
) {
  const actionDirection = options.actionDirection ?? 'forward'
  const reducedMotion = Boolean(options.reducedMotion)
  const book = KITSUNE_MOTION.bookPageTurn

  return function bookPageTurnInterpolator({
    current,
    next,
    closing,
    layouts: { screen },
  }: InterpolatorInputProps<TNode>) {
    if (reducedMotion) {
      return {
        containerStyle: {
          flex: 1,
          width: '100%' as const,
          height: '100%' as const,
        },
        cardStyle: {
          flex: 1,
          width: '100%' as const,
          height: '100%' as const,
          opacity: current.progress.interpolate({
            inputRange: [0, 1],
            outputRange: [0, 1],
            extrapolate: 'clamp',
          }),
        },
        overlayStyle: {
          opacity: 0,
        },
      }
    }

    const openDelta = current.progress.interpolate({
      inputRange: [0, 1],
      outputRange: [screen.width, 0],
      extrapolate: 'clamp',
    })

    const directionBase = actionDirection === 'forward' ? 1 : -1
    const directionMultiplier = closing.interpolate({
      inputRange: [0, 1],
      outputRange: [directionBase, 1],
      extrapolate: 'clamp',
    })

    const translateFocused = animatedOps.multiply(openDelta, directionMultiplier)

    const rotateYFocused = current.progress.interpolate({
      inputRange: [0, 1],
      outputRange: [`${book.incomingRotateYDeg}deg`, '0deg'],
      extrapolate: 'clamp',
    })

    const translateUnfocused = next
      ? next.progress.interpolate({
          inputRange: [0, 1],
          outputRange: [0, -screen.width * book.underlayParallaxFactor],
          extrapolate: 'clamp',
        })
      : undefined

    const rotateYUnfocused = next
      ? next.progress.interpolate({
          inputRange: [0, 1],
          outputRange: ['0deg', `${book.underlayRotateYDeg}deg`],
          extrapolate: 'clamp',
        })
      : '0deg'

    const scaleUnfocused = next
      ? next.progress.interpolate({
          inputRange: [0, 1],
          outputRange: [1, book.underlayMinScale],
          extrapolate: 'clamp',
        })
      : 1

    const overlayOpacity = current.progress.interpolate({
      inputRange: [0, 0.5, 1],
      outputRange: [0, book.spineShadowMaxOpacity, 0],
      extrapolate: 'clamp',
    })

    const combinedTranslateX = translateUnfocused
      ? animatedOps.add(translateFocused, translateUnfocused)
      : translateFocused

    return {
      containerStyle: {
        flex: 1,
        width: '100%' as const,
        height: '100%' as const,
      },
      cardStyle: {
        flex: 1,
        width: '100%' as const,
        height: '100%' as const,
        transform: [
          { perspective: book.perspective },
          { translateX: combinedTranslateX },
          { rotateY: next ? rotateYUnfocused : rotateYFocused },
          { scale: scaleUnfocused },
        ],
      },
      overlayStyle: {
        opacity: overlayOpacity,
      },
    }
  }
}
