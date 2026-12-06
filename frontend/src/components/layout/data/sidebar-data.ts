import {
  BarChart3,
  Bell,
  Building2,
  CalendarDays,
  CalendarCheck,
  CreditCard,
  Dumbbell,
  LayoutDashboard,
  Percent,
  ScrollText,
  Settings,
  TicketCheck,
  UserCog,
  Users,
  UsersRound,
  Wallet,
} from 'lucide-react'
import { permissions } from '@/lib/permissions'
import { type SidebarData } from '../types'

export const sidebarData: SidebarData = {
  user: {
    name: 'Dojo Admin',
    email: 'admin@dojo.example.com',
    avatar: '',
  },
  teams: [
    {
      name: 'Dojo',
      logo: Dumbbell,
      plan: 'Club management',
    },
  ],
  navGroups: [
    {
      title: 'Overview',
      items: [
        {
          title: 'Dashboard',
          url: '/',
          icon: LayoutDashboard,
          roles: permissions.staff,
        },
      ],
    },
    {
      title: 'Front desk',
      items: [
        {
          title: 'Members',
          url: '/members',
          icon: Users,
          roles: permissions.staff,
        },
        {
          title: 'Families',
          url: '/families',
          icon: UsersRound,
          roles: permissions.staff,
        },
        {
          title: 'Check-ins',
          url: '/checkins',
          icon: TicketCheck,
          roles: permissions.staff,
        },
        {
          title: 'Classes',
          url: '/classes',
          icon: CalendarDays,
          roles: permissions.staff,
        },
      ],
    },
    {
      title: 'Management',
      items: [
        {
          title: 'Memberships',
          url: '/memberships',
          icon: CalendarCheck,
          roles: permissions.staff,
        },
        {
          title: 'Plans',
          url: '/plans',
          icon: CreditCard,
          roles: permissions.staff,
        },
        {
          title: 'Payments',
          url: '/payments',
          icon: Wallet,
          roles: permissions.frontDesk,
        },
        {
          title: 'Discounts',
          url: '/discounts',
          icon: Percent,
          roles: permissions.frontDesk,
        },
        {
          title: 'Reports',
          url: '/reports',
          icon: BarChart3,
          roles: permissions.frontDesk,
        },
        {
          title: 'Notifications',
          url: '/notifications',
          icon: Bell,
          roles: permissions.frontDesk,
        },
      ],
    },
    {
      title: 'Administration',
      items: [
        {
          title: 'Branches',
          url: '/branches',
          icon: Building2,
          roles: permissions.staff,
        },
        {
          title: 'Staff',
          url: '/staff',
          icon: UserCog,
          roles: permissions.adminOnly,
        },
        {
          title: 'Audit log',
          url: '/audit',
          icon: ScrollText,
          roles: permissions.adminOnly,
        },
        {
          title: 'Settings',
          url: '/settings',
          icon: Settings,
          roles: permissions.staff,
        },
      ],
    },
  ],
}
