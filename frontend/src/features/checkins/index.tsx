import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { DoorOpen, LogIn, Plus } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage, todayISO } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { can, permissions } from '@/lib/permissions'
import type { CheckIn, Page } from '@/lib/types'
import { PageShell } from '@/components/layout/page-shell'
import { EmptyState, ErrorState, LoadingState } from '@/components/dojo/data-state'
import { MemberSelect } from '@/components/dojo/member-select'
import { Pagination } from '@/components/dojo/pagination'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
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
import { useAuthStore } from '@/stores/auth-store'

const LIMIT = 20

export function CheckinsPage() {
  const queryClient = useQueryClient()
  const role = useAuthStore((state) => state.auth.user?.role)
  const canManage = can(role, permissions.frontDesk)
  const [openOnly, setOpenOnly] = useState(false)
  const [date, setDate] = useState(todayISO())
  const [skip, setSkip] = useState(0)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [memberId, setMemberId] = useState<number | null>(null)

  const { data, isLoading, error } = useQuery({
    queryKey: ['checkins', openOnly, date, skip],
    queryFn: async () => {
      const { data } = await api.get<Page<CheckIn>>('/checkins', {
        params: {
          open_only: openOnly,
          from_date: date || undefined,
          to_date: date || undefined,
          skip,
          limit: LIMIT,
        },
      })
      return data
    },
  })

  const checkIn = useMutation({
    mutationFn: () => api.post('/checkins', { member_id: memberId }),
    onSuccess: () => {
      toast.success('Member checked in')
      queryClient.invalidateQueries({ queryKey: ['checkins'] })
      setDialogOpen(false)
      setMemberId(null)
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  const checkout = useMutation({
    mutationFn: (checkinId: number) => api.post(`/checkins/${checkinId}/checkout`),
    onSuccess: () => {
      toast.success('Checked out')
      queryClient.invalidateQueries({ queryKey: ['checkins'] })
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  return (
    <PageShell
      title='Check-ins'
      description='Front-desk visits and who is currently inside.'
      actions={
        canManage ? (
          <Button onClick={() => setDialogOpen(true)}>
            <Plus /> Check in
          </Button>
        ) : undefined
      }
    >
      <div className='mb-4 flex flex-wrap items-end gap-2'>
        <div className='space-y-1'>
          <Label htmlFor='checkin-date'>Date</Label>
          <Input
            id='checkin-date'
            type='date'
            value={date}
            onChange={(event) => {
              setSkip(0)
              setDate(event.target.value)
            }}
          />
        </div>
        <Button variant='outline' onClick={() => setOpenOnly(!openOnly)}>
          <DoorOpen /> {openOnly ? 'Show all' : 'Open visits only'}
        </Button>
      </div>

      <div className='rounded-md border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Member</TableHead>
              <TableHead>Checked in</TableHead>
              <TableHead>Checked out</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className='text-end'>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((checkin) => (
              <TableRow key={checkin.id}>
                <TableCell>
                  <div className='font-medium'>{checkin.member.full_name}</div>
                  <div className='text-xs text-muted-foreground'>{checkin.member.phone}</div>
                </TableCell>
                <TableCell>{formatDateTime(checkin.checked_in_at)}</TableCell>
                <TableCell>{formatDateTime(checkin.checked_out_at)}</TableCell>
                <TableCell>
                  <Badge variant={checkin.checked_out_at ? 'secondary' : 'default'}>
                    {checkin.checked_out_at ? 'closed' : 'inside'}
                  </Badge>
                </TableCell>
                <TableCell className='text-end'>
                  {checkin.checked_out_at || !canManage ? null : (
                    <Button
                      variant='outline'
                      size='sm'
                      disabled={checkout.isPending}
                      onClick={() => checkout.mutate(checkin.id)}
                    >
                      <LogIn /> Check out
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {isLoading ? <LoadingState /> : null}
        {error ? <ErrorState message={apiErrorMessage(error)} /> : null}
        {data && data.items.length === 0 ? (
          <EmptyState message='No visits for this filter.' />
        ) : null}
      </div>

      {data ? (
        <Pagination total={data.total} skip={skip} limit={LIMIT} onChange={setSkip} />
      ) : null}

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent className='sm:max-w-md'>
          <DialogHeader>
            <DialogTitle>Check in a member</DialogTitle>
            <DialogDescription>
              The membership and remaining sessions are validated by the API.
            </DialogDescription>
          </DialogHeader>
          <form
            className='space-y-4'
            onSubmit={(event) => {
              event.preventDefault()
              if (!memberId) return
              checkIn.mutate()
            }}
          >
            <MemberSelect value={memberId} onChange={setMemberId} />
            <DialogFooter>
              <Button type='button' variant='outline' onClick={() => setDialogOpen(false)}>
                Cancel
              </Button>
              <Button type='submit' disabled={!memberId || checkIn.isPending}>
                Check in
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </PageShell>
  )
}
