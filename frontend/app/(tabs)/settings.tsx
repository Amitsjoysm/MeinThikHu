import { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  Alert,
  ActivityIndicator,
  Switch,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../contexts/AuthContext';
import axios from 'axios';
import Constants from 'expo-constants';
import { useRouter } from 'expo-router';

const API_URL = Constants.expoConfig?.extra?.EXPO_PUBLIC_BACKEND_URL || process.env.EXPO_PUBLIC_BACKEND_URL;

export default function SettingsScreen() {
  const { user, logout, updateUser } = useAuth();
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  
  const [name, setName] = useState(user?.name || '');
  const [checkinInterval, setCheckinInterval] = useState('48');
  const [reminderEnabled, setReminderEnabled] = useState(true);
  const [reminderHours, setReminderHours] = useState('6');

  useEffect(() => {
    loadSettings();
  }, []);

  const loadSettings = async () => {
    try {
      const response = await axios.get(`${API_URL}/api/settings/${user?.user_id}`);
      const settings = response.data.settings;
      
      setCheckinInterval(settings.checkin_interval_hours?.toString() || '48');
      setReminderEnabled(settings.reminder_enabled ?? true);
      setReminderHours(settings.reminder_hours_before?.toString() || '6');
    } catch (error) {
      console.error('Error loading settings:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleSaveProfile = async () => {
    if (!name) {
      Alert.alert('Error', 'Please enter your name');
      return;
    }

    setSaving(true);
    try {
      await updateUser(name);
      Alert.alert('Success', 'Profile updated successfully');
    } catch (error) {
      Alert.alert('Error', 'Failed to update profile');
    } finally {
      setSaving(false);
    }
  };

  const handleSaveSettings = async () => {
    const interval = parseInt(checkinInterval);
    const reminderBefore = parseInt(reminderHours);

    if (isNaN(interval) || interval < 1 || interval > 168) {
      Alert.alert('Error', 'Check-in interval must be between 1 and 168 hours');
      return;
    }

    if (isNaN(reminderBefore) || reminderBefore < 1 || reminderBefore >= interval) {
      Alert.alert('Error', 'Reminder time must be less than check-in interval');
      return;
    }

    setSaving(true);
    try {
      await axios.put(`${API_URL}/api/settings`, {
        user_id: user?.user_id,
        checkin_interval_hours: interval,
        reminder_enabled: reminderEnabled,
        reminder_hours_before: reminderBefore,
      });
      Alert.alert('Success', 'Settings saved successfully');
    } catch (error) {
      Alert.alert('Error', 'Failed to save settings');
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = () => {
    Alert.alert(
      'Logout',
      'Are you sure you want to logout?',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Logout',
          style: 'destructive',
          onPress: async () => {
            await logout();
            router.replace('/');
          },
        },
      ]
    );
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
      <ScrollView style={styles.content}>
        {/* Tricolor Header Bar */}
        <View style={styles.tricolorHeader}>
          <View style={[styles.tricolorStripe, { backgroundColor: '#FF9933' }]} />
          <View style={[styles.tricolorStripe, { backgroundColor: '#FFFFFF' }]} />
          <View style={[styles.tricolorStripe, { backgroundColor: '#138808' }]} />
        </View>

        <Text style={styles.title}>Settings</Text>

        {/* Profile Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Ionicons name="person-circle" size={24} color="#FF9933" />
            <Text style={styles.sectionTitle}>Profile</Text>
          </View>
          
          <View style={styles.card}>
            <Text style={styles.label}>Phone Number</Text>
            <Text style={styles.value}>{user?.phone}</Text>
          </View>

          <View style={styles.card}>
            <Text style={styles.label}>Your Name</Text>
            <TextInput
              style={styles.input}
              placeholder="Enter your name"
              placeholderTextColor="#666"
              value={name}
              onChangeText={setName}
            />
            <TouchableOpacity
              style={[styles.smallButton, saving && styles.buttonDisabled]}
              onPress={handleSaveProfile}
              disabled={saving}
            >
              {saving ? (
                <ActivityIndicator color="#fff" size="small" />
              ) : (
                <Text style={styles.smallButtonText}>Save</Text>
              )}
            </TouchableOpacity>
          </View>
        </View>

        {/* Check-in Settings */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Ionicons name="time" size={24} color="#FFFFFF" />
            <Text style={styles.sectionTitle}>Check-in Settings</Text>
          </View>
          
          <View style={styles.card}>
            <Text style={styles.label}>Check-in Interval (hours)</Text>
            <Text style={styles.helpText}>
              How often you need to check in (1-168 hours)
            </Text>
            <TextInput
              style={styles.input}
              placeholder="48"
              placeholderTextColor="#666"
              keyboardType="number-pad"
              value={checkinInterval}
              onChangeText={setCheckinInterval}
            />
          </View>

          <View style={styles.card}>
            <View style={styles.switchRow}>
              <View style={styles.switchLabel}>
                <Text style={styles.label}>Reminders</Text>
                <Text style={styles.helpText}>
                  Get notified before check-in is due
                </Text>
              </View>
              <Switch
                value={reminderEnabled}
                onValueChange={setReminderEnabled}
                trackColor={{ false: '#767577', true: '#FF9933' }}
                thumbColor={'#fff'}
              />
            </View>
          </View>

          {reminderEnabled && (
            <View style={styles.card}>
              <Text style={styles.label}>Reminder (hours before)</Text>
              <Text style={styles.helpText}>
                When to remind you before check-in is due
              </Text>
              <TextInput
                style={styles.input}
                placeholder="6"
                placeholderTextColor="#666"
                keyboardType="number-pad"
                value={reminderHours}
                onChangeText={setReminderHours}
              />
            </View>
          )}

          <TouchableOpacity
            style={[styles.button, saving && styles.buttonDisabled]}
            onPress={handleSaveSettings}
            disabled={saving}
          >
            {saving ? (
              <ActivityIndicator color="#fff" />
            ) : (
              <Text style={styles.buttonText}>Save Settings</Text>
            )}
          </TouchableOpacity>
        </View>

        {/* About Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Ionicons name="information-circle" size={24} color="#138808" />
            <Text style={styles.sectionTitle}>About</Text>
          </View>
          
          <View style={styles.card}>
            <Text style={styles.label}>Version</Text>
            <Text style={styles.value}>1.0.0</Text>
          </View>

          <View style={styles.card}>
            <Text style={styles.aboutText}>
              <Text style={{ color: '#FF9933', fontWeight: '700' }}>Mein Theek hu</Text> is a safety check-in app that helps you stay connected
              with your loved ones. If you miss a check-in, your emergency contacts
              will be automatically notified.
            </Text>
            <Text style={[styles.aboutText, { marginTop: 12, color: '#FF9933' }]}>
              🇮🇳 Made in India with ❤️
            </Text>
          </View>
        </View>

        {/* Logout Button */}
        <TouchableOpacity style={styles.logoutButton} onPress={handleLogout}>
          <Ionicons name="log-out-outline" size={24} color="#f44336" />
          <Text style={styles.logoutText}>Logout</Text>
        </TouchableOpacity>

        <View style={{ height: 32 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0a0a0a',
  },
  content: {
    flex: 1,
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
  title: {
    fontSize: 32,
    fontWeight: 'bold',
    color: '#fff',
    marginBottom: 32,
  },
  section: {
    marginBottom: 32,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: '#fff',
    marginLeft: 12,
  },
  card: {
    backgroundColor: 'rgba(26, 26, 26, 0.8)',
    borderRadius: 16,
    padding: 20,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: 'rgba(255, 153, 51, 0.2)',
  },
  label: {
    fontSize: 16,
    color: '#fff',
    marginBottom: 4,
    fontWeight: '600',
  },
  value: {
    fontSize: 16,
    color: '#888',
  },
  helpText: {
    fontSize: 12,
    color: '#666',
    marginTop: 4,
    marginBottom: 8,
    lineHeight: 18,
  },
  input: {
    backgroundColor: '#1a1a1a',
    borderRadius: 12,
    padding: 14,
    fontSize: 16,
    color: '#fff',
    marginTop: 8,
    borderWidth: 1,
    borderColor: 'rgba(255, 153, 51, 0.2)',
  },
  switchRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  switchLabel: {
    flex: 1,
  },
  smallButton: {
    backgroundColor: '#FF9933',
    borderRadius: 12,
    padding: 12,
    alignItems: 'center',
    marginTop: 12,
    shadowColor: '#FF9933',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.3,
    shadowRadius: 6,
    elevation: 4,
  },
  smallButtonText: {
    color: '#fff',
    fontSize: 14,
    fontWeight: '700',
  },
  button: {
    backgroundColor: '#138808',
    borderRadius: 16,
    padding: 18,
    alignItems: 'center',
    marginTop: 8,
    shadowColor: '#138808',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
    elevation: 6,
  },
  buttonDisabled: {
    opacity: 0.6,
  },
  buttonText: {
    color: '#fff',
    fontSize: 18,
    fontWeight: '700',
  },
  aboutText: {
    fontSize: 14,
    color: '#ccc',
    lineHeight: 22,
  },
  logoutButton: {
    backgroundColor: 'rgba(244, 67, 54, 0.1)',
    borderRadius: 16,
    padding: 20,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: 'rgba(244, 67, 54, 0.3)',
  },
  logoutText: {
    color: '#f44336',
    fontSize: 18,
    fontWeight: '700',
    marginLeft: 8,
  },
});
