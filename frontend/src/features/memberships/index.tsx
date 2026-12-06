import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Pause, Plus, Snowflake, XCircle } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage } from '@/lib/api'
import { formatDate, formatMoney } from '@/lib/format'
import { can, permissions } from '@/lib/permissions'
import type { Membership, MembershipStatus, Page, Plan } from '@/lib/types'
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
import { Textarea } from '@/components/ui/textarea'
import { useAuthStore } from '@/stores/auth-store'

const LIMIT = 20

function SaleForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient()
  const [memberId, setMemberId] = useState<number | null>(null)
  const [planId, setPlanId] = useState<number | null>(null)
  const [discountCode, setDiscountCode] = useState('')
  const [startDate, setStartDate] = useState('')
  const [notes, setNotes] = useState('')

  const { data: plans } = useQuery({
    queryKey: ['plans', 'active'],
    queryFn: async () => {
      const { data } = await api.get<Page<Plan>>('/plans', { params: { limit: 200 } })
      return data.items.filter((plan) => plan.is_active)
    },
  })

  const mutation = useMutation({
    mutationFn: () =>
      api.post('/memberships', {
        member_id: memberId,
        plan_id: planId,
        discount_code: discountCode || null,
        start_date: startDate || null,
        notes: notes || null,
      }),
    onSuccess: () => {
      toast.success('Membership sold')
      queryClient.invalidateQueries({ queryKey: ['memberships'] })
      onDone()
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  })

  return (
    <form
      className='space-y-4'
      onSubmit={(event) => {
        event.preventDefault()
        if (!memberId || !planId) {
          toast.error('Pick a member and a plan')
          return
        }
        mutation.mutate()
      }}
    >
      <div className='space-y-2'>
        <Label>Member</Label>
        <MemberSelect value={memberId} onChange={setMemberId} />
      </div>
      <div className='space-y-2'>
        <Label>Plan</Label>
        <Select
          value={planId ? String(planId) : undefined}
          onValueChange={(value) => setPlanId(Number(value))}
        >
          <SelectTrigger className='w-full'>
            <SelectValue placeholder='Select a plan' />
          </SelectTrigger>
          <SelectContent>
            {plans?.map((plan) => (
              <SelectItem key={plan.id} value={String(plan.id)}>
                {plan.name} · {plan.duration_days} days · {formatMoney(plan.price)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <div className='grid gap-3 sm:grid-cols-2'>
        <div className='space-y-2'>
          <Label htmlFor='discount'>Discount code</Label>
          <Input
            id='discount'
            value={discountCode}
            onChange={(event) => setDiscountCode(event.target.value.toUpperCase())}
            placeholder='Optional'
          />
        </div>
        <div className='space-y-2'>
          <Label htmlFor='start-date'>Start date</Label>
          <Input
            id='start-date'
            type='date'
            value={startDate}
            onChange={(event) => setStartDate(event.target.value)}
          />
        </div>
      </div>
      <div className='space-y-2'>
        <Label htmlFor='membership-notes'>Notes</Label>
        <Textarea
          id='membership-notes'
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
        />
      </div>
      <DialogFooter>
        <Button type='button' variant='outline' onClick={onDone}>
          Cancel
        </Button>
        <Button type='submit' disabled={mutation.isPending}>
          {mutation.isPending ? 'Saving…' : 'Sell membership'}
        </Button>
      </DialogFooter>
    </form>
  )
}

function FreezeForm({ membership, onDone }: { membership: Membership; onDone: () => void }) {
  const queryClient = useQueryClient()
  const [days, setDays] = useState('7')
  const [reason, setReason] = useState('')

  const mutation = useMutation({
    mutationFn: () =>
      api.post(`/memberships/${membership.id}/freeze`, {
        days: Number(days),
        reason: reason || null,
      }),
    onSuccess: () => {
      toast.success('Membership frozen')
      queryClient.invalidateQueries({ queryKey: ['memberships'] })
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
        <Label htmlFor='freeze-days'>Days</Label>
        <Input
          id='freeze-days'
          type='number'
          min={1}
          max={180}
          required
          value={days}
          onChange={(event) => setDays(event.target.value)}
        />
      </div>
      <div className='space-y-2'>
        <Label htmlFor='freeze-reason'>Reason</Label>
        <Textarea
          id='freeze-reason'
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
      </div>
      <DialogFooter>
        <Button type='button' variant='outline' onClick={onDone}>
          Cancel
        </Button>
        <Button type='submit' disabled={mutation.isPending}>
          {mutation.isPending ? 'Saving…' : 'Freeze'}
        </Button>
      </DialogFooter>
    </form>
  )
}

export function MembershipsPage() {
  const queryClient = useQueryClient()
  const role = useAuthStore((state) => state.auth.user?.role)
  const canManage = can(role, permissions.frontDesk)
  const [status, setStatus] = useState<'all' | MembershipStatus>('all')
  const [skip, setSkip] = useState(0)
  const [saleOpen, setSaleOpen] = useState(false)
  const [freezing, setFreezing] = useState<Membership | null>(null)

  const { data, isLoading, error } = useQuery({
    queryKey: ['memberships', status, skip],
    queryFn: async () => {
      const { data } = await api.get<Page<Membership>>('/memberships', {
        params: { status: status === 'all' ? undefined : status, skip, limit: LIMIT },
      })
      return data
    },
  })

  const action = useMutation({
    mutationFn: ({ id, action }: { id: number; action: 'cancel' | 'unfreeze' }) =>
      api.post(`/memberships/${id}/${action}`),
    onSuccess: (_data, variables) => {
      toast.success(variables.action === 'cancel' ? 'Membership cancelled' : 'Membership resumed')
      queryClient.invalidateQueries({ queryKey: ['memberships'] })
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  return (
    <PageShell
      title='Memberships'
      description='Active subscriptions, freezes and cancellations.'
      actions={
        canManage ? (
          <Button onClick={() => setSaleOpen(true)}>
            <Plus /> Sell membership
          </Button>
        ) : undefined
      }
    >
      <div className='mb-4 flex justify-end'>
        <Select
          value={status}
          onValueChange={(value) => {
            setSkip(0)
            setStatus(value as 'all' | MembershipStatus)
          }}
        >
          <SelectTrigger className='w-44'>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value='all'>All statuses</SelectItem>
            <SelectItem value='active'>Active</SelectItem>
            <SelectItem value='frozen'>Frozen</SelectItem>
            <SelectItem value='expired'>Expired</SelectItem>
            <SelectItem value='cancelled'>Cancelled</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className='rounded-md border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Member</TableHead>
              <TableHead>Plan</TableHead>
              <TableHead>Period</TableHead>
              <TableHead>Paid</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className='text-end'>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((membership) => (
              <TableRow key={membership.id}>
                <TableCell>
                  <div className='font-medium'>{membership.member.full_name}</div>
                  <div className='text-xs text-muted-foreground'>
                    {membership.member.phone}
                  </div>
                </TableCell>
                <TableCell>{membership.plan.name}</TableCell>
                <TableCell className='text-xs'>
                  {formatDate(membership.start_date)} → {formatDate(membership.end_date)}
                </TableCell>
                <TableCell>{formatMoney(membership.price_paid)}</TableCell>
                <TableCell>
                  <Badge
                    variant={
                      membership.status === 'active'
                        ? 'default'
                        : membership.status === 'frozen'
                          ? 'outline'
                          : 'secondary'
                    }
                  >
                    {membership.status}
                  </Badge>
                </TableCell>
                <TableCell className='text-end'>
                  <div className='flex justify-end gap-1'>
                    {canManage && membership.status === 'active' ? (
                      <>
                        <Button
                          variant='ghost'
                          size='icon'
                          title='Freeze'
                          onClick={() => setFreezing(membership)}
                        >
                          <Snowflake />
                        </Button>
                        <Button
                          variant='ghost'
                          size='icon'
                          title='Cancel'
                          onClick={() => {
                            if (window.confirm('Cancel this membership?')) {
                              action.mutate({ id: membership.id, action: 'cancel' })
                            }
                          }}
                        >
                          <XCircle />
                        </Button>
                      </>
                    ) : null}
                    {canManage && membership.status === 'frozen' ? (
                      <Button
                        variant='ghost'
                        size='icon'
                        title='Resume'
                        onClick={() => action.mutate({ id: membership.id, action: 'unfreeze' })}
                      >
                        <Pause />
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
        {data && data.items.length === 0 ? (
          <EmptyState message='No memberships found.' />
        ) : null}
      </div>

      {data ? (
        <Pagination total={data.total} skip={skip} limit={LIMIT} onChange={setSkip} />
      ) : null}

      <Dialog open={saleOpen} onOpenChange={setSaleOpen}>
        <DialogContent className='sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Sell membership</DialogTitle>
            <DialogDescription>Assign a plan and collect payment.</DialogDescription>
          </DialogHeader>
          <SaleForm onDone={() => setSaleOpen(false)} />
        </DialogContent>
      </Dialog>

      <Dialog open={freezing !== null} onOpenChange={(open) => !open && setFreezing(null)}>
        <DialogContent className='sm:max-w-md'>
          <DialogHeader>
            <DialogTitle>Freeze membership</DialogTitle>
            <DialogDescription>
              Pause {freezing?.member.full_name}&apos;s membership and extend its end date.
            </DialogDescription>
          </DialogHeader>
          {freezing ? (
            <FreezeForm membership={freezing} onDone={() => setFreezing(null)} />
          ) : null}
        </DialogContent>
      </Dialog>
    </PageShell>
  )
}
