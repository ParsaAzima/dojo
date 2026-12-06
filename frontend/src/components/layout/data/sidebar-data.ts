import {
  BarChart3,
  CalendarDays,
  CalendarCheck,
  CreditCard,
  Dumbbell,
  LayoutDashboard,
  Settings,
  TicketCheck,
  UserCog,
  Users,
  Wallet,
} from 'lucide-react'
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
        },
        {
          title: 'Check-ins',
          url: '/checkins',
          icon: TicketCheck,
        },
        {
          title: 'Classes',
          url: '/classes',
          icon: CalendarDays,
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
        },
        {
          title: 'Plans',
          url: '/plans',
          icon: CreditCard,
        },
        {
          title: 'Payments',
          url: '/payments',
          icon: Wallet,
        },
        {
          title: 'Reports',
          url: '/reports',
          icon: BarChart3,
        },
      ],
    },
    {
      title: 'Administration',
      items: [
        {
          title: 'Staff',
          url: '/staff',
          icon: UserCog,
        },
        {
          title: 'Settings',
          url: '/settings',
          icon: Settings,
        },
      ],
    },
  ],
}
