import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Pencil, Plus, Search, UserX } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage } from '@/lib/api'
import { formatDate } from '@/lib/format'
import { can, permissions } from '@/lib/permissions'
import type { Member, MemberStatus, Page } from '@/lib/types'
import { PageShell } from '@/components/layout/page-shell'
import { EmptyState, ErrorState, LoadingState } from '@/components/dojo/data-state'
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

type MemberFormState = {
  first_name: string
  last_name: string
  phone: string
  email: string
  notes: string
}

const emptyForm: MemberFormState = {
  first_name: '',
  last_name: '',
  phone: '',
  email: '',
  notes: '',
}

function MemberForm({
  editing,
  onDone,
}: {
  editing: Member | null
  onDone: () => void
}) {
  const queryClient = useQueryClient()
  const [form, setForm] = useState<MemberFormState>(
    editing
      ? {
          first_name: editing.first_name,
          last_name: editing.last_name,
          phone: editing.phone,
          email: editing.email ?? '',
          notes: editing.notes ?? '',
        }
      : emptyForm
  )

  const mutation = useMutation({
    mutationFn: async (payload: MemberFormState) => {
      const body = { ...payload, email: payload.email || null, notes: payload.notes || null }
      if (editing) return api.patch(`/members/${editing.id}`, body)
      return api.post('/members', body)
    },
    onSuccess: () => {
      toast.success(editing ? 'Member updated' : 'Member created')
      queryClient.invalidateQueries({ queryKey: ['members'] })
      queryClient.invalidateQueries({ queryKey: ['member-select'] })
      onDone()
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  })

  return (
    <form
      className='space-y-4'
      onSubmit={(event) => {
        event.preventDefault()
        mutation.mutate(form)
      }}
    >
      <div className='grid gap-3 sm:grid-cols-2'>
        <div className='space-y-2'>
          <Label htmlFor='first_name'>First name</Label>
          <Input
            id='first_name'
            required
            value={form.first_name}
            onChange={(e) => setForm({ ...form, first_name: e.target.value })}
          />
        </div>
        <div className='space-y-2'>
          <Label htmlFor='last_name'>Last name</Label>
          <Input
            id='last_name'
            required
            value={form.last_name}
            onChange={(e) => setForm({ ...form, last_name: e.target.value })}
          />
        </div>
        <div className='space-y-2'>
          <Label htmlFor='phone'>Phone</Label>
          <Input
            id='phone'
            required
            value={form.phone}
            onChange={(e) => setForm({ ...form, phone: e.target.value })}
          />
        </div>
        <div className='space-y-2'>
          <Label htmlFor='email'>Email (optional)</Label>
          <Input
            id='email'
            type='email'
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
          />
        </div>
      </div>
      <div className='space-y-2'>
        <Label htmlFor='notes'>Notes (optional)</Label>
        <Textarea
          id='notes'
          value={form.notes}
          onChange={(e) => setForm({ ...form, notes: e.target.value })}
        />
      </div>
      <DialogFooter>
        <Button type='button' variant='outline' onClick={onDone}>
          Cancel
        </Button>
        <Button type='submit' disabled={mutation.isPending}>
          {mutation.isPending ? 'Saving…' : 'Save member'}
        </Button>
      </DialogFooter>
    </form>
  )
}

export function MembersPage() {
  const queryClient = useQueryClient()
  const role = useAuthStore((state) => state.auth.user?.role)
  const canManage = can(role, permissions.frontDesk)
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<'all' | MemberStatus>('all')
  const [skip, setSkip] = useState(0)
  const [createOpen, setCreateOpen] = useState(false)
  const [editing, setEditing] = useState<Member | null>(null)

  const { data, isLoading, error } = useQuery({
    queryKey: ['members', search, status, skip],
    queryFn: async () => {
      const { data } = await api.get<Page<Member>>('/members', {
        params: {
          search: search || undefined,
          status: status === 'all' ? undefined : status,
          skip,
          limit: LIMIT,
        },
      })
      return data
    },
  })

  const deactivate = useMutation({
    mutationFn: (memberId: number) => api.delete(`/members/${memberId}`),
    onSuccess: () => {
      toast.success('Member deactivated')
      queryClient.invalidateQueries({ queryKey: ['members'] })
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  function deactivateMember(member: Member) {
    if (!window.confirm(`Deactivate ${member.full_name}?`)) return
    deactivate.mutate(member.id)
  }

  return (
    <PageShell
      title='Members'
      description='Registry, contact details and membership status.'
      actions={
        canManage ? (
          <Button onClick={() => setCreateOpen(true)}>
            <Plus /> Add member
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
            placeholder='Search name, phone or email…'
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
          />
          <Button type='submit' variant='outline'>
            <Search /> Search
          </Button>
        </form>
        <Select
          value={status}
          onValueChange={(value) => {
            setSkip(0)
            setStatus(value as 'all' | MemberStatus)
          }}
        >
          <SelectTrigger className='w-40'>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value='all'>All statuses</SelectItem>
            <SelectItem value='active'>Active</SelectItem>
            <SelectItem value='inactive'>Inactive</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className='rounded-md border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Member</TableHead>
              <TableHead>Phone</TableHead>
              <TableHead>Joined</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className='text-end'>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((member) => (
              <TableRow key={member.id}>
                <TableCell>
                  <div className='font-medium'>{member.full_name}</div>
                  <div className='text-xs text-muted-foreground'>
                    {member.email ?? 'No email'}
                  </div>
                </TableCell>
                <TableCell>{member.phone}</TableCell>
                <TableCell>{formatDate(member.joined_at)}</TableCell>
                <TableCell>
                  <Badge variant={member.status === 'active' ? 'default' : 'secondary'}>
                    {member.status}
                  </Badge>
                </TableCell>
                <TableCell className='text-end'>
                  {canManage ? (
                    <div className='flex justify-end gap-1'>
                      <Button variant='ghost' size='icon' onClick={() => setEditing(member)}>
                        <Pencil />
                      </Button>
                      <Button
                        variant='ghost'
                        size='icon'
                        disabled={member.status === 'inactive' || deactivate.isPending}
                        onClick={() => deactivateMember(member)}
                      >
                        <UserX />
                      </Button>
                    </div>
                  ) : null}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {isLoading ? <LoadingState /> : null}
        {error ? <ErrorState message={apiErrorMessage(error)} /> : null}
        {data && data.items.length === 0 ? <EmptyState message='No members found.' /> : null}
      </div>

      {data ? (
        <Pagination total={data.total} skip={skip} limit={LIMIT} onChange={setSkip} />
      ) : null}

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className='sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Add member</DialogTitle>
            <DialogDescription>Create a member record at the front desk.</DialogDescription>
          </DialogHeader>
          <MemberForm editing={null} onDone={() => setCreateOpen(false)} />
        </DialogContent>
      </Dialog>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent className='sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Edit member</DialogTitle>
            <DialogDescription>Update {editing?.full_name}.</DialogDescription>
          </DialogHeader>
          {editing ? <MemberForm editing={editing} onDone={() => setEditing(null)} /> : null}
        </DialogContent>
      </Dialog>
    </PageShell>
  )
}
