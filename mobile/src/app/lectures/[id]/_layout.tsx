import React from 'react'
import { StyleSheet, View } from 'react-native'
import { Stack } from 'expo-router'
import { BookPagePager } from '../../../components/navigation/BookPagePager'
import { KITSUNE_COLORS } from '../../../theme/tokens'

export default function LectureLayout() {
  return (
    <View style={styles.container}>
      <BookPagePager animateOnMount>
        <Stack
          screenOptions={{
            headerShown: false,
            contentStyle: {
              flex: 1,
              backgroundColor: KITSUNE_COLORS.washiCream,
            },
            animation: 'none',
          }}
        />
      </BookPagePager>
    </View>
  )
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    width: '100%',
    backgroundColor: KITSUNE_COLORS.washiCream,
  },
})
