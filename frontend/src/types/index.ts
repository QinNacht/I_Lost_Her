export interface User {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  full_name: string;
  is_staff: boolean;
  is_superuser: boolean;
  is_active: boolean;
  role: 'Administrator' | 'Staff' | 'Member';
  date_joined: string | null;
  last_login: string | null;
  student_id: string | null;
  department: string | null;
  year_section: string | null;
  verification_status: StudentVerificationStatus | null;
}

export type StudentVerificationStatus = 'pending' | 'active' | 'rejected' | 'suspended';

export type ItemStatus = 'Unclaimed' | 'Claimed';

export interface Item {
  id: number;
  finder_name: string;
  department: string;
  year_section: string;
  item_name: string;
  item_description: string;
  location_found: string;
  date_received: string;
  consent_given: boolean;
  finder_photo: string | null;
  status: ItemStatus;
  claimant_name: string;
  claimant_id_number: string;
  claimant_year_section: string;
  claimant_department: string;
  claimant_photo: string | null;
  claimant_description: string;
  ownership_verified: boolean;
  date_claimed: string | null;
}

export interface ItemsCounts {
  total: number;
  unclaimed: number;
  claimed: number;
}

export interface ItemsResponse {
  items: Item[];
  departments: string[];
  locations: string[];
  status_choices: ItemStatus[];
  counts: ItemsCounts;
}

export interface AnalyticsSummary {
  total_items: number;
  unclaimed_items: number;
  claimed_items: number;
  claim_rate: number;
  verified_claims: number;
  consent_rate: number;
  items_with_photos: number;
  avg_days_to_claim: number | null;
}

export interface DepartmentStat {
  department: string;
  total: number;
  unclaimed: number;
  claimed: number;
}

export interface LocationStat {
  location: string;
  total: number;
  unclaimed: number;
  claimed: number;
}

export interface MonthlyTrendStat {
  month: string;
  received: number;
  claimed: number;
}

export interface AnalyticsResponse {
  summary: AnalyticsSummary;
  by_department: DepartmentStat[];
  by_location: LocationStat[];
  monthly_trend: MonthlyTrendStat[];
  recent_activity: Item[];
}

export interface NotificationItem {
  id: string;
  item_id: number;
  item_name: string;
  type: 'overdue' | 'intake' | 'claimed';
  title: string;
  description: string;
  date: string | null;
  status: ItemStatus;
}

export interface NotificationsResponse {
  notifications: NotificationItem[];
  unread_count: number;
}

export type FieldErrors = Record<string, string[]>;

export interface ApiErrorPayload {
  detail?: string;
  errors?: FieldErrors;
}

export interface UserSettings {
  defaultView: 'grid' | 'table';
  defaultSort: string;
  itemsPerPage: number;
  compactCards: boolean;
}
