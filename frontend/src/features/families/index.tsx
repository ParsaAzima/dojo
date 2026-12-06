import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Pencil, Plus, Search, UserMinus, Users } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage } from '@/lib/api'
import { formatDate, formatMoney } from '@/lib/format'
import { can, permissions } from '@/lib/permissions'
import type { Family, FamilySummary, Member, Page, Payment } from '@/lib/types'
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
import { Textarea } from '@/components/ui/textarea'
import { useAuthStore } from '@/stores/auth-store'

const LIMIT = 20

function FamilyForm({ editing, onDone }: { editing: Family | null; onDone: () => void }) {
  const queryClient = useQueryClient()
  const [name, setName] = useState(editing?.name ?? '')
  const [email, setEmail] = useState(editing?.billing_email ?? '')
  const [phone, setPhone] = useState(editing?.billing_phone ?? '')
  const [notes, setNotes] = useState(editing?.notes ?? '')

  const mutation = useMutation({
    mutationFn: () => {
      const body = {
        name,
        billing_email: email || null,
        billing_phone: phone || null,
        notes: notes || null,
      }
      return editing ? api.patch(`/families/${editing.id}`, body) : api.post('/families', body)
    },
    onSuccess: () => {
      toast.success(editing ? 'Family updated' : 'Family created')
      queryClient.invalidateQueries({ queryKey: ['families'] })
      queryClient.invalidateQueries({ queryKey: ['family', editing?.id] })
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
        <Label htmlFor='family-name'>Name</Label>
        <Input
          id='family-name'
          required
          minLength={2}
          maxLength={120}
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder='Hosseini household'
        />
      </div>
      <div className='grid gap-3 sm:grid-cols-2'>
        <div className='space-y-2'>
          <Label htmlFor='family-email'>Billing email</Label>
          <Input
            id='family-email'
            type='email'
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder='Optional'
          />
        </div>
        <div className='space-y-2'>
          <Label htmlFor='family-phone'>Billing phone</Label>
          <Input
            id='family-phone'
            maxLength={30}
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
            placeholder='Optional'
          />
        </div>
      </div>
      <div className='space-y-2'>
        <Label htmlFor='family-notes'>Notes</Label>
        <Textarea
          id='family-notes'
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
        />
      </div>
      <DialogFooter>
        <Button type='button' variant='outline' onClick={onDone}>
          Cancel
        </Button>
        <Button type='submit' disabled={mutation.isPending}>
          {mutation.isPending ? 'Saving…' : 'Save family'}
        </Button>
      </DialogFooter>
    </form>
  )
}

function FamilyDetail({
  familyId,
  canManage,
  onEdit,
}: {
  familyId: number
  canManage: boolean
  onEdit: (family: Family) => void
}) {
  const queryClient = useQueryClient()
  const [memberId, setMemberId] = useState<number | null>(null)

  const { data: family, isLoading, error } = useQuery({
    queryKey: ['family', familyId],
    queryFn: async () => {
      const { data } = await api.get<Family>(`/families/${familyId}`)
      return data
    },
  })

  const { data: summary } = useQuery({
    queryKey: ['family', familyId, 'summary'],
    queryFn: async () => {
      const { data } = await api.get<FamilySummary>(`/families/${familyId}/summary`)
      return data
    },
  })

  const { data: payments } = useQuery({
    queryKey: ['family', familyId, 'payments'],
    queryFn: async () => {
      const { data } = await api.get<Page<Payment>>(`/families/${familyId}/payments`, {
        params: { limit: 5 },
      })
      return data
    },
  })

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['family', familyId] })
    queryClient.invalidateQueries({ queryKey: ['families'] })
  }

  const attach = useMutation({
    mutationFn: () => api.post(`/families/${familyId}/members`, { member_id: memberId }),
    onSuccess: () => {
      toast.success('Member added to family')
      setMemberId(null)
      refresh()
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  const detach = useMutation({
    mutationFn: (id: number) => api.delete(`/families/${familyId}/members/${id}`),
    onSuccess: () => {
      toast.success('Member removed from family')
      refresh()
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  if (isLoading) return <LoadingState />
  if (error) return <ErrorState message={apiErrorMessage(error)} />
  if (!family) return null

  return (
    <div className='space-y-5'>
      <div className='grid gap-3 sm:grid-cols-4'>
        <div className='rounded-md border p-3'>
          <div className='text-xs text-muted-foreground'>Members</div>
          <div className='text-lg font-semibold'>{summary?.member_count ?? family.members.length}</div>
        </div>
        <div className='rounded-md border p-3'>
          <div className='text-xs text-muted-foreground'>Active members</div>
          <div className='text-lg font-semibold'>{summary?.active_member_count ?? '—'}</div>
        </div>
        <div className='rounded-md border p-3'>
          <div className='text-xs text-muted-foreground'>Active memberships</div>
          <div className='text-lg font-semibold'>{summary?.active_membership_count ?? '—'}</div>
        </div>
        <div className='rounded-md border p-3'>
          <div className='text-xs text-muted-foreground'>Total paid</div>
          <div className='text-lg font-semibold'>
            {summary ? formatMoney(summary.total_paid) : '—'}
          </div>
        </div>
      </div>

      <div className='grid gap-2 text-sm sm:grid-cols-2'>
        <div>
          <span className='text-muted-foreground'>Billing email: </span>
          {family.billing_email ?? '—'}
        </div>
        <div>
          <span className='text-muted-foreground'>Billing phone: </span>
          {family.billing_phone ?? '—'}
        </div>
      </div>
      {family.notes ? <p className='text-sm text-muted-foreground'>{family.notes}</p> : null}

      <div>
        <div className='mb-2 flex items-center justify-between'>
          <h3 className='text-sm font-semibold'>Members</h3>
          {canManage ? (
            <Button variant='outline' size='sm' onClick={() => onEdit(family)}>
              <Pencil /> Edit family
            </Button>
          ) : null}
        </div>
        <div className='rounded-md border'>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Member</TableHead>
                <TableHead>Phone</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className='text-end'>Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {family.members.map((member: Member) => (
                <TableRow key={member.id}>
                  <TableCell className='font-medium'>{member.full_name}</TableCell>
                  <TableCell>{member.phone}</TableCell>
                  <TableCell>
                    <Badge variant={member.status === 'active' ? 'default' : 'secondary'}>
                      {member.status}
                    </Badge>
                  </TableCell>
                  <TableCell className='text-end'>
                    {canManage ? (
                      <Button
                        variant='ghost'
                        size='icon'
                        title='Remove from family'
                        disabled={detach.isPending}
                        onClick={() => detach.mutate(member.id)}
                      >
                        <UserMinus />
                      </Button>
                    ) : null}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {family.members.length === 0 ? (
            <EmptyState message='No members in this family yet.' />
          ) : null}
        </div>
      </div>

      {canManage && family.is_active ? (
        <div className='space-y-2'>
          <h3 className='text-sm font-semibold'>Add member</h3>
          <MemberSelect value={memberId} onChange={setMemberId} />
          <Button
            size='sm'
            disabled={!memberId || attach.isPending}
            onClick={() => attach.mutate()}
          >
            {attach.isPending ? 'Adding…' : 'Add to family'}
          </Button>
        </div>
      ) : null}

      <div>
        <h3 className='mb-2 text-sm font-semibold'>Recent payments</h3>
        {payments && payments.items.length > 0 ? (
          <div className='rounded-md border'>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Member</TableHead>
                  <TableHead>Amount</TableHead>
                  <TableHead>Method</TableHead>
                  <TableHead>Date</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {payments.items.map((payment) => (
                  <TableRow key={payment.id}>
                    <TableCell>{payment.member.full_name}</TableCell>
                    <TableCell>{formatMoney(payment.amount)}</TableCell>
                    <TableCell>{payment.method}</TableCell>
                    <TableCell className='text-xs'>{formatDate(payment.paid_at)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        ) : (
          <EmptyState message='No payments recorded for this family.' />
        )}
      </div>
    </div>
  )
}

export function FamiliesPage() {
  const role = useAuthStore((state) => state.auth.user?.role)
  const canManage = can(role, permissions.frontDesk)
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [activeOnly, setActiveOnly] = useState(false)
  const [skip, setSkip] = useState(0)
  const [createOpen, setCreateOpen] = useState(false)
  const [editing, setEditing] = useState<Family | null>(null)
  const [detailId, setDetailId] = useState<number | null>(null)

  const { data, isLoading, error } = useQuery({
    queryKey: ['families', search, activeOnly, skip],
    queryFn: async () => {
      const { data } = await api.get<Page<Family>>('/families', {
        params: { search: search || undefined, active_only: activeOnly, skip, limit: LIMIT },
      })
      return data
    },
  })

  return (
    <PageShell
      title='Families'
      description='Shared billing accounts for households and groups.'
      actions={
        canManage ? (
          <Button onClick={() => setCreateOpen(true)}>
            <Plus /> Add family
          </Button>
        ) : undefined
      }
    >
      <div className='mb-4 flex flex-wrap items-center gap-2'>
        <form
          className='flex flex-1 items-center gap-2'
          onSubmit={(event) => {
            event.preventDefault()
            setSkip(0)
            setSearch(searchInput)
          }}
        >
          <Input
            placeholder='Search by name, email or phone…'
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
          />
          <Button type='submit' variant='outline'>
            <Search /> Search
          </Button>
        </form>
        <Button
          variant='outline'
          onClick={() => {
            setSkip(0)
            setActiveOnly(!activeOnly)
          }}
        >
          {activeOnly ? 'Show all' : 'Active only'}
        </Button>
      </div>

      <div className='rounded-md border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Family</TableHead>
              <TableHead>Billing contact</TableHead>
              <TableHead>Members</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Created</TableHead>
              <TableHead className='text-end'>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((family) => (
              <TableRow key={family.id}>
                <TableCell className='font-medium'>{family.name}</TableCell>
                <TableCell className='text-sm'>
                  <div>{family.billing_email ?? '—'}</div>
                  <div className='text-xs text-muted-foreground'>
                    {family.billing_phone ?? '—'}
                  </div>
                </TableCell>
                <TableCell>{family.members.length}</TableCell>
                <TableCell>
                  <Badge variant={family.is_active ? 'default' : 'secondary'}>
                    {family.is_active ? 'active' : 'inactive'}
                  </Badge>
                </TableCell>
                <TableCell className='text-xs'>{formatDate(family.created_at)}</TableCell>
                <TableCell className='text-end'>
                  <div className='flex justify-end gap-1'>
                    <Button
                      variant='ghost'
                      size='sm'
                      onClick={() => setDetailId(family.id)}
                    >
                      <Users /> Open
                    </Button>
                    {canManage ? (
                      <Button variant='ghost' size='icon' onClick={() => setEditing(family)}>
                        <Pencil />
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
        {data && data.items.length === 0 ? <EmptyState message='No families found.' /> : null}
      </div>

      {data ? (
        <Pagination total={data.total} skip={skip} limit={LIMIT} onChange={setSkip} />
      ) : null}

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className='max-h-[90vh] overflow-y-auto sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Add family</DialogTitle>
            <DialogDescription>Open a billing account for several members.</DialogDescription>
          </DialogHeader>
          <FamilyForm editing={null} onDone={() => setCreateOpen(false)} />
        </DialogContent>
      </Dialog>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent className='max-h-[90vh] overflow-y-auto sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Edit {editing?.name}</DialogTitle>
            <DialogDescription>Name and billing contact details.</DialogDescription>
          </DialogHeader>
          {editing ? (
            <FamilyForm editing={editing} onDone={() => setEditing(null)} />
          ) : null}
        </DialogContent>
      </Dialog>

      <Dialog open={detailId !== null} onOpenChange={(open) => !open && setDetailId(null)}>
        <DialogContent className='max-h-[90vh] overflow-y-auto sm:max-w-2xl'>
          <DialogHeader>
            <DialogTitle>
              {data?.items.find((family) => family.id === detailId)?.name ?? 'Family'}
            </DialogTitle>
            <DialogDescription>Members, billing and recent payments.</DialogDescription>
          </DialogHeader>
          {detailId !== null ? (
            <FamilyDetail
              familyId={detailId}
              canManage={canManage}
              onEdit={(family) => {
                setDetailId(null)
                setEditing(family)
              }}
            />
          ) : null}
        </DialogContent>
      </Dialog>
    </PageShell>
  )
}
