import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Platform,
  StyleSheet,
  View,
  useWindowDimensions,
  type LayoutChangeEvent,
} from 'react-native'
import { Gesture, GestureDetector } from 'react-native-gesture-handler'
import Animated, {
  Easing,
  cancelAnimation,
  clamp,
  useAnimatedStyle,
  useReducedMotion,
  useSharedValue,
  withTiming,
} from 'react-native-reanimated'
import { scheduleOnRN } from 'react-native-worklets'
import * as Haptics from 'expo-haptics'
import { useAppNavigation } from '../../navigation/NavigationContext'
import { normalizeNavigationRoute } from '../../navigation/navigationHistory'
import { KITSUNE_COLORS, KITSUNE_MOTION } from '../../theme/tokens'
import { FLOATING_TAB_SLOTS, type FloatingTabId } from './tabBarModel'

const ORDERED_TAB_ROUTES: readonly {
  readonly id: FloatingTabId
  readonly route: string
  readonly normalized: string
}[] = [...FLOATING_TAB_SLOTS.left, ...FLOATING_TAB_SLOTS.right].map((tab) => ({
  id: tab.id,
  route: tab.route,
  normalized: normalizeNavigationRoute(tab.route),
}))

const TAB_ONLY_ROUTES = new Set<string>([
  ...ORDERED_TAB_ROUTES.map((tab) => tab.normalized),
  '/subjects',
  '/profile',
])

const BOOK_MOTION = KITSUNE_MOTION.bookPageTurn
const REDUCED_DURATION_MS = KITSUNE_MOTION.reducedMotion.durationMs
const BOOK_EASING = Easing.bezier(
  BOOK_MOTION.easingBezier[0],
  BOOK_MOTION.easingBezier[1],
  BOOK_MOTION.easingBezier[2],
  BOOK_MOTION.easingBezier[3],
)

interface BookPagePagerProps {
  readonly children: React.ReactNode
  readonly scope?: 'tabs' | 'all'
  readonly animateOnMount?: boolean
}

