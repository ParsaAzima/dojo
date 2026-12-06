import { useQuery } from '@tanstack/react-query'
import {
  ArrowDownRight,
  ArrowUpRight,
  CalendarDays,
  Clock,
  CreditCard,
  Users,
  Wallet,
} from 'lucide-react'
import { api, apiErrorMessage } from '@/lib/api'
import { formatDate, formatMoney } from '@/lib/format'
import { PageShell } from '@/components/layout/page-shell'
import { ErrorState, LoadingState } from '@/components/dojo/data-state'
import { Badge } from '@/components/ui/badge'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import type { DashboardSummary } from '@/lib/types'

function Change({ value }: { value: number | null }) {
  if (value === null) return <span className='text-xs text-muted-foreground'>No prior data</span>
  const positive = value >= 0
  return (
    <span
      className={`inline-flex items-center gap-1 text-xs ${
        positive ? 'text-emerald-600' : 'text-red-600'
      }`}
    >
      {positive ? <ArrowUpRight className='size-3' /> : <ArrowDownRight className='size-3' />}
      {Math.abs(value).toFixed(1)}% vs previous period
    </span>
  )
}

export function Dashboard() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: async () => (await api.get<DashboardSummary>('/dashboard/summary')).data,
  })

  return (
    <PageShell
      title='Dashboard'
      description='Today at the club, at a glance.'
      actions={<Badge variant='outline'>Today: {formatDate(data?.today)}</Badge>}
    >
      {isLoading ? <LoadingState /> : null}
      {error ? <ErrorState message={apiErrorMessage(error)} /> : null}
      {data ? (
        <div className='space-y-6'>
          <div className='grid gap-4 sm:grid-cols-2 xl:grid-cols-4'>
            <Card>
              <CardHeader className='flex flex-row items-center justify-between space-y-0 pb-2'>
                <CardTitle className='text-sm font-medium'>Active members</CardTitle>
                <Users className='size-4 text-muted-foreground' />
              </CardHeader>
              <CardContent>
                <div className='text-2xl font-bold'>{data.active_members}</div>
                <p className='text-xs text-muted-foreground'>
                  {data.total_members} total · {data.inactive_members} inactive
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader className='flex flex-row items-center justify-between space-y-0 pb-2'>
                <CardTitle className='text-sm font-medium'>Check-ins today</CardTitle>
                <Clock className='size-4 text-muted-foreground' />
              </CardHeader>
              <CardContent>
                <div className='text-2xl font-bold'>{data.checkins_today}</div>
                <p className='text-xs text-muted-foreground'>
                  {data.open_checkins} still inside
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader className='flex flex-row items-center justify-between space-y-0 pb-2'>
                <CardTitle className='text-sm font-medium'>Revenue today</CardTitle>
                <Wallet className='size-4 text-muted-foreground' />
              </CardHeader>
              <CardContent>
                <div className='text-2xl font-bold'>{formatMoney(data.revenue_today)}</div>
                <p className='text-xs text-muted-foreground'>
                  {formatMoney(data.revenue_this_month)} this month
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader className='flex flex-row items-center justify-between space-y-0 pb-2'>
                <CardTitle className='text-sm font-medium'>Memberships</CardTitle>
                <CreditCard className='size-4 text-muted-foreground' />
              </CardHeader>
              <CardContent>
                <div className='text-2xl font-bold'>{data.active_memberships}</div>
                <p className='text-xs text-muted-foreground'>
                  {data.expiring_in_7_days} expiring in 7 days
                </p>
              </CardContent>
            </Card>
          </div>

          <div className='grid gap-4 lg:grid-cols-3'>
            <Card className='lg:col-span-2'>
              <CardHeader>
                <CardTitle>Period comparison</CardTitle>
                <CardDescription>
                  {formatDate(data.period.current.date_from)} →{' '}
                  {formatDate(data.period.current.date_to)}
                </CardDescription>
              </CardHeader>
              <CardContent className='grid gap-4 sm:grid-cols-3'>
                <div>
                  <p className='text-sm text-muted-foreground'>Revenue</p>
                  <p className='text-xl font-semibold'>
                    {formatMoney(data.period.current.revenue)}
                  </p>
                  <Change value={data.period.revenue_change_percent} />
                </div>
                <div>
                  <p className='text-sm text-muted-foreground'>Check-ins</p>
                  <p className='text-xl font-semibold'>{data.period.current.checkins}</p>
                  <Change value={data.period.checkins_change_percent} />
                </div>
                <div>
                  <p className='text-sm text-muted-foreground'>New members</p>
                  <p className='text-xl font-semibold'>{data.period.current.new_members}</p>
                  <Change value={data.period.new_members_change_percent} />
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Classes</CardTitle>
                <CardDescription>Scheduled and upcoming sessions</CardDescription>
              </CardHeader>
              <CardContent className='space-y-3'>
                <div className='flex items-center justify-between'>
                  <span className='flex items-center gap-2 text-sm'>
                    <CalendarDays className='size-4 text-muted-foreground' /> Today
                  </span>
                  <span className='font-semibold'>{data.classes_today}</span>
                </div>
                <div className='flex items-center justify-between'>
                  <span className='flex items-center gap-2 text-sm'>
                    <CalendarDays className='size-4 text-muted-foreground' /> Upcoming
                  </span>
                  <span className='font-semibold'>{data.upcoming_classes}</span>
                </div>
                <div className='flex items-center justify-between'>
                  <span className='text-sm'>New members this month</span>
                  <span className='font-semibold'>{data.new_members_this_month}</span>
                </div>
              </CardContent>
            </Card>
          </div>
        </div>
      ) : null}
    </PageShell>
  )
}
