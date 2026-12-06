import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Pencil, Plus, Power, Search } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage } from '@/lib/api'
import { formatDate } from '@/lib/format'
import type { Page, Role, User } from '@/lib/types'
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

const LIMIT = 20
const STAFF_ROLES: Role[] = ['admin', 'trainer', 'receptionist']

type StaffFormState = {
  email: string
  full_name: string
  role: Role
  password: string
}

function StaffForm({ editing, onDone }: { editing: User | null; onDone: () => void }) {
  const queryClient = useQueryClient()
  const [form, setForm] = useState<StaffFormState>({
    email: editing?.email ?? '',
    full_name: editing?.full_name ?? '',
    role: editing?.role ?? 'receptionist',
    password: '',
  })

  const mutation = useMutation({
    mutationFn: async () => {
      if (editing) {
        const body: Record<string, unknown> = {
          full_name: form.full_name,
          role: form.role,
        }
        if (form.password) body.password = form.password
        return api.patch(`/users/${editing.id}`, body)
      }
      return api.post('/users', form)
    },
    onSuccess: () => {
      toast.success(editing ? 'Staff account updated' : 'Staff account created')
      queryClient.invalidateQueries({ queryKey: ['staff'] })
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
      <div className='grid gap-3 sm:grid-cols-2'>
        <div className='space-y-2'>
          <Label htmlFor='staff-name'>Full name</Label>
          <Input
            id='staff-name'
            required
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
          />
        </div>
        <div className='space-y-2'>
          <Label htmlFor='staff-role'>Role</Label>
          <Select
            value={form.role}
            onValueChange={(value) => setForm({ ...form, role: value as Role })}
          >
            <SelectTrigger id='staff-role' className='w-full'>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {STAFF_ROLES.map((role) => (
                <SelectItem key={role} value={role}>
                  {role}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>
      {editing ? null : (
        <div className='space-y-2'>
          <Label htmlFor='staff-email'>Email</Label>
          <Input
            id='staff-email'
            type='email'
            required
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
          />
        </div>
      )}
      <div className='space-y-2'>
        <Label htmlFor='staff-password'>
          {editing ? 'New password (optional)' : 'Password'}
        </Label>
        <Input
          id='staff-password'
          type='password'
          autoComplete='new-password'
          required={!editing}
          minLength={editing ? undefined : 8}
          value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })}
        />
      </div>
      <DialogFooter>
        <Button type='button' variant='outline' onClick={onDone}>
          Cancel
        </Button>
        <Button type='submit' disabled={mutation.isPending}>
          {mutation.isPending ? 'Saving…' : 'Save account'}
        </Button>
      </DialogFooter>
    </form>
  )
}

export function StaffPage() {
  const queryClient = useQueryClient()
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [skip, setSkip] = useState(0)
  const [createOpen, setCreateOpen] = useState(false)
  const [editing, setEditing] = useState<User | null>(null)

  const { data, isLoading, error } = useQuery({
    queryKey: ['staff', search, skip],
    queryFn: async () => {
      const { data } = await api.get<Page<User>>('/users', {
        params: { search: search || undefined, skip, limit: LIMIT },
      })
      return data
    },
  })

  const toggleActive = useMutation({
    mutationFn: (user: User) => api.patch(`/users/${user.id}`, { is_active: !user.is_active }),
    onSuccess: (_, user) => {
      toast.success(user.is_active ? 'Account deactivated' : 'Account activated')
      queryClient.invalidateQueries({ queryKey: ['staff'] })
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  return (
    <PageShell
      title='Staff'
      description='Accounts for administrators, trainers and front desk staff.'
      actions={
        <Button onClick={() => setCreateOpen(true)}>
          <Plus /> Add staff
        </Button>
      }
    >
      <form
        className='mb-4 flex items-center gap-2'
        onSubmit={(event) => {
          event.preventDefault()
          setSkip(0)
          setSearch(searchInput)
        }}
      >
        <Input
          placeholder='Search by name or email…'
          value={searchInput}
          onChange={(event) => setSearchInput(event.target.value)}
        />
        <Button type='submit' variant='outline'>
          <Search /> Search
        </Button>
      </form>

      <div className='rounded-md border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Account</TableHead>
              <TableHead>Role</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Created</TableHead>
              <TableHead className='text-end'>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((user) => (
              <TableRow key={user.id}>
                <TableCell>
                  <div className='font-medium'>{user.full_name}</div>
                  <div className='text-xs text-muted-foreground'>{user.email}</div>
                </TableCell>
                <TableCell>
                  <Badge variant='outline'>{user.role}</Badge>
                </TableCell>
                <TableCell>
                  <Badge variant={user.is_active ? 'default' : 'secondary'}>
                    {user.is_active ? 'active' : 'inactive'}
                  </Badge>
                </TableCell>
                <TableCell>{formatDate(user.created_at)}</TableCell>
                <TableCell className='text-end'>
                  <div className='flex justify-end gap-1'>
                    <Button variant='ghost' size='icon' onClick={() => setEditing(user)}>
                      <Pencil />
                    </Button>
                    <Button
                      variant='ghost'
                      size='icon'
                      disabled={toggleActive.isPending}
                      title={user.is_active ? 'Deactivate' : 'Activate'}
                      onClick={() => toggleActive.mutate(user)}
                    >
                      <Power />
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {isLoading ? <LoadingState /> : null}
        {error ? <ErrorState message={apiErrorMessage(error)} /> : null}
        {data && data.items.length === 0 ? <EmptyState message='No staff accounts found.' /> : null}
      </div>

      {data ? (
        <Pagination total={data.total} skip={skip} limit={LIMIT} onChange={setSkip} />
      ) : null}

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className='sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Add staff account</DialogTitle>
            <DialogDescription>Create a login for a staff member.</DialogDescription>
          </DialogHeader>
          <StaffForm editing={null} onDone={() => setCreateOpen(false)} />
        </DialogContent>
      </Dialog>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent className='sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Edit staff account</DialogTitle>
            <DialogDescription>Update {editing?.full_name}.</DialogDescription>
          </DialogHeader>
          {editing ? <StaffForm editing={editing} onDone={() => setEditing(null)} /> : null}
        </DialogContent>
      </Dialog>
    </PageShell>
  )
}