export function BookPagePager({
  children,
  scope = 'all',
  animateOnMount = false,
}: BookPagePagerProps) {
  const nav = useAppNavigation()
  const reducedMotion = useReducedMotion()
  const { width: windowWidth } = useWindowDimensions()
  const [containerWidth, setContainerWidth] = useState(0)

  const pageWidth =
    containerWidth > 0
      ? containerWidth
      : windowWidth > 0
        ? windowWidth
        : BOOK_MOTION.referenceViewportWidth

  const normalizedCurrent = normalizeNavigationRoute(nav.currentRoute || '/home')
  const previousNormalizedRef = useRef<string>(normalizedCurrent)
  const hasMountedRef = useRef<boolean>(false)

  // Shared animation & edge-touch tracking values (via .get() / .set())
  const pageProgress = useSharedValue(1)
  const transitionSign = useSharedValue(1) // +1 forward, -1 back
  const dragX = useSharedValue(0)
  const isEdgeSwipeActive = useSharedValue(false)
  const endHandledSV = useSharedValue(false)
  const isReducedMotionSV = useSharedValue(Boolean(reducedMotion))

  useEffect(() => {
    isReducedMotionSV.set(Boolean(reducedMotion))
  }, [isReducedMotionSV, reducedMotion])

  const handleStageLayout = useCallback((event: LayoutChangeEvent) => {
    const nextWidth = event.nativeEvent.layout.width
    if (nextWidth > 0) {
      setContainerWidth((prev) =>
        Math.abs(prev - nextWidth) > 0.5 ? nextWidth : prev,
      )
    }
  }, [])

  // Trigger page-turn animation on route changes (or mount when entered via Stack)
  useEffect(() => {
    const isInitialMount = !hasMountedRef.current
    hasMountedRef.current = true

    const previousRoute = previousNormalizedRef.current
    if (isInitialMount) {
      if (!animateOnMount || nav.previousRoute === null) {
        return
      }
    } else if (normalizedCurrent === previousRoute) {
      return
    }

    previousNormalizedRef.current = normalizedCurrent
    isEdgeSwipeActive.set(false)
    dragX.set(0)

    if (scope === 'tabs' && !TAB_ONLY_ROUTES.has(normalizedCurrent)) {
      cancelAnimation(pageProgress)
      pageProgress.set(1)
      return
    }

    const dirSign = nav.transitionDirection === 'back' ? -1 : 1
    transitionSign.set(dirSign)

    if (reducedMotion) {
      cancelAnimation(pageProgress)
      pageProgress.set(1)
      return
    }

    cancelAnimation(pageProgress)
    pageProgress.set(0)

    const rafId = requestAnimationFrame(() => {
      pageProgress.set(
        withTiming(1, {
          duration: BOOK_MOTION.durationMs,
          easing: BOOK_EASING,
        }),
      )
    })

    return () => {
      cancelAnimationFrame(rafId)
    }
  }, [
    animateOnMount,
    dragX,
    isEdgeSwipeActive,
    nav.previousRoute,
    nav.transitionDirection,
    normalizedCurrent,
    pageProgress,
    reducedMotion,
    scope,
    transitionSign,
  ])

  const currentTabIndex = ORDERED_TAB_ROUTES.findIndex(
    (tab) => tab.normalized === normalizedCurrent,
  )
  const nextTabRoute =
    currentTabIndex >= 0 && currentTabIndex < ORDERED_TAB_ROUTES.length - 1
      ? (ORDERED_TAB_ROUTES[currentTabIndex + 1]?.route ?? null)
      : null

  const canSwipeBack = nav.canGoBack || normalizedCurrent !== '/home'
  const canSwipeForward = nextTabRoute !== null

  const handleSwipeBack = useCallback(() => {
    if (!canSwipeBack) return
    Haptics.selectionAsync().catch(() => {})
    nav.goBack()
  }, [canSwipeBack, nav])

  const handleSwipeForward = useCallback(() => {
    if (!nextTabRoute) return
    Haptics.selectionAsync().catch(() => {})
    nav.goTo(nextTabRoute)
  }, [nav, nextTabRoute])

  // Web pointer clicks near screen edges must never latch a drag gesture.
  // Enable edge swipe strictly on native touch platforms with activeOffsetX/failOffsetY.
  const panGesture = useMemo(
    () =>
      Gesture.Pan()
        .enabled(Platform.OS !== 'web' && !reducedMotion)
        .activeOffsetX([
          -BOOK_MOTION.swipeActivateOffsetPx,
          BOOK_MOTION.swipeActivateOffsetPx,
        ])
        .failOffsetY([
          -BOOK_MOTION.verticalScrollFailOffsetPx,
          BOOK_MOTION.verticalScrollFailOffsetPx,
        ])
        .onStart((event) => {
          endHandledSV.set(false)
          const originX = event.x - event.translationX
          const inLeftEdge = originX <= BOOK_MOTION.edgeSwipeZonePx
          const inRightEdge =
            originX >= pageWidth - BOOK_MOTION.edgeSwipeZonePx
          isEdgeSwipeActive.set(inLeftEdge || inRightEdge)
          if (!inLeftEdge && !inRightEdge) {
            dragX.set(0)
          }
        })
        .onUpdate((event) => {
          if (isReducedMotionSV.get() || !isEdgeSwipeActive.get()) {
            return
          }
          const rawDx = event.translationX
          const resistedDx =
            (rawDx > 0 && !canSwipeBack) || (rawDx < 0 && !canSwipeForward)
              ? rawDx * BOOK_MOTION.underlayParallaxFactor
              : rawDx
          const maxDrag = pageWidth * BOOK_MOTION.maxDragWidthRatio
          dragX.set(clamp(resistedDx, -maxDrag, maxDrag))
        })
        .onEnd((event) => {
          endHandledSV.set(true)
          const wasEdgeSwipe = isEdgeSwipeActive.get()
          isEdgeSwipeActive.set(false)

          if (!wasEdgeSwipe) {
            dragX.set(0)
            return
          }

          const threshold = pageWidth * BOOK_MOTION.swipeCommitWidthRatio
          const swipedRight =
            event.translationX > threshold ||
            event.velocityX > BOOK_MOTION.swipeCommitVelocityPxS
          const swipedLeft =
            event.translationX < -threshold ||
            event.velocityX < -BOOK_MOTION.swipeCommitVelocityPxS

          if (swipedRight && canSwipeBack) {
            dragX.set(0)
            scheduleOnRN(handleSwipeBack)
            return
          }

          if (swipedLeft && canSwipeForward) {
            dragX.set(0)
            scheduleOnRN(handleSwipeForward)
            return
          }

          const settleDuration = isReducedMotionSV.get()
            ? REDUCED_DURATION_MS
            : BOOK_MOTION.durationMs
          dragX.set(
            withTiming(0, {
              duration: settleDuration,
              easing: BOOK_EASING,
            }),
          )
        })
        .onFinalize((_event, success) => {
          isEdgeSwipeActive.set(false)
          if (!endHandledSV.get() || !success) {
            dragX.set(0)
          }
        }),
    [
      canSwipeBack,
      canSwipeForward,
      dragX,
      endHandledSV,
      handleSwipeBack,
      handleSwipeForward,
      isEdgeSwipeActive,
      isReducedMotionSV,
      pageWidth,
      reducedMotion,
    ],
  )

  const pageAnimatedStyle = useAnimatedStyle(() => {
    if (isReducedMotionSV.get()) {
      return {
        opacity: pageProgress.value,
        transform: [{ translateX: 0 }, { scale: 1 }],
      }
    }

    const progress = pageProgress.value
    const dragOffset = dragX.value

    if (progress >= 0.999 && Math.abs(dragOffset) < 0.5) {
      return {
        opacity: 1,
        transform: [{ translateX: 0 }, { scale: 1 }],
      }
    }

    const remaining = 1 - progress
    const dragRatio = pageWidth > 0 ? clamp(dragOffset / pageWidth, -1, 1) : 0

    const routeTranslateX = transitionSign.value * remaining * pageWidth
    const routeRotateYDeg =
      transitionSign.value * remaining * BOOK_MOTION.incomingRotateYDeg
    const dragRotateYDeg =
      dragRatio * Math.abs(BOOK_MOTION.incomingRotateYDeg)

    const scaleFloor = BOOK_MOTION.underlayMinScale
    const routeScale = scaleFloor + progress * (1 - scaleFloor)
    const dragScale = 1 - Math.abs(dragRatio) * (1 - scaleFloor)

    return {
      transform: [
        { perspective: BOOK_MOTION.perspective },
        { translateX: routeTranslateX + dragOffset },
        { rotateY: `${routeRotateYDeg + dragRotateYDeg}deg` },
        { scale: routeScale * dragScale },
      ],
    }
  }, [pageWidth])

  const spineShadowAnimatedStyle = useAnimatedStyle(() => {
    if (isReducedMotionSV.get()) {
      return { opacity: 0 }
    }

    const progress = pageProgress.value
    const dragRatio = pageWidth > 0 ? Math.abs(dragX.value / pageWidth) : 0
    if (progress >= 0.999 && dragRatio < 0.001) {
      return { opacity: 0 }
    }

    const turnShadow =
      Math.sin(Math.PI * progress) * BOOK_MOTION.spineShadowMaxOpacity
    const dragShadow = dragRatio * BOOK_MOTION.spineShadowMaxOpacity

    return {
      opacity: Math.max(turnShadow, dragShadow),
    }
  }, [pageWidth])

  return (
    <GestureDetector gesture={panGesture}>
      <View style={styles.stage} onLayout={handleStageLayout}>
        <Animated.View style={[styles.pageSurface, pageAnimatedStyle]}>
          {children}
          <Animated.View
            pointerEvents="none"
            style={[styles.spineShadow, spineShadowAnimatedStyle]}
          />
        </Animated.View>
      </View>
    </GestureDetector>
  )
}

const styles = StyleSheet.create({
  stage: {
    flex: 1,
    width: '100%',
    backgroundColor: KITSUNE_COLORS.washiCream,
    overflow: 'hidden',
  },
  pageSurface: {
    flex: 1,
    width: '100%',
    backgroundColor: KITSUNE_COLORS.washiCream,
  },
  spineShadow: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    backgroundColor: KITSUNE_COLORS.plumInk,
  },
})
