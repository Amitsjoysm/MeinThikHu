import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  ActivityIndicator,
  Alert,
  ScrollView,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../contexts/AuthContext';
import axios from 'axios';
import Constants from 'expo-constants';
import { formatDistanceToNow } from 'date-fns';
import { getCurrentLocation, requestLocationPermission } from '../../utils/location';
import { registerForPushNotificationsAsync, scheduleCheckInReminder } from '../../utils/notifications';

const API_URL = Constants.expoConfig?.extra?.EXPO_PUBLIC_BACKEND_URL || process.env.EXPO_PUBLIC_BACKEND_URL;

export default function HomeScreen() {
  const { user } = useAuth();
  const [checkingIn, setCheckingIn] = useState(false);
  const [status, setStatus] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    if (user) {
      loadCheckInStatus();
    }
  }, [user]);

  const loadCheckInStatus = async () => {
    try {
      const response = await axios.get(`${API_URL}/api/checkin/status/${user?.user_id}`);
      setStatus(response.data);
    } catch (error) {
      console.error('Error loading check-in status:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const handleCheckIn = async () => {
    setCheckingIn(true);
    try {
      // Request location permission
      const hasPermission = await requestLocationPermission();
      
      let location = null;
      if (hasPermission) {
        location = await getCurrentLocation();
      }

      // Get push token
      const pushToken = await registerForPushNotificationsAsync();

      // Perform check-in
      const response = await axios.post(`${API_URL}/api/checkin`, {
        user_id: user?.user_id,
        location,
        push_token: pushToken,
      });

      // Schedule reminder for next check-in
      const hoursUntilNextCheckin = 48; // Default 48 hours
      await scheduleCheckInReminder(hoursUntilNextCheckin - 6); // Remind 6 hours before

      Alert.alert(
        'Check-in Successful!',
        `Next check-in due in ${hoursUntilNextCheckin} hours`,
        [{ text: 'OK' }]
      );

      // Reload status
      loadCheckInStatus();
    } catch (error) {
      console.error('Error checking in:', error);
      Alert.alert('Error', 'Failed to check in. Please try again.');
    } finally {
      setCheckingIn(false);
    }
  };

  const getStatusColor = () => {
    if (!status) return '#666';
    if (status.status === 'overdue') return '#f44336';
    if (status.status === 'never_checked_in') return '#ff9800';
    return '#4CAF50';
  };

  const getStatusText = () => {
    if (!status) return 'Loading...';
    if (status.status === 'overdue') return 'Check-in Overdue!';
    if (status.status === 'never_checked_in') return 'First Check-in';
    return 'All Good!';
  };

  const getTimeRemaining = () => {
    if (!status || !status.next_checkin_due) return null;
    
    const nextDue = new Date(status.next_checkin_due);
    const now = new Date();
    
    if (nextDue < now) {
      return 'Overdue';
    }
    
    return `${Math.round(status.hours_remaining)} hours remaining`;
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <ActivityIndicator size="large" color="#4CAF50" />
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView
        contentContainerStyle={styles.scrollContent}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => {
              setRefreshing(true);
              loadCheckInStatus();
            }}
            tintColor="#4CAF50"
          />
        }
      >
        <View style={styles.header}>
          <Text style={styles.greeting}>Hello, {user?.name || 'User'}!</Text>
          <Text style={styles.phone}>{user?.phone}</Text>
        </View>

        <View style={[styles.statusCard, { borderColor: getStatusColor() }]}>
          <Ionicons name="heart-circle" size={64} color={getStatusColor()} />
          <Text style={[styles.statusText, { color: getStatusColor() }]}>
            {getStatusText()}
          </Text>
          {getTimeRemaining() && (
            <Text style={styles.timeText}>{getTimeRemaining()}</Text>
          )}
        </View>

        <TouchableOpacity
          style={[styles.checkInButton, checkingIn && styles.buttonDisabled]}
          onPress={handleCheckIn}
          disabled={checkingIn}
        >
          {checkingIn ? (
            <ActivityIndicator color="#fff" />
          ) : (
            <>
              <Ionicons name="checkmark-circle" size={32} color="#fff" />
              <Text style={styles.checkInText}>I'm OK!</Text>
            </>
          )}
        </TouchableOpacity>

        {status?.last_checkin && (
          <View style={styles.infoCard}>
            <Text style={styles.infoLabel}>Last Check-in</Text>
            <Text style={styles.infoValue}>
              {formatDistanceToNow(new Date(status.last_checkin), { addSuffix: true })}
            </Text>
          </View>
        )}

        <View style={styles.featuresCard}>
          <Text style={styles.featuresTitle}>How it works</Text>
          <View style={styles.feature}>
            <Ionicons name="notifications" size={24} color="#4CAF50" />
            <Text style={styles.featureText}>
              We'll remind you to check in regularly
            </Text>
          </View>
          <View style={styles.feature}>
            <Ionicons name="alert-circle" size={24} color="#ff9800" />
            <Text style={styles.featureText}>
              If you miss check-in, we'll alert your contacts
            </Text>
          </View>
          <View style={styles.feature}>
            <Ionicons name="location" size={24} color="#2196F3" />
            <Text style={styles.featureText}>
              Your location is shared only during alerts
            </Text>
          </View>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#1a1a1a',
  },
  scrollContent: {
    padding: 24,
  },
  header: {
    marginBottom: 32,
  },
  greeting: {
    fontSize: 28,
    fontWeight: 'bold',
    color: '#fff',
  },
  phone: {
    fontSize: 16,
    color: '#666',
    marginTop: 4,
  },
  statusCard: {
    backgroundColor: '#2a2a2a',
    borderRadius: 16,
    padding: 32,
    alignItems: 'center',
    marginBottom: 24,
    borderWidth: 2,
  },
  statusText: {
    fontSize: 24,
    fontWeight: 'bold',
    marginTop: 16,
  },
  timeText: {
    fontSize: 16,
    color: '#888',
    marginTop: 8,
  },
  checkInButton: {
    backgroundColor: '#4CAF50',
    borderRadius: 16,
    padding: 24,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 24,
  },
  buttonDisabled: {
    opacity: 0.6,
  },
  checkInText: {
    color: '#fff',
    fontSize: 24,
    fontWeight: 'bold',
    marginLeft: 12,
  },
  infoCard: {
    backgroundColor: '#2a2a2a',
    borderRadius: 12,
    padding: 16,
    marginBottom: 24,
  },
  infoLabel: {
    fontSize: 14,
    color: '#888',
    marginBottom: 4,
  },
  infoValue: {
    fontSize: 18,
    color: '#fff',
    fontWeight: '600',
  },
  featuresCard: {
    backgroundColor: '#2a2a2a',
    borderRadius: 12,
    padding: 20,
  },
  featuresTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: '#fff',
    marginBottom: 16,
  },
  feature: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 16,
  },
  featureText: {
    flex: 1,
    fontSize: 14,
    color: '#ccc',
    marginLeft: 12,
  },
});
