export type Role = 'admin' | 'trainer' | 'receptionist' | 'member'
export type MemberStatus = 'active' | 'inactive'
export type MembershipStatus = 'active' | 'frozen' | 'expired' | 'cancelled'
export type BookingStatus = 'booked' | 'cancelled' | 'attended' | 'no_show'
export type WaitlistStatus = 'waiting' | 'promoted' | 'cancelled'
export type PaymentMethod = 'cash' | 'card' | 'online'
export type PaymentStatus = 'paid' | 'pending' | 'refunded'

export interface Page<T> {
  items: T[]
  total: number
  skip: number
  limit: number
}

export type NotificationChannel = 'sms' | 'email'
export type NotificationStatus = 'pending' | 'sent' | 'failed'

export interface ClubSettings {
  name: string
  timezone: string
  currency: string
  locale: 'en' | 'fa'
}

export interface AuthTokens {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  refresh_expires_in: number
}

export interface User {
  id: number
  email: string
  full_name: string
  role: Role
  branch_id: number | null
  member_id: number | null
  is_active: boolean
  created_at: string
}

export interface Member {
  id: number
  first_name: string
  last_name: string
  full_name: string
  phone: string
  email: string | null
  birth_date: string | null
  branch_id: number | null
  notes: string | null
  status: MemberStatus
  joined_at: string
  photo_url: string | null
  created_at: string
}

export interface Plan {
  id: number
  name: string
  description: string | null
  duration_days: number
  price: string
  sessions_limit: number | null
  is_active: boolean
  created_at: string
}

export interface Membership {
  id: number
  member_id: number
  plan_id: number
  start_date: string
  end_date: string
  status: MembershipStatus
  price_paid: string
  discount_amount: string
  sessions_used: number
  notes: string | null
  created_at: string
  member: Member
  plan: Plan
}

export interface ClassSession {
  id: number
  name: string
  description: string | null
  trainer_id: number | null
  branch_id: number | null
  starts_at: string
  ends_at: string
  capacity: number
  room: string | null
  is_cancelled: boolean
  booked_count: number
  available_spots: number
  created_at: string
}

export interface Booking {
  id: number
  session_id: number
  member_id: number
  status: BookingStatus
  booked_at: string
  created_at: string
  member: Member
}

export interface WaitlistEntry {
  id: number
  session_id: number
  member_id: number
  status: WaitlistStatus
  promoted_at: string | null
  created_at: string
  member: Member
}

export interface CheckIn {
  id: number
  member_id: number
  membership_id: number | null
  checked_in_at: string
  checked_out_at: string | null
  created_at: string
  member: Member
}

export interface Payment {
  id: number
  member_id: number
  membership_id: number | null
  amount: string
  method: PaymentMethod
  status: PaymentStatus
  paid_at: string | null
  reference: string | null
  note: string | null
  created_at: string
  member: Member
}

export interface DiscountCode {
  id: number
  code: string
  description: string | null
  percent_off: number | null
  amount_off: string | null
  plan_id: number | null
  valid_from: string | null
  valid_until: string | null
  max_uses: number | null
  times_used: number
  is_active: boolean
  created_at: string
}

export interface Notification {
  id: number
  member_id: number | null
  channel: NotificationChannel
  recipient: string
  subject: string | null
  body: string
  template: string
  status: NotificationStatus
  attempts: number
  last_error: string | null
  scheduled_at: string
  sent_at: string | null
  provider_message_id: string | null
  created_at: string
}

export interface NotificationRunReport {
  membership_reminders: number
  payment_reminders: number
  delivered: number
  failed: number
}

export interface Branch {
  id: number
  name: string
  address: string | null
  phone: string | null
  is_active: boolean
  created_at: string
}

export interface Family {
  id: number
  name: string
  billing_email: string | null
  billing_phone: string | null
  notes: string | null
  is_active: boolean
  created_at: string
  members: Member[]
}

export interface FamilySummary {
  id: number
  name: string
  member_count: number
  active_member_count: number
  active_membership_count: number
  total_paid: string
}

export interface AuditLog {
  id: number
  actor_id: number | null
  action: string
  entity_type: string
  entity_id: string
  detail: string | null
  ip_address: string | null
  created_at: string
}

export interface DashboardRange {
  date_from: string
  date_to: string
  revenue: string
  payments: number
  checkins: number
  new_members: number
}

export interface DashboardSummary {
  club_name: string
  generated_at: string
  total_members: number
  active_members: number
  inactive_members: number
  new_members_this_month: number
  active_memberships: number
  expiring_in_7_days: number
  checkins_today: number
  open_checkins: number
  classes_today: number
  upcoming_classes: number
  revenue_today: string
  revenue_this_month: string
  today: string
  period: {
    current: DashboardRange
    previous: DashboardRange
    revenue_change_percent: number | null
    checkins_change_percent: number | null
    new_members_change_percent: number | null
  }
}

export interface RevenueBucket {
  period: string
  count: number
  total: string
  by_method: Record<string, string>
}

export interface RevenueReport {
  date_from: string
  date_to: string
  group_by: 'day' | 'week' | 'month'
  count: number
  total: string
  by_method: Record<string, string>
  buckets: RevenueBucket[]
}

export interface AttendanceClassRow {
  session_id: number
  name: string
  starts_at: string
  trainer_id: number | null
  trainer_name: string | null
  capacity: number
  booked: number
  attended: number
  no_show: number
  fill_rate: number
}

export interface AttendanceClassReport {
  date_from: string
  date_to: string
  attended: number
  no_show: number
  rows: AttendanceClassRow[]
}

export interface ExpiringMembershipRow {
  membership_id: number
  member_id: number
  member_name: string
  plan_name: string
  end_date: string
  days_left: number
}

export interface ChurnedMemberRow {
  member_id: number
  member_name: string
  last_membership_id: number
  end_date: string
  days_since_expiry: number
  last_checkin_at: string | null
}

export interface MembershipReport {
  today: string
  expiring_days: number
  churn_days: number
  expiring: ExpiringMembershipRow[]
  churned: ChurnedMemberRow[]
}
