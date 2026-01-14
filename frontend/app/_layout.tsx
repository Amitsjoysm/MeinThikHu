import { Stack } from 'expo-router';
import { AuthProvider } from '../contexts/AuthContext';
import { useEffect, useRef } from 'react';
import React from 'react';
import { registerForPushNotificationsAsync, setupNotificationListeners, setBadgeCount } from '../utils/notifications';
import * as Notifications from 'expo-notifications';
import { Alert } from 'react-native';

export default function RootLayout() {
  const notificationListener = useRef<any>();
  const responseListener = useRef<any>();

  useEffect(() => {
    // Register for push notifications
    registerForPushNotificationsAsync();

    // Setup notification listeners
    const cleanup = setupNotificationListeners(
      // Handle notification received while app is foregrounded
      (notification) => {
        console.log('Notification received in foreground:', notification);
        const data = notification.request.content.data;
        
        if (data?.type === 'overdue_alert' || data?.type === 'manual_alert') {
          // Show alert for safety notifications
          Alert.alert(
            notification.request.content.title || 'Safety Alert',
            notification.request.content.body || 'Check on your contact',
            [{ text: 'OK' }]
          );
        }
      },
      // Handle notification response (user tapped on notification)
      (response) => {
        console.log('Notification tapped:', response);
        const data = response.notification.request.content.data;
        
        // You can navigate to specific screens based on notification data
        // For now, just log it
        console.log('Notification data:', data);
      }
    );

    // Clear badge count on app start
    setBadgeCount(0);

    return cleanup;
  }, []);

  return (
    <AuthProvider>
      <Stack screenOptions={{ headerShown: false }}>
        <Stack.Screen name="index" />
        <Stack.Screen name="(tabs)" />
      </Stack>
    </AuthProvider>
  );
}
