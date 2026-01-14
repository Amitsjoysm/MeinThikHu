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
  Modal,
  KeyboardAvoidingView,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../../contexts/AuthContext';
import axios from 'axios';
import Constants from 'expo-constants';

const API_URL = Constants.expoConfig?.extra?.EXPO_PUBLIC_BACKEND_URL || process.env.EXPO_PUBLIC_BACKEND_URL;

interface Contact {
  contact_id: string;
  name: string;
  phone: string;
  whatsapp?: string;
  priority: number;
}

export default function ContactsScreen() {
  const { user } = useAuth();
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [loading, setLoading] = useState(true);
  const [modalVisible, setModalVisible] = useState(false);
  const [saving, setSaving] = useState(false);
  
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [whatsapp, setWhatsapp] = useState('');

  useEffect(() => {
    loadContacts();
  }, []);

  const loadContacts = async () => {
    try {
      const response = await axios.get(`${API_URL}/api/contacts/${user?.user_id}`);
      setContacts(response.data.contacts);
    } catch (error) {
      console.error('Error loading contacts:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleAddContact = async () => {
    if (!name || !phone) {
      Alert.alert('Error', 'Please fill in all required fields');
      return;
    }

    if (phone.length < 10) {
      Alert.alert('Error', 'Please enter a valid phone number');
      return;
    }

    setSaving(true);
    try {
      const formattedPhone = phone.startsWith('+91') ? phone : `+91${phone}`;
      const formattedWhatsapp = whatsapp
        ? whatsapp.startsWith('+91')
          ? whatsapp
          : `+91${whatsapp}`
        : null;

      await axios.post(`${API_URL}/api/contacts`, {
        user_id: user?.user_id,
        name,
        phone: formattedPhone,
        whatsapp: formattedWhatsapp,
        priority: contacts.length + 1,
      });

      setModalVisible(false);
      setName('');
      setPhone('');
      setWhatsapp('');
      loadContacts();
      Alert.alert('Success', 'Contact added successfully');
    } catch (error: any) {
      const message = error.response?.data?.detail || 'Failed to add contact';
      Alert.alert('Error', message);
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteContact = (contactId: string, contactName: string) => {
    Alert.alert(
      'Delete Contact',
      `Are you sure you want to delete ${contactName}?`,
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Delete',
          style: 'destructive',
          onPress: async () => {
            try {
              await axios.delete(`${API_URL}/api/contacts/${contactId}`);
              loadContacts();
              Alert.alert('Success', 'Contact deleted');
            } catch (error) {
              Alert.alert('Error', 'Failed to delete contact');
            }
          },
        },
      ]
    );
  };

  const getPriorityColor = (index: number) => {
    const colors = ['#FF9933', '#FFFFFF', '#138808'];
    return colors[index] || '#FF9933';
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

        <View style={styles.header}>
          <Text style={styles.title}>Emergency Contacts</Text>
          <Text style={styles.subtitle}>
            Add up to 3 contacts who will be notified if you miss a check-in
          </Text>
        </View>

        {contacts.length === 0 ? (
          <View style={styles.emptyState}>
            <View style={styles.emptyIconContainer}>
              <Ionicons name="people-outline" size={64} color="#FF9933" />
            </View>
            <Text style={styles.emptyText}>No contacts added yet</Text>
            <Text style={styles.emptySubtext}>
              Add your trusted contacts who should be alerted if something happens
            </Text>
          </View>
        ) : (
          <View style={styles.contactsList}>
            {contacts.map((contact, index) => (
              <View key={contact.contact_id} style={[
                styles.contactCard,
                { borderLeftColor: getPriorityColor(index), borderLeftWidth: 4 }
              ]}>
                <View style={styles.contactHeader}>
                  <View style={[styles.priorityBadge, { backgroundColor: getPriorityColor(index) }]}>
                    <Text style={[styles.priorityText, { color: index === 1 ? '#000' : '#fff' }]}>#{index + 1}</Text>
                  </View>
                  <TouchableOpacity
                    onPress={() => handleDeleteContact(contact.contact_id, contact.name)}
                  >
                    <Ionicons name="trash-outline" size={24} color="#f44336" />
                  </TouchableOpacity>
                </View>
                
                <View style={styles.contactInfo}>
                  <View style={[styles.contactIconContainer, { backgroundColor: `${getPriorityColor(index)}20` }]}>
                    <Ionicons name="person" size={24} color={getPriorityColor(index)} />
                  </View>
                  <View style={styles.contactDetails}>
                    <Text style={styles.contactName}>{contact.name}</Text>
                    <Text style={styles.contactPhone}>{contact.phone}</Text>
                    {contact.whatsapp && (
                      <View style={styles.whatsappBadge}>
                        <Ionicons name="logo-whatsapp" size={16} color="#25D366" />
                        <Text style={styles.whatsappText}>WhatsApp enabled</Text>
                      </View>
                    )}
                  </View>
                </View>
              </View>
            ))}
          </View>
        )}

        {contacts.length < 3 && (
          <TouchableOpacity
            style={styles.addButton}
            onPress={() => setModalVisible(true)}
          >
            <Ionicons name="add-circle" size={24} color="#fff" />
            <Text style={styles.addButtonText}>Add Contact</Text>
          </TouchableOpacity>
        )}

        {contacts.length === 3 && (
          <View style={styles.limitWarning}>
            <Ionicons name="information-circle" size={20} color="#FF9933" />
            <Text style={styles.limitText}>Maximum 3 contacts reached</Text>
          </View>
        )}
      </ScrollView>

      <Modal
        visible={modalVisible}
        animationType="slide"
        transparent={true}
        onRequestClose={() => setModalVisible(false)}
      >
        <KeyboardAvoidingView
          behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
          style={styles.modalOverlay}
        >
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Add Emergency Contact</Text>
              <TouchableOpacity onPress={() => setModalVisible(false)}>
                <Ionicons name="close" size={28} color="#fff" />
              </TouchableOpacity>
            </View>

            <View style={styles.form}>
              <Text style={styles.label}>Name *</Text>
              <TextInput
                style={styles.input}
                placeholder="John Doe"
                placeholderTextColor="#666"
                value={name}
                onChangeText={setName}
              />

              <Text style={styles.label}>Phone Number *</Text>
              <View style={styles.phoneInputContainer}>
                <Text style={styles.countryCode}>+91</Text>
                <TextInput
                  style={styles.phoneInput}
                  placeholder="9876543210"
                  placeholderTextColor="#666"
                  keyboardType="phone-pad"
                  maxLength={10}
                  value={phone}
                  onChangeText={setPhone}
                />
              </View>

              <Text style={styles.label}>WhatsApp Number (Optional)</Text>
              <View style={styles.phoneInputContainer}>
                <Text style={styles.countryCode}>+91</Text>
                <TextInput
                  style={styles.phoneInput}
                  placeholder="9876543210"
                  placeholderTextColor="#666"
                  keyboardType="phone-pad"
                  maxLength={10}
                  value={whatsapp}
                  onChangeText={setWhatsapp}
                />
              </View>

              <TouchableOpacity
                style={[styles.saveButton, saving && styles.buttonDisabled]}
                onPress={handleAddContact}
                disabled={saving}
              >
                {saving ? (
                  <ActivityIndicator color="#fff" />
                ) : (
                  <Text style={styles.saveButtonText}>Save Contact</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </KeyboardAvoidingView>
      </Modal>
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
  header: {
    marginBottom: 24,
  },
  title: {
    fontSize: 32,
    fontWeight: 'bold',
    color: '#fff',
    marginBottom: 8,
  },
  subtitle: {
    fontSize: 14,
    color: '#888',
    lineHeight: 20,
  },
  emptyState: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 64,
  },
  emptyIconContainer: {
    backgroundColor: 'rgba(255, 153, 51, 0.1)',
    borderRadius: 50,
    padding: 24,
    marginBottom: 16,
  },
  emptyText: {
    fontSize: 20,
    color: '#fff',
    marginTop: 16,
    fontWeight: '600',
  },
  emptySubtext: {
    fontSize: 14,
    color: '#666',
    textAlign: 'center',
    marginTop: 8,
    paddingHorizontal: 32,
    lineHeight: 20,
  },
  contactsList: {
    marginBottom: 16,
  },
  contactCard: {
    backgroundColor: 'rgba(26, 26, 26, 0.8)',
    borderRadius: 16,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: 'rgba(255, 153, 51, 0.2)',
    shadowColor: '#FF9933',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 8,
    elevation: 4,
  },
  contactHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  priorityBadge: {
    borderRadius: 12,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },
  priorityText: {
    fontSize: 12,
    fontWeight: 'bold',
  },
  contactInfo: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  contactIconContainer: {
    width: 48,
    height: 48,
    borderRadius: 24,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  contactDetails: {
    flex: 1,
  },
  contactName: {
    fontSize: 18,
    fontWeight: '600',
    color: '#fff',
  },
  contactPhone: {
    fontSize: 14,
    color: '#888',
    marginTop: 4,
  },
  whatsappBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 8,
  },
  whatsappText: {
    fontSize: 12,
    color: '#25D366',
    marginLeft: 4,
  },
  addButton: {
    backgroundColor: '#FF9933',
    borderRadius: 16,
    padding: 20,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: '#FF9933',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
    elevation: 6,
  },
  addButtonText: {
    color: '#fff',
    fontSize: 18,
    fontWeight: '700',
    marginLeft: 8,
  },
  limitWarning: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 16,
    backgroundColor: 'rgba(26, 26, 26, 0.6)',
    borderRadius: 12,
    borderWidth: 1,
    borderColor: 'rgba(255, 153, 51, 0.3)',
  },
  limitText: {
    color: '#FF9933',
    marginLeft: 8,
    fontSize: 14,
    fontWeight: '600',
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0, 0, 0, 0.9)',
    justifyContent: 'flex-end',
  },
  modalContent: {
    backgroundColor: '#0a0a0a',
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    paddingTop: 24,
    paddingBottom: 48,
    paddingHorizontal: 24,
    borderTopWidth: 4,
    borderTopColor: '#FF9933',
  },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 24,
  },
  modalTitle: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#fff',
  },
  form: {
    width: '100%',
  },
  label: {
    fontSize: 16,
    color: '#fff',
    marginBottom: 8,
    marginTop: 16,
    fontWeight: '500',
  },
  input: {
    backgroundColor: '#1a1a1a',
    borderRadius: 12,
    padding: 16,
    fontSize: 16,
    color: '#fff',
    borderWidth: 1,
    borderColor: 'rgba(255, 153, 51, 0.2)',
  },
  phoneInputContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#1a1a1a',
    borderRadius: 12,
    paddingHorizontal: 16,
    borderWidth: 1,
    borderColor: 'rgba(255, 153, 51, 0.2)',
  },
  countryCode: {
    fontSize: 16,
    color: '#FF9933',
    marginRight: 8,
    fontWeight: '600',
  },
  phoneInput: {
    flex: 1,
    padding: 16,
    fontSize: 16,
    color: '#fff',
  },
  saveButton: {
    backgroundColor: '#FF9933',
    borderRadius: 12,
    padding: 18,
    alignItems: 'center',
    marginTop: 24,
    shadowColor: '#FF9933',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
    elevation: 6,
  },
  buttonDisabled: {
    opacity: 0.6,
  },
  saveButtonText: {
    color: '#fff',
    fontSize: 18,
    fontWeight: '700',
  },
});
