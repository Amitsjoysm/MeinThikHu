import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Dimensions,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../contexts/AuthContext';
import axios from 'axios';
import Constants from 'expo-constants';
import { format, startOfMonth, endOfMonth, eachDayOfInterval, isSameDay, isToday, isFuture, addMonths, subMonths } from 'date-fns';

const API_URL = Constants.expoConfig?.extra?.EXPO_PUBLIC_BACKEND_URL || process.env.EXPO_PUBLIC_BACKEND_URL;
const { width } = Dimensions.get('window');
const DAY_WIDTH = (width - 48) / 7;

interface CheckIn {
  checkin_id: string;
  user_id: string;
  timestamp: string;
  location?: any;
  address?: string;
  status: string;
}

export default function CalendarScreen() {
  const { user } = useAuth();
  const [currentMonth, setCurrentMonth] = useState(new Date());
  const [checkins, setCheckins] = useState<CheckIn[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [selectedDate, setSelectedDate] = useState<Date | null>(null);
  const [viewMode, setViewMode] = useState<'calendar' | 'list'>('calendar');

  useEffect(() => {
    if (user) {
      loadCheckins();
    }
  }, [user]);

  const loadCheckins = async () => {
    try {
      const response = await axios.get(`${API_URL}/api/checkin/history/${user?.user_id}?limit=100`);
      setCheckins(response.data.checkins || []);
    } catch (error) {
      console.error('Error loading check-ins:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const onRefresh = () => {
    setRefreshing(true);
    loadCheckins();
  };

  const getDaysInMonth = () => {
    const start = startOfMonth(currentMonth);
    const end = endOfMonth(currentMonth);
    return eachDayOfInterval({ start, end });
  };

  const getCheckinsForDate = (date: Date) => {
    return checkins.filter(checkin => 
      isSameDay(new Date(checkin.timestamp), date)
    );
  };

  const hasCheckinOnDate = (date: Date) => {
    return getCheckinsForDate(date).length > 0;
  };

  const renderCalendarDay = (date: Date) => {
    const hasCheckin = hasCheckinOnDate(date);
    const isSelected = selectedDate && isSameDay(date, selectedDate);
    const isTodayDate = isToday(date);
    const isFutureDate = isFuture(date) && !isTodayDate;

    return (
      <TouchableOpacity
        key={date.toISOString()}
        style={[
          styles.dayCell,
          { width: DAY_WIDTH, height: DAY_WIDTH },
          isSelected && styles.selectedDay,
          isTodayDate && styles.today,
        ]}
        onPress={() => setSelectedDate(date)}
        disabled={isFutureDate}
      >
        <Text
          style={[
            styles.dayText,
            isFutureDate && styles.futureDayText,
            isSelected && styles.selectedDayText,
            isTodayDate && styles.todayText,
          ]}
        >
          {format(date, 'd')}
        </Text>
        {hasCheckin && (
          <View style={styles.checkinDot} />
        )}
      </TouchableOpacity>
    );
  };

  const renderCalendarView = () => {
    const days = getDaysInMonth();
    const firstDayOfMonth = days[0].getDay();
    const paddingDays = Array(firstDayOfMonth).fill(null);

    return (
      <View style={styles.calendarContainer}>
        <View style={styles.monthHeader}>
          <TouchableOpacity
            onPress={() => setCurrentMonth(subMonths(currentMonth, 1))}
            style={styles.monthButton}
          >
            <Ionicons name="chevron-back" size={24} color="#FF9933" />
          </TouchableOpacity>
          <Text style={styles.monthTitle}>
            {format(currentMonth, 'MMMM yyyy')}
          </Text>
          <TouchableOpacity
            onPress={() => setCurrentMonth(addMonths(currentMonth, 1))}
            style={styles.monthButton}
            disabled={isFuture(addMonths(currentMonth, 1))}
          >
            <Ionicons name="chevron-forward" size={24} color="#FF9933" />
          </TouchableOpacity>
        </View>

        <View style={styles.weekDaysRow}>
          {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((day) => (
            <View key={day} style={[styles.weekDayCell, { width: DAY_WIDTH }]}>
              <Text style={styles.weekDayText}>{day}</Text>
            </View>
          ))}
        </View>

        <View style={styles.daysGrid}>
          {paddingDays.map((_, index) => (
            <View key={`padding-${index}`} style={[styles.dayCell, { width: DAY_WIDTH, height: DAY_WIDTH }]} />
          ))}
          {days.map(renderCalendarDay)}
        </View>

        {selectedDate && (
          <View style={styles.selectedDateDetails}>
            <View style={styles.detailsHeader}>
              <Ionicons name="calendar" size={20} color="#FF9933" />
              <Text style={styles.detailsTitle}>
                {format(selectedDate, 'MMMM d, yyyy')}
              </Text>
            </View>
            {getCheckinsForDate(selectedDate).map((checkin) => (
              <View key={checkin.checkin_id} style={styles.checkinCard}>
                <View style={styles.checkinTime}>
                  <Ionicons name="time" size={16} color="#138808" />
                  <Text style={styles.checkinTimeText}>
                    {format(new Date(checkin.timestamp), 'h:mm a')}
                  </Text>
                </View>
                {checkin.address && (
                  <View style={styles.checkinLocation}>
                    <Ionicons name="location" size={16} color="#666" />
                    <Text style={styles.checkinLocationText} numberOfLines={2}>
                      {checkin.address}
                    </Text>
                  </View>
                )}
              </View>
            ))}
            {getCheckinsForDate(selectedDate).length === 0 && (
              <Text style={styles.noCheckinText}>No check-in on this date</Text>
            )}
          </View>
        )}
      </View>
    );
  };

  const renderListView = () => {
    if (checkins.length === 0) {
      return (
        <View style={styles.emptyState}>
          <Ionicons name="calendar-outline" size={64} color="#666" />
          <Text style={styles.emptyStateText}>No check-ins yet</Text>
          <Text style={styles.emptyStateSubtext}>Your check-in history will appear here</Text>
        </View>
      );
    }

    return (
      <View style={styles.listContainer}>
        {checkins.map((checkin) => (
          <View key={checkin.checkin_id} style={styles.listItemCard}>
            <View style={styles.listItemHeader}>
              <View style={styles.listItemIconContainer}>
                <Ionicons name="checkmark-circle" size={24} color="#138808" />
              </View>
              <View style={styles.listItemInfo}>
                <Text style={styles.listItemDate}>
                  {format(new Date(checkin.timestamp), 'MMMM d, yyyy')}
                </Text>
                <Text style={styles.listItemTime}>
                  {format(new Date(checkin.timestamp), 'h:mm a')}
                </Text>
              </View>
            </View>
            {checkin.address && (
              <View style={styles.listItemLocation}>
                <Ionicons name="location" size={16} color="#666" />
                <Text style={styles.listItemLocationText} numberOfLines={2}>
                  {checkin.address}
                </Text>
              </View>
            )}
          </View>
        ))}
      </View>
    );
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color="#FF9933" />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>Check-in History</Text>
        <View style={styles.viewModeToggle}>
          <TouchableOpacity
            style={[
              styles.toggleButton,
              viewMode === 'calendar' && styles.toggleButtonActive,
            ]}
            onPress={() => setViewMode('calendar')}
          >
            <Ionicons
              name="calendar"
              size={20}
              color={viewMode === 'calendar' ? '#fff' : '#666'}
            />
          </TouchableOpacity>
          <TouchableOpacity
            style={[
              styles.toggleButton,
              viewMode === 'list' && styles.toggleButtonActive,
            ]}
            onPress={() => setViewMode('list')}
          >
            <Ionicons
              name="list"
              size={20}
              color={viewMode === 'list' ? '#fff' : '#666'}
            />
          </TouchableOpacity>
        </View>
      </View>

      <ScrollView
        style={styles.scrollView}
        contentContainerStyle={styles.scrollContent}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={onRefresh}
            tintColor="#FF9933"
          />
        }
      >
        {viewMode === 'calendar' ? renderCalendarView() : renderListView()}

        <View style={styles.statsCard}>
          <Text style={styles.statsTitle}>Statistics</Text>
          <View style={styles.statsGrid}>
            <View style={styles.statItem}>
              <Text style={styles.statValue}>{checkins.length}</Text>
              <Text style={styles.statLabel}>Total Check-ins</Text>
            </View>
            <View style={styles.statItem}>
              <Text style={styles.statValue}>
                {checkins.filter(c => 
                  new Date(c.timestamp).getMonth() === new Date().getMonth()
                ).length}
              </Text>
              <Text style={styles.statLabel}>This Month</Text>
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
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 24,
    paddingVertical: 16,
    borderBottomWidth: 1,
    borderBottomColor: 'rgba(255, 153, 51, 0.1)',
  },
  headerTitle: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#fff',
  },
  viewModeToggle: {
    flexDirection: 'row',
    backgroundColor: 'rgba(26, 26, 26, 0.8)',
    borderRadius: 8,
    padding: 4,
  },
  toggleButton: {
    padding: 8,
    borderRadius: 6,
  },
  toggleButtonActive: {
    backgroundColor: '#FF9933',
  },
  scrollView: {
    flex: 1,
  },
  scrollContent: {
    padding: 24,
  },
  calendarContainer: {
    backgroundColor: 'rgba(26, 26, 26, 0.6)',
    borderRadius: 16,
    padding: 16,
    marginBottom: 24,
    borderWidth: 1,
    borderColor: 'rgba(255, 153, 51, 0.2)',
  },
  monthHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 24,
  },
  monthButton: {
    padding: 8,
  },
  monthTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: '#fff',
  },
  weekDaysRow: {
    flexDirection: 'row',
    marginBottom: 8,
  },
  weekDayCell: {
    alignItems: 'center',
    paddingVertical: 8,
  },
  weekDayText: {
    fontSize: 12,
    fontWeight: '600',
    color: '#888',
  },
  daysGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
  },
  dayCell: {
    justifyContent: 'center',
    alignItems: 'center',
    marginVertical: 2,
    borderRadius: 8,
  },
  dayText: {
    fontSize: 16,
    color: '#ccc',
  },
  futureDayText: {
    color: '#444',
  },
  selectedDay: {
    backgroundColor: 'rgba(255, 153, 51, 0.2)',
    borderWidth: 2,
    borderColor: '#FF9933',
  },
  selectedDayText: {
    color: '#FF9933',
    fontWeight: 'bold',
  },
  today: {
    borderWidth: 2,
    borderColor: '#138808',
  },
  todayText: {
    color: '#138808',
    fontWeight: 'bold',
  },
  checkinDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: '#138808',
    position: 'absolute',
    bottom: 4,
  },
  selectedDateDetails: {
    marginTop: 24,
    paddingTop: 24,
    borderTopWidth: 1,
    borderTopColor: 'rgba(255, 153, 51, 0.2)',
  },
  detailsHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 16,
  },
  detailsTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: '#fff',
    marginLeft: 8,
  },
  checkinCard: {
    backgroundColor: 'rgba(19, 136, 8, 0.1)',
    borderRadius: 12,
    padding: 12,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: 'rgba(19, 136, 8, 0.3)',
  },
  checkinTime: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
  },
  checkinTimeText: {
    fontSize: 14,
    fontWeight: '600',
    color: '#138808',
    marginLeft: 6,
  },
  checkinLocation: {
    flexDirection: 'row',
    alignItems: 'flex-start',
  },
  checkinLocationText: {
    flex: 1,
    fontSize: 13,
    color: '#999',
    marginLeft: 6,
  },
  noCheckinText: {
    fontSize: 14,
    color: '#666',
    textAlign: 'center',
    paddingVertical: 16,
  },
  listContainer: {
    marginBottom: 24,
  },
  listItemCard: {
    backgroundColor: 'rgba(26, 26, 26, 0.6)',
    borderRadius: 16,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: 'rgba(255, 153, 51, 0.2)',
  },
  listItemHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  listItemIconContainer: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: 'rgba(19, 136, 8, 0.1)',
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 12,
  },
  listItemInfo: {
    flex: 1,
  },
  listItemDate: {
    fontSize: 16,
    fontWeight: '600',
    color: '#fff',
    marginBottom: 4,
  },
  listItemTime: {
    fontSize: 14,
    color: '#888',
  },
  listItemLocation: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    backgroundColor: 'rgba(255, 255, 255, 0.02)',
    borderRadius: 8,
    padding: 8,
  },
  listItemLocationText: {
    flex: 1,
    fontSize: 13,
    color: '#999',
    marginLeft: 6,
  },
  emptyState: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 80,
  },
  emptyStateText: {
    fontSize: 20,
    fontWeight: '600',
    color: '#666',
    marginTop: 16,
  },
  emptyStateSubtext: {
    fontSize: 14,
    color: '#444',
    marginTop: 8,
  },
  statsCard: {
    backgroundColor: 'rgba(26, 26, 26, 0.6)',
    borderRadius: 16,
    padding: 24,
    borderWidth: 1,
    borderColor: 'rgba(255, 153, 51, 0.1)',
  },
  statsTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: '#fff',
    marginBottom: 16,
  },
  statsGrid: {
    flexDirection: 'row',
    justifyContent: 'space-around',
  },
  statItem: {
    alignItems: 'center',
  },
  statValue: {
    fontSize: 32,
    fontWeight: 'bold',
    color: '#FF9933',
    marginBottom: 8,
  },
  statLabel: {
    fontSize: 14,
    color: '#888',
  },
});
