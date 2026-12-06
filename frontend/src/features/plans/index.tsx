import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Pencil, Plus, Power } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage } from '@/lib/api'
import { formatMoney } from '@/lib/format'
import { can, permissions } from '@/lib/permissions'
import type { Page, Plan } from '@/lib/types'
import { PageShell } from '@/components/layout/page-shell'
import { EmptyState, ErrorState, LoadingState } from '@/components/dojo/data-state'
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

type PlanFormState = {
  name: string
  duration_days: string
  price: string
  sessions_limit: string
  description: string
}

const emptyForm: PlanFormState = {
  name: '',
  duration_days: '30',
  price: '0',
  sessions_limit: '',
  description: '',
}

function PlanForm({ editing, onDone }: { editing: Plan | null; onDone: () => void }) {
  const queryClient = useQueryClient()
  const [form, setForm] = useState<PlanFormState>(
    editing
      ? {
          name: editing.name,
          duration_days: String(editing.duration_days),
          price: editing.price,
          sessions_limit: editing.sessions_limit ? String(editing.sessions_limit) : '',
          description: editing.description ?? '',
        }
      : emptyForm
  )

  const mutation = useMutation({
    mutationFn: async () => {
      const body = {
        name: form.name,
        duration_days: Number(form.duration_days),
        price: form.price,
        sessions_limit: form.sessions_limit ? Number(form.sessions_limit) : null,
        description: form.description || null,
      }
      if (editing) return api.patch(`/plans/${editing.id}`, body)
      return api.post('/plans', body)
    },
    onSuccess: () => {
      toast.success(editing ? 'Plan updated' : 'Plan created')
      queryClient.invalidateQueries({ queryKey: ['plans'] })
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
        <Label htmlFor='plan-name'>Name</Label>
        <Input
          id='plan-name'
          required
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
      </div>
      <div className='grid gap-3 sm:grid-cols-3'>
        <div className='space-y-2'>
          <Label htmlFor='duration'>Duration (days)</Label>
          <Input
            id='duration'
            type='number'
            min={1}
            required
            value={form.duration_days}
            onChange={(e) => setForm({ ...form, duration_days: e.target.value })}
          />
        </div>
        <div className='space-y-2'>
          <Label htmlFor='price'>Price</Label>
          <Input
            id='price'
            type='number'
            min={0}
            step='0.01'
            required
            value={form.price}
            onChange={(e) => setForm({ ...form, price: e.target.value })}
          />
        </div>
        <div className='space-y-2'>
          <Label htmlFor='sessions'>Session limit</Label>
          <Input
            id='sessions'
            type='number'
            min={1}
            placeholder='Unlimited'
            value={form.sessions_limit}
            onChange={(e) => setForm({ ...form, sessions_limit: e.target.value })}
          />
        </div>
      </div>
      <div className='space-y-2'>
        <Label htmlFor='plan-description'>Description</Label>
        <Textarea
          id='plan-description'
          value={form.description}
          onChange={(e) => setForm({ ...form, description: e.target.value })}
        />
      </div>
      <DialogFooter>
        <Button type='button' variant='outline' onClick={onDone}>
          Cancel
        </Button>
        <Button type='submit' disabled={mutation.isPending}>
          {mutation.isPending ? 'Saving…' : 'Save plan'}
        </Button>
      </DialogFooter>
    </form>
  )
}

export function PlansPage() {
  const queryClient = useQueryClient()
  const role = useAuthStore((state) => state.auth.user?.role)
  const canManage = can(role, permissions.adminOnly)
  const [createOpen, setCreateOpen] = useState(false)
  const [editing, setEditing] = useState<Plan | null>(null)
  const [includeInactive, setIncludeInactive] = useState(true)

  const { data, isLoading, error } = useQuery({
    queryKey: ['plans', includeInactive],
    queryFn: async () => {
      const { data } = await api.get<Page<Plan>>('/plans', {
        params: { include_inactive: includeInactive, limit: 200 },
      })
      return data
    },
  })

  const deactivate = useMutation({
    mutationFn: (planId: number) => api.delete(`/plans/${planId}`),
    onSuccess: () => {
      toast.success('Plan deactivated')
      queryClient.invalidateQueries({ queryKey: ['plans'] })
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  return (
    <PageShell
      title='Plans'
      description='Membership products, prices and duration.'
      actions={
        <>
          <Button variant='outline' onClick={() => setIncludeInactive(!includeInactive)}>
            {includeInactive ? 'Hide inactive' : 'Show inactive'}
          </Button>
          {canManage ? (
            <Button onClick={() => setCreateOpen(true)}>
              <Plus /> Add plan
            </Button>
          ) : null}
        </>
      }
    >
      <div className='rounded-md border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Plan</TableHead>
              <TableHead>Duration</TableHead>
              <TableHead>Price</TableHead>
              <TableHead>Sessions</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className='text-end'>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((plan) => (
              <TableRow key={plan.id}>
                <TableCell>
                  <div className='font-medium'>{plan.name}</div>
                  <div className='text-xs text-muted-foreground'>
                    {plan.description ?? '—'}
                  </div>
                </TableCell>
                <TableCell>{plan.duration_days} days</TableCell>
                <TableCell>{formatMoney(plan.price)}</TableCell>
                <TableCell>{plan.sessions_limit ?? 'Unlimited'}</TableCell>
                <TableCell>
                  <Badge variant={plan.is_active ? 'default' : 'secondary'}>
                    {plan.is_active ? 'active' : 'inactive'}
                  </Badge>
                </TableCell>
                <TableCell className='text-end'>
                  {canManage ? (
                    <div className='flex justify-end gap-1'>
                      <Button variant='ghost' size='icon' onClick={() => setEditing(plan)}>
                        <Pencil />
                      </Button>
                      <Button
                        variant='ghost'
                        size='icon'
                        disabled={!plan.is_active || deactivate.isPending}
                        onClick={() => {
                          if (window.confirm(`Deactivate ${plan.name}?`)) deactivate.mutate(plan.id)
                        }}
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
        {data && data.items.length === 0 ? <EmptyState message='No plans yet.' /> : null}
      </div>

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className='sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Add plan</DialogTitle>
            <DialogDescription>Define a membership product.</DialogDescription>
          </DialogHeader>
          <PlanForm editing={null} onDone={() => setCreateOpen(false)} />
        </DialogContent>
      </Dialog>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent className='sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Edit plan</DialogTitle>
            <DialogDescription>Update {editing?.name}.</DialogDescription>
          </DialogHeader>
          {editing ? <PlanForm editing={editing} onDone={() => setEditing(null)} /> : null}
        </DialogContent>
      </Dialog>
    </PageShell>
  )
}
