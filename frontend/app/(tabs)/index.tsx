import { useState, useEffect } from 'react';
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
    if (status.status === 'never_checked_in') return '#FF9933';
    return '#138808';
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
        <ActivityIndicator size="large" color="#FF9933" />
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
            tintColor="#FF9933"
          />
        }
      >
        {/* Tricolor Header Bar */}
        <View style={styles.tricolorHeader}>
          <View style={[styles.tricolorStripe, { backgroundColor: '#FF9933' }]} />
          <View style={[styles.tricolorStripe, { backgroundColor: '#FFFFFF' }]} />
          <View style={[styles.tricolorStripe, { backgroundColor: '#138808' }]} />
        </View>

        <View style={styles.header}>
          <Text style={styles.greeting}>Namaste, {user?.name || 'User'}!</Text>
          <Text style={styles.phone}>{user?.phone}</Text>
        </View>

        <View style={[styles.statusCard, { borderColor: getStatusColor() }]}>
          <View style={[styles.statusIconContainer, { backgroundColor: `${getStatusColor()}15` }]}>
            <Ionicons name="heart-circle" size={64} color={getStatusColor()} />
          </View>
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
              <Text style={styles.checkInText}>Mein Theek hu!</Text>
            </>
          )}
        </TouchableOpacity>

        {status?.last_checkin && (
          <View style={styles.infoCard}>
            <View style={styles.infoHeader}>
              <Ionicons name="time" size={20} color="#FF9933" />
              <Text style={styles.infoLabel}>Last Check-in</Text>
            </View>
            <Text style={styles.infoValue}>
              {formatDistanceToNow(new Date(status.last_checkin), { addSuffix: true })}
            </Text>
          </View>
        )}

        <View style={styles.featuresCard}>
          <Text style={styles.featuresTitle}>How it works</Text>
          <View style={styles.featuresList}>
            <View style={styles.feature}>
              <View style={[styles.featureIcon, { backgroundColor: 'rgba(255, 153, 51, 0.1)' }]}>
                <Ionicons name="notifications" size={24} color="#FF9933" />
              </View>
              <Text style={styles.featureText}>
                We'll remind you to check in regularly
              </Text>
            </View>
            <View style={styles.feature}>
              <View style={[styles.featureIcon, { backgroundColor: 'rgba(255, 255, 255, 0.05)' }]}>
                <Ionicons name="alert-circle" size={24} color="#fff" />
              </View>
              <Text style={styles.featureText}>
                If you miss check-in, we'll alert your contacts
              </Text>
            </View>
            <View style={styles.feature}>
              <View style={[styles.featureIcon, { backgroundColor: 'rgba(19, 136, 8, 0.1)' }]}>
                <Ionicons name="location" size={24} color="#138808" />
              </View>
              <Text style={styles.featureText}>
                Your location is shared only during alerts
              </Text>
            </View>
          </View>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0a0a0a',
  },
  scrollContent: {
    padding: 24,
  },
  tricolorHeader: {
    flexDirection: 'row',
    height: 6,
    borderRadius: 8,
    overflow: 'hidden',
    marginBottom: 24,
  },
  tricolorStripe: {
    flex: 1,
    height: '100%',
  },
  header: {
    marginBottom: 32,
  },
  greeting: {
    fontSize: 32,
    fontWeight: 'bold',
    color: '#fff',
  },
  phone: {
    fontSize: 16,
    color: '#666',
    marginTop: 4,
  },
  statusCard: {
    backgroundColor: 'rgba(26, 26, 26, 0.8)',
    borderRadius: 20,
    padding: 32,
    alignItems: 'center',
    marginBottom: 24,
    borderWidth: 2,
    shadowColor: '#FF9933',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.2,
    shadowRadius: 12,
    elevation: 8,
  },
  statusIconContainer: {
    borderRadius: 50,
    padding: 16,
    marginBottom: 16,
  },
  statusText: {
    fontSize: 28,
    fontWeight: 'bold',
    marginTop: 8,
  },
  timeText: {
    fontSize: 16,
    color: '#888',
    marginTop: 8,
  },
  checkInButton: {
    backgroundColor: '#138808',
    borderRadius: 16,
    padding: 24,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 24,
    shadowColor: '#138808',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.4,
    shadowRadius: 8,
    elevation: 6,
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
    backgroundColor: 'rgba(26, 26, 26, 0.6)',
    borderRadius: 16,
    padding: 20,
    marginBottom: 24,
    borderWidth: 1,
    borderColor: 'rgba(255, 153, 51, 0.2)',
  },
  infoHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
  },
  infoLabel: {
    fontSize: 14,
    color: '#888',
    marginLeft: 8,
    fontWeight: '600',
  },
  infoValue: {
    fontSize: 18,
    color: '#fff',
    fontWeight: '600',
  },
  featuresCard: {
    backgroundColor: 'rgba(26, 26, 26, 0.6)',
    borderRadius: 16,
    padding: 24,
    borderWidth: 1,
    borderColor: 'rgba(255, 153, 51, 0.1)',
  },
  featuresTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: '#fff',
    marginBottom: 20,
  },
  featuresList: {
    gap: 16,
  },
  feature: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  featureIcon: {
    width: 48,
    height: 48,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 16,
  },
  featureText: {
    flex: 1,
    fontSize: 14,
    color: '#ccc',
    lineHeight: 20,
  },
});
