import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage, downloadFile, monthStartISO, todayISO } from '@/lib/api'
import { formatDate, formatDateTime, formatMoney } from '@/lib/format'
import type {
  AttendanceClassReport,
  MembershipReport,
  RevenueReport,
} from '@/lib/types'
import { PageShell } from '@/components/layout/page-shell'
import { EmptyState, ErrorState, LoadingState } from '@/components/dojo/data-state'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

function RevenueTab({ from, to }: { from: string; to: string }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ['report-revenue', from, to],
    queryFn: async () => {
      const { data } = await api.get<RevenueReport>('/reports/revenue', {
        params: { date_from: from, date_to: to, group_by: 'day' },
      })
      return data
    },
  })

  if (isLoading) return <LoadingState />
  if (error) return <ErrorState message={apiErrorMessage(error)} />
  if (!data) return null

  return (
    <div className='space-y-4'>
      <div className='flex flex-wrap items-center gap-3'>
        <div className='rounded-md border px-4 py-2'>
          <p className='text-xs text-muted-foreground'>Total</p>
          <p className='text-lg font-semibold'>{formatMoney(data.total)}</p>
        </div>
        <div className='rounded-md border px-4 py-2'>
          <p className='text-xs text-muted-foreground'>Payments</p>
          <p className='text-lg font-semibold'>{data.count}</p>
        </div>
        {Object.entries(data.by_method).map(([method, total]) => (
          <Badge key={method} variant='outline'>
            {method}: {formatMoney(total)}
          </Badge>
        ))}
        <Button
          variant='outline'
          className='ms-auto'
          onClick={() =>
            downloadFile(
              `/reports/exports/revenue.csv?date_from=${from}&date_to=${to}&group_by=day`,
              `revenue-${from}-${to}.csv`
            ).catch((downloadError) => toast.error(apiErrorMessage(downloadError)))
          }
        >
          <Download /> CSV
        </Button>
      </div>
      <div className='rounded-md border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Period</TableHead>
              <TableHead>Payments</TableHead>
              <TableHead>Total</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.buckets.map((bucket) => (
              <TableRow key={bucket.period}>
                <TableCell>{bucket.period}</TableCell>
                <TableCell>{bucket.count}</TableCell>
                <TableCell>{formatMoney(bucket.total)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {data.buckets.length === 0 ? <EmptyState message='No revenue in this period.' /> : null}
      </div>
    </div>
  )
}

function AttendanceTab({ from, to }: { from: string; to: string }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ['report-attendance', from, to],
    queryFn: async () => {
      const { data } = await api.get<AttendanceClassReport>('/reports/attendance/classes', {
        params: { date_from: from, date_to: to },
      })
      return data
    },
  })

  if (isLoading) return <LoadingState />
  if (error) return <ErrorState message={apiErrorMessage(error)} />
  if (!data) return null

  return (
    <div className='space-y-4'>
      <div className='flex flex-wrap gap-3'>
        <Badge variant='outline'>Attended: {data.attended}</Badge>
        <Badge variant='outline'>No-shows: {data.no_show}</Badge>
      </div>
      <div className='rounded-md border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Class</TableHead>
              <TableHead>Starts</TableHead>
              <TableHead>Trainer</TableHead>
              <TableHead>Booked</TableHead>
              <TableHead>Attended</TableHead>
              <TableHead>Fill rate</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.rows.map((row) => (
              <TableRow key={row.session_id}>
                <TableCell>{row.name}</TableCell>
                <TableCell>{formatDateTime(row.starts_at)}</TableCell>
                <TableCell>{row.trainer_name ?? '—'}</TableCell>
                <TableCell>
                  {row.booked}/{row.capacity}
                </TableCell>
                <TableCell>{row.attended}</TableCell>
                <TableCell>{(row.fill_rate * 100).toFixed(1)}%</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {data.rows.length === 0 ? <EmptyState message='No classes in this period.' /> : null}
      </div>
    </div>
  )
}

function MembershipsTab() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['report-memberships'],
    queryFn: async () => {
      const { data } = await api.get<MembershipReport>('/reports/memberships')
      return data
    },
  })

  if (isLoading) return <LoadingState />
  if (error) return <ErrorState message={apiErrorMessage(error)} />
  if (!data) return null

  return (
    <div className='grid gap-6 lg:grid-cols-2'>
      <div>
        <h3 className='mb-2 text-sm font-semibold'>
          Expiring within {data.expiring_days} days ({data.expiring.length})
        </h3>
        <div className='rounded-md border'>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Member</TableHead>
                <TableHead>Plan</TableHead>
                <TableHead>Ends</TableHead>
                <TableHead>Days</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.expiring.map((row) => (
                <TableRow key={row.membership_id}>
                  <TableCell>{row.member_name}</TableCell>
                  <TableCell>{row.plan_name}</TableCell>
                  <TableCell>{formatDate(row.end_date)}</TableCell>
                  <TableCell>{row.days_left}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {data.expiring.length === 0 ? <EmptyState message='Nothing expiring soon.' /> : null}
        </div>
      </div>
      <div>
        <h3 className='mb-2 text-sm font-semibold'>
          Churned in the last {data.churn_days} days ({data.churned.length})
        </h3>
        <div className='rounded-md border'>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Member</TableHead>
                <TableHead>Ended</TableHead>
                <TableHead>Days since</TableHead>
                <TableHead>Last visit</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.churned.map((row) => (
                <TableRow key={row.member_id}>
                  <TableCell>{row.member_name}</TableCell>
                  <TableCell>{formatDate(row.end_date)}</TableCell>
                  <TableCell>{row.days_since_expiry}</TableCell>
                  <TableCell>{formatDateTime(row.last_checkin_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {data.churned.length === 0 ? <EmptyState message='No churned members.' /> : null}
        </div>
      </div>
    </div>
  )
}

export function ReportsPage() {
  const [from, setFrom] = useState(monthStartISO())
  const [to, setTo] = useState(todayISO())

  return (
    <PageShell
      title='Reports'
      description='Revenue, attendance and membership health.'
      actions={
        <div className='flex items-end gap-2'>
          <div className='space-y-1'>
            <Label htmlFor='from'>From</Label>
            <Input id='from' type='date' value={from} onChange={(e) => setFrom(e.target.value)} />
          </div>
          <div className='space-y-1'>
            <Label htmlFor='to'>To</Label>
            <Input id='to' type='date' value={to} onChange={(e) => setTo(e.target.value)} />
          </div>
        </div>
      }
    >
      <Tabs defaultValue='revenue' className='space-y-4'>
        <TabsList>
          <TabsTrigger value='revenue'>Revenue</TabsTrigger>
          <TabsTrigger value='attendance'>Attendance</TabsTrigger>
          <TabsTrigger value='memberships'>Memberships</TabsTrigger>
        </TabsList>
        <TabsContent value='revenue'>
          <RevenueTab from={from} to={to} />
        </TabsContent>
        <TabsContent value='attendance'>
          <AttendanceTab from={from} to={to} />
        </TabsContent>
        <TabsContent value='memberships'>
          <MembershipsTab />
        </TabsContent>
      </Tabs>
    </PageShell>
  )
}
