import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Play, RotateCcw } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { can, permissions } from '@/lib/permissions'
import type {
  Notification,
  NotificationChannel,
  NotificationRunReport,
  NotificationStatus,
  Page,
} from '@/lib/types'
import { PageShell } from '@/components/layout/page-shell'
import { EmptyState, ErrorState, LoadingState } from '@/components/dojo/data-state'
import { Pagination } from '@/components/dojo/pagination'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useAuthStore } from '@/stores/auth-store'

const LIMIT = 20

function statusVariant(status: NotificationStatus) {
  if (status === 'sent') return 'default'
  if (status === 'failed') return 'destructive'
  return 'outline'
}

export function NotificationsPage() {
  const queryClient = useQueryClient()
  const role = useAuthStore((state) => state.auth.user?.role)
  const canOperate = can(role, permissions.adminOnly)
  const [status, setStatus] = useState<'all' | NotificationStatus>('all')
  const [channel, setChannel] = useState<'all' | NotificationChannel>('all')
  const [skip, setSkip] = useState(0)

  const { data, isLoading, error } = useQuery({
    queryKey: ['notifications', status, channel, skip],
    queryFn: async () => {
      const { data } = await api.get<Page<Notification>>('/notifications', {
        params: {
          status: status === 'all' ? undefined : status,
          channel: channel === 'all' ? undefined : channel,
          skip,
          limit: LIMIT,
        },
      })
      return data
    },
  })

  const run = useMutation({
    mutationFn: async () => {
      const { data } = await api.post<NotificationRunReport>('/notifications/run')
      return data
    },
    onSuccess: (report) => {
      toast.success(
        `Generated ${report.membership_reminders + report.payment_reminders} reminders · ` +
          `${report.delivered} delivered · ${report.failed} failed`
      )
      queryClient.invalidateQueries({ queryKey: ['notifications'] })
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  const retry = useMutation({
    mutationFn: (notificationId: number) =>
      api.post(`/notifications/${notificationId}/retry`),
    onSuccess: () => {
      toast.success('Notification retried')
      queryClient.invalidateQueries({ queryKey: ['notifications'] })
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  return (
    <PageShell
      title='Notifications'
      description='Outbox history, delivery errors and reminder runs.'
      actions={
        canOperate ? (
          <Button disabled={run.isPending} onClick={() => run.mutate()}>
            <Play /> {run.isPending ? 'Running…' : 'Run reminders now'}
          </Button>
        ) : undefined
      }
    >
      <div className='mb-4 flex flex-wrap items-center gap-2'>
        <Select
          value={status}
          onValueChange={(value) => {
            setSkip(0)
            setStatus(value as 'all' | NotificationStatus)
          }}
        >
          <SelectTrigger className='w-40'>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value='all'>All statuses</SelectItem>
            <SelectItem value='pending'>Pending</SelectItem>
            <SelectItem value='sent'>Sent</SelectItem>
            <SelectItem value='failed'>Failed</SelectItem>
          </SelectContent>
        </Select>
        <Select
          value={channel}
          onValueChange={(value) => {
            setSkip(0)
            setChannel(value as 'all' | NotificationChannel)
          }}
        >
          <SelectTrigger className='w-36'>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value='all'>All channels</SelectItem>
            <SelectItem value='email'>Email</SelectItem>
            <SelectItem value='sms'>SMS</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className='rounded-md border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Recipient</TableHead>
              <TableHead>Template</TableHead>
              <TableHead>Channel</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Attempts</TableHead>
              <TableHead>Scheduled</TableHead>
              <TableHead>Sent</TableHead>
              <TableHead className='text-end'>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((notification) => (
              <TableRow key={notification.id}>
                <TableCell>
                  <div className='font-medium'>{notification.recipient}</div>
                  <div className='max-w-72 truncate text-xs text-muted-foreground'>
                    {notification.subject ?? notification.body}
                  </div>
                </TableCell>
                <TableCell className='text-xs'>{notification.template}</TableCell>
                <TableCell>{notification.channel}</TableCell>
                <TableCell>
                  <Badge variant={statusVariant(notification.status)}>
                    {notification.status}
                  </Badge>
                  {notification.last_error ? (
                    <div
                      className='max-w-56 truncate text-xs text-destructive'
                      title={notification.last_error}
                    >
                      {notification.last_error}
                    </div>
                  ) : null}
                </TableCell>
                <TableCell>{notification.attempts}</TableCell>
                <TableCell className='text-xs'>
                  {formatDateTime(notification.scheduled_at)}
                </TableCell>
                <TableCell className='text-xs'>
                  {formatDateTime(notification.sent_at)}
                </TableCell>
                <TableCell className='text-end'>
                  {canOperate && notification.status !== 'sent' ? (
                    <Button
                      variant='ghost'
                      size='icon'
                      title='Retry'
                      disabled={retry.isPending}
                      onClick={() => retry.mutate(notification.id)}
                    >
                      <RotateCcw />
                    </Button>
                  ) : null}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {isLoading ? <LoadingState /> : null}
        {error ? <ErrorState message={apiErrorMessage(error)} /> : null}
        {data && data.items.length === 0 ? (
          <EmptyState message='No notifications in this filter.' />
        ) : null}
      </div>

      {data ? (
        <Pagination total={data.total} skip={skip} limit={LIMIT} onChange={setSkip} />
      ) : null}
    </PageShell>
  )
}
