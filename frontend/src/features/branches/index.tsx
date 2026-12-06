import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Pencil, Plus, Power } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage } from '@/lib/api'
import { can, permissions } from '@/lib/permissions'
import type { Branch, Page } from '@/lib/types'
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

function BranchForm({ editing, onDone }: { editing: Branch | null; onDone: () => void }) {
  const queryClient = useQueryClient()
  const [name, setName] = useState(editing?.name ?? '')
  const [address, setAddress] = useState(editing?.address ?? '')
  const [phone, setPhone] = useState(editing?.phone ?? '')

  const mutation = useMutation({
    mutationFn: () => {
      const body = {
        name,
        address: address || null,
        phone: phone || null,
      }
      return editing ? api.patch(`/branches/${editing.id}`, body) : api.post('/branches', body)
    },
    onSuccess: () => {
      toast.success(editing ? 'Branch updated' : 'Branch created')
      queryClient.invalidateQueries({ queryKey: ['branches'] })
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
        <Label htmlFor='branch-name'>Name</Label>
        <Input
          id='branch-name'
          required
          minLength={2}
          maxLength={120}
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder='Downtown'
        />
      </div>
      <div className='space-y-2'>
        <Label htmlFor='branch-phone'>Phone</Label>
        <Input
          id='branch-phone'
          maxLength={30}
          value={phone}
          onChange={(event) => setPhone(event.target.value)}
          placeholder='Optional'
        />
      </div>
      <div className='space-y-2'>
        <Label htmlFor='branch-address'>Address</Label>
        <Textarea
          id='branch-address'
          value={address}
          onChange={(event) => setAddress(event.target.value)}
          placeholder='Optional'
        />
      </div>
      <DialogFooter>
        <Button type='button' variant='outline' onClick={onDone}>
          Cancel
        </Button>
        <Button type='submit' disabled={mutation.isPending}>
          {mutation.isPending ? 'Saving…' : 'Save branch'}
        </Button>
      </DialogFooter>
    </form>
  )
}

export function BranchesPage() {
  const queryClient = useQueryClient()
  const role = useAuthStore((state) => state.auth.user?.role)
  const canManage = can(role, permissions.adminOnly)
  const [activeOnly, setActiveOnly] = useState(false)
  const [skip, setSkip] = useState(0)
  const [createOpen, setCreateOpen] = useState(false)
  const [editing, setEditing] = useState<Branch | null>(null)

  const { data, isLoading, error } = useQuery({
    queryKey: ['branches', activeOnly, skip],
    queryFn: async () => {
      const { data } = await api.get<Page<Branch>>('/branches', {
        params: { active_only: activeOnly, skip, limit: LIMIT },
      })
      return data
    },
  })

  const toggle = useMutation({
    mutationFn: (branch: Branch) =>
      api.patch(`/branches/${branch.id}`, { is_active: !branch.is_active }),
    onSuccess: (_, branch) => {
      toast.success(branch.is_active ? 'Branch deactivated' : 'Branch activated')
      queryClient.invalidateQueries({ queryKey: ['branches'] })
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  return (
    <PageShell
      title='Branches'
      description='Locations the club operates from. Staff and members can be assigned to a branch.'
      actions={
        canManage ? (
          <Button onClick={() => setCreateOpen(true)}>
            <Plus /> Add branch
          </Button>
        ) : undefined
      }
    >
      <div className='mb-4 flex justify-end'>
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
              <TableHead>Branch</TableHead>
              <TableHead>Phone</TableHead>
              <TableHead>Address</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className='text-end'>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((branch) => (
              <TableRow key={branch.id}>
                <TableCell className='font-medium'>{branch.name}</TableCell>
                <TableCell>{branch.phone ?? '—'}</TableCell>
                <TableCell className='max-w-md truncate text-sm text-muted-foreground'>
                  {branch.address ?? '—'}
                </TableCell>
                <TableCell>
                  <Badge variant={branch.is_active ? 'default' : 'secondary'}>
                    {branch.is_active ? 'active' : 'inactive'}
                  </Badge>
                </TableCell>
                <TableCell className='text-end'>
                  {canManage ? (
                    <div className='flex justify-end gap-1'>
                      <Button variant='ghost' size='icon' onClick={() => setEditing(branch)}>
                        <Pencil />
                      </Button>
                      <Button
                        variant='ghost'
                        size='icon'
                        title={branch.is_active ? 'Deactivate' : 'Activate'}
                        disabled={toggle.isPending}
                        onClick={() => toggle.mutate(branch)}
                      >
                        <Power />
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
        {data && data.items.length === 0 ? <EmptyState message='No branches yet.' /> : null}
      </div>

      {data ? (
        <Pagination total={data.total} skip={skip} limit={LIMIT} onChange={setSkip} />
      ) : null}

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className='sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Add branch</DialogTitle>
            <DialogDescription>Name the location; details can be filled in later.</DialogDescription>
          </DialogHeader>
          <BranchForm editing={null} onDone={() => setCreateOpen(false)} />
        </DialogContent>
      </Dialog>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent className='sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Edit {editing?.name}</DialogTitle>
            <DialogDescription>Contact details of this location.</DialogDescription>
          </DialogHeader>
          {editing ? (
            <BranchForm editing={editing} onDone={() => setEditing(null)} />
          ) : null}
        </DialogContent>
      </Dialog>
    </PageShell>
  )
}
