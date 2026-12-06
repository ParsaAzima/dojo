import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarPlus, Ticket, Trash2, Users } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { can, permissions } from '@/lib/permissions'
import type { Booking, ClassSession, Page, WaitlistEntry } from '@/lib/types'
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

function ClassForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [startsAt, setStartsAt] = useState('')
  const [endsAt, setEndsAt] = useState('')
  const [capacity, setCapacity] = useState('12')
  const [room, setRoom] = useState('')

  const mutation = useMutation({
    mutationFn: () =>
      api.post('/classes', {
        name,
        starts_at: `${startsAt}:00`,
        ends_at: `${endsAt}:00`,
        capacity: Number(capacity),
        room: room || null,
      }),
    onSuccess: () => {
      toast.success('Class scheduled')
      queryClient.invalidateQueries({ queryKey: ['classes'] })
      onDone()
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  })

  return (
    <form
      className='space-y-4'
      onSubmit={(event) => {
        event.preventDefault()
        mutation.mutate()
      }}
    >
      <div className='space-y-2'>
        <Label htmlFor='class-name'>Name</Label>
        <Input
          id='class-name'
          required
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </div>
      <div className='grid gap-3 sm:grid-cols-2'>
        <div className='space-y-2'>
          <Label htmlFor='starts-at'>Starts at</Label>
          <Input
            id='starts-at'
            type='datetime-local'
            required
            value={startsAt}
            onChange={(event) => setStartsAt(event.target.value)}
          />
        </div>
        <div className='space-y-2'>
          <Label htmlFor='ends-at'>Ends at</Label>
          <Input
            id='ends-at'
            type='datetime-local'
            required
            value={endsAt}
            onChange={(event) => setEndsAt(event.target.value)}
          />
        </div>
        <div className='space-y-2'>
          <Label htmlFor='capacity'>Capacity</Label>
          <Input
            id='capacity'
            type='number'
            min={1}
            max={500}
            required
            value={capacity}
            onChange={(event) => setCapacity(event.target.value)}
          />
        </div>
        <div className='space-y-2'>
          <Label htmlFor='room'>Room</Label>
          <Input
            id='room'
            value={room}
            onChange={(event) => setRoom(event.target.value)}
            placeholder='Optional'
          />
        </div>
      </div>
      <DialogFooter>
        <Button type='button' variant='outline' onClick={onDone}>
          Cancel
        </Button>
        <Button type='submit' disabled={mutation.isPending}>
          {mutation.isPending ? 'Saving…' : 'Schedule class'}
        </Button>
      </DialogFooter>
    </form>
  )
}

function BookingsDialog({
  session,
  onClose,
}: {
  session: ClassSession | null
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  const role = useAuthStore((state) => state.auth.user?.role)
  const canBook = can(role, permissions.frontDesk)
  const [memberId, setMemberId] = useState<number | null>(null)

  const bookingsQuery = useQuery({
    queryKey: ['class-bookings', session?.id],
    enabled: session !== null,
    queryFn: async () => {
      const { data } = await api.get<Page<Booking>>(`/classes/${session?.id}/bookings`, {
        params: { limit: 200 },
      })
      return data
    },
  })

  const waitlistQuery = useQuery({
    queryKey: ['class-waitlist', session?.id],
    enabled: session !== null,
    queryFn: async () => {
      const { data } = await api.get<Page<WaitlistEntry>>(`/classes/${session?.id}/waitlist`, {
        params: { limit: 200 },
      })
      return data
    },
  })

  const book = useMutation({
    mutationFn: () => api.post(`/classes/${session?.id}/bookings`, { member_id: memberId }),
    onSuccess: () => {
      toast.success('Member booked')
      queryClient.invalidateQueries({ queryKey: ['class-bookings', session?.id] })
      queryClient.invalidateQueries({ queryKey: ['classes'] })
      setMemberId(null)
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  })

  return (
    <Dialog open={session !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className='max-h-[90vh] overflow-y-auto sm:max-w-2xl'>
        <DialogHeader>
          <DialogTitle>{session?.name}</DialogTitle>
          <DialogDescription>
            {session ? formatDateTime(session.starts_at) : ''} · {session?.booked_count}/
            {session?.capacity} seats
          </DialogDescription>
        </DialogHeader>

        <div className='space-y-3'>
          <h3 className='text-sm font-semibold'>Bookings</h3>
          {bookingsQuery.isLoading ? <LoadingState /> : null}
          {bookingsQuery.error ? (
            <ErrorState message={apiErrorMessage(bookingsQuery.error)} />
          ) : null}
          <div className='rounded-md border'>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Member</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Booked at</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {bookingsQuery.data?.items.map((booking) => (
                  <TableRow key={booking.id}>
                    <TableCell>{booking.member.full_name}</TableCell>
                    <TableCell>
                      <Badge variant='outline'>{booking.status}</Badge>
                    </TableCell>
                    <TableCell className='text-xs'>
                      {formatDateTime(booking.booked_at)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {bookingsQuery.data && bookingsQuery.data.items.length === 0 ? (
              <EmptyState message='No bookings yet.' />
            ) : null}
          </div>

          {canBook ? (
            <form
              className='space-y-2'
              onSubmit={(event) => {
                event.preventDefault()
                if (!memberId) return
                book.mutate()
              }}
            >
              <Label>Book a member</Label>
              <MemberSelect value={memberId} onChange={setMemberId} />
              <Button type='submit' disabled={!memberId || book.isPending}>
                <Ticket /> Book
              </Button>
            </form>
          ) : null}

          <h3 className='pt-2 text-sm font-semibold'>Waitlist</h3>
          {waitlistQuery.isLoading ? <LoadingState /> : null}
          <div className='rounded-md border'>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Member</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {waitlistQuery.data?.items.map((entry) => (
                  <TableRow key={entry.id}>
                    <TableCell>{entry.member.full_name}</TableCell>
                    <TableCell>
                      <Badge variant='outline'>{entry.status}</Badge>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {waitlistQuery.data && waitlistQuery.data.items.length === 0 ? (
              <EmptyState message='Nobody is waiting.' />
            ) : null}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}

export function ClassesPage() {
  const queryClient = useQueryClient()
  const role = useAuthStore((state) => state.auth.user?.role)
  const canManage = can(role, permissions.management)
  const [upcoming, setUpcoming] = useState(true)
  const [skip, setSkip] = useState(0)
  const [createOpen, setCreateOpen] = useState(false)
  const [selected, setSelected] = useState<ClassSession | null>(null)

  const { data, isLoading, error } = useQuery({
    queryKey: ['classes', upcoming, skip],
    queryFn: async () => {
      const { data } = await api.get<Page<ClassSession>>('/classes', {
        params: { upcoming, skip, limit: LIMIT },
      })
      return data
    },
  })

  const cancel = useMutation({
    mutationFn: (sessionId: number) => api.delete(`/classes/${sessionId}`),
    onSuccess: () => {
      toast.success('Class cancelled')
      queryClient.invalidateQueries({ queryKey: ['classes'] })
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  return (
    <PageShell
      title='Classes'
      description='Group sessions, capacity and bookings.'
      actions={
        <>
          <Button variant='outline' onClick={() => setUpcoming(!upcoming)}>
            {upcoming ? 'Show all' : 'Upcoming only'}
          </Button>
          {canManage ? (
            <Button onClick={() => setCreateOpen(true)}>
              <CalendarPlus /> Schedule class
            </Button>
          ) : null}
        </>
      }
    >
      <div className='rounded-md border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Class</TableHead>
              <TableHead>Starts</TableHead>
              <TableHead>Seats</TableHead>
              <TableHead>Room</TableHead>
              <TableHead className='text-end'>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((session) => (
              <TableRow key={session.id}>
                <TableCell>
                  <div className='font-medium'>{session.name}</div>
                  {session.is_cancelled ? (
                    <Badge variant='secondary'>cancelled</Badge>
                  ) : null}
                </TableCell>
                <TableCell>{formatDateTime(session.starts_at)}</TableCell>
                <TableCell>
                  {session.booked_count}/{session.capacity}
                </TableCell>
                <TableCell>{session.room ?? '—'}</TableCell>
                <TableCell className='text-end'>
                  <div className='flex justify-end gap-1'>
                    <Button
                      variant='ghost'
                      size='icon'
                      title='Bookings'
                      onClick={() => setSelected(session)}
                    >
                      <Users />
                    </Button>
                    {canManage ? (
                      <Button
                        variant='ghost'
                        size='icon'
                        title='Cancel class'
                        disabled={session.is_cancelled || cancel.isPending}
                        onClick={() => {
                          if (window.confirm(`Cancel ${session.name}?`)) cancel.mutate(session.id)
                        }}
                      >
                        <Trash2 />
                      </Button>
                    ) : null}
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {isLoading ? <LoadingState /> : null}
        {error ? <ErrorState message={apiErrorMessage(error)} /> : null}
        {data && data.items.length === 0 ? <EmptyState message='No classes found.' /> : null}
      </div>

      {data ? (
        <Pagination total={data.total} skip={skip} limit={LIMIT} onChange={setSkip} />
      ) : null}

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className='sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Schedule class</DialogTitle>
            <DialogDescription>Create a one-off group session.</DialogDescription>
          </DialogHeader>
          <ClassForm onDone={() => setCreateOpen(false)} />
        </DialogContent>
      </Dialog>

      <BookingsDialog session={selected} onClose={() => setSelected(null)} />
    </PageShell>
  )
}
