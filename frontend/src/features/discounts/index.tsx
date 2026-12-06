import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Pencil, Plus, Power, Search } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage } from '@/lib/api'
import { formatDate, formatMoney } from '@/lib/format'
import { can, permissions } from '@/lib/permissions'
import type { DiscountCode, Page, Plan } from '@/lib/types'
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

function valueLabel(discount: DiscountCode): string {
  if (discount.percent_off !== null) return `${discount.percent_off}%`
  if (discount.amount_off !== null) return formatMoney(discount.amount_off)
  return '—'
}

function DiscountForm({
  editing,
  plans,
  onDone,
}: {
  editing: DiscountCode | null
  plans: Plan[]
  onDone: () => void
}) {
  const queryClient = useQueryClient()
  const [code, setCode] = useState(editing?.code ?? '')
  const [kind, setKind] = useState<'percent' | 'amount'>(
    editing?.amount_off ? 'amount' : 'percent'
  )
  const [value, setValue] = useState(
    editing?.percent_off != null
      ? String(editing.percent_off)
      : (editing?.amount_off ?? '')
  )
  const [planId, setPlanId] = useState<string>(
    editing?.plan_id ? String(editing.plan_id) : 'all'
  )
  const [validFrom, setValidFrom] = useState(editing?.valid_from ?? '')
  const [validUntil, setValidUntil] = useState(editing?.valid_until ?? '')
  const [maxUses, setMaxUses] = useState(
    editing?.max_uses != null ? String(editing.max_uses) : ''
  )
  const [description, setDescription] = useState(editing?.description ?? '')

  const mutation = useMutation({
    mutationFn: async () => {
      if (editing) {
        return api.patch(`/discounts/${editing.id}`, {
          description: description || null,
          valid_until: validUntil || null,
          max_uses: maxUses ? Number(maxUses) : null,
        })
      }
      return api.post('/discounts', {
        code,
        description: description || null,
        percent_off: kind === 'percent' ? Number(value) : null,
        amount_off: kind === 'amount' ? value : null,
        plan_id: planId === 'all' ? null : Number(planId),
        valid_from: validFrom || null,
        valid_until: validUntil || null,
        max_uses: maxUses ? Number(maxUses) : null,
      })
    },
    onSuccess: () => {
      toast.success(editing ? 'Discount updated' : 'Discount created')
      queryClient.invalidateQueries({ queryKey: ['discounts'] })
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
      {editing ? null : (
        <div className='grid gap-3 sm:grid-cols-2'>
          <div className='space-y-2'>
            <Label htmlFor='discount-code'>Code</Label>
            <Input
              id='discount-code'
              required
              minLength={3}
              maxLength={40}
              value={code}
              onChange={(event) => setCode(event.target.value.toUpperCase())}
              placeholder='SUMMER20'
            />
          </div>
          <div className='space-y-2'>
            <Label>Applies to</Label>
            <Select value={planId} onValueChange={setPlanId}>
              <SelectTrigger className='w-full'>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value='all'>All plans</SelectItem>
                {plans.map((plan) => (
                  <SelectItem key={plan.id} value={String(plan.id)}>
                    {plan.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className='space-y-2'>
            <Label>Discount type</Label>
            <Select
              value={kind}
              onValueChange={(next) => setKind(next as 'percent' | 'amount')}
            >
              <SelectTrigger className='w-full'>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value='percent'>Percentage</SelectItem>
                <SelectItem value='amount'>Fixed amount</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className='space-y-2'>
            <Label htmlFor='discount-value'>
              {kind === 'percent' ? 'Percent off' : 'Amount off'}
            </Label>
            <Input
              id='discount-value'
              type='number'
              min={1}
              max={kind === 'percent' ? 100 : undefined}
              step={kind === 'percent' ? 1 : '0.01'}
              required
              value={value}
              onChange={(event) => setValue(event.target.value)}
            />
          </div>
        </div>
      )}
      <div className='grid gap-3 sm:grid-cols-3'>
        {editing ? null : (
          <div className='space-y-2'>
            <Label htmlFor='valid-from'>Valid from</Label>
            <Input
              id='valid-from'
              type='date'
              value={validFrom}
              onChange={(event) => setValidFrom(event.target.value)}
            />
          </div>
        )}
        <div className='space-y-2'>
          <Label htmlFor='valid-until'>Valid until</Label>
          <Input
            id='valid-until'
            type='date'
            value={validUntil}
            onChange={(event) => setValidUntil(event.target.value)}
          />
        </div>
        <div className='space-y-2'>
          <Label htmlFor='max-uses'>Max uses</Label>
          <Input
            id='max-uses'
            type='number'
            min={1}
            placeholder='Unlimited'
            value={maxUses}
            onChange={(event) => setMaxUses(event.target.value)}
          />
        </div>
      </div>
      <div className='space-y-2'>
        <Label htmlFor='discount-description'>Description</Label>
        <Textarea
          id='discount-description'
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </div>
      <DialogFooter>
        <Button type='button' variant='outline' onClick={onDone}>
          Cancel
        </Button>
        <Button type='submit' disabled={mutation.isPending}>
          {mutation.isPending ? 'Saving…' : 'Save code'}
        </Button>
      </DialogFooter>
    </form>
  )
}

export function DiscountsPage() {
  const queryClient = useQueryClient()
  const role = useAuthStore((state) => state.auth.user?.role)
  const canManage = can(role, permissions.adminOnly)
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [activeOnly, setActiveOnly] = useState(false)
  const [skip, setSkip] = useState(0)
  const [createOpen, setCreateOpen] = useState(false)
  const [editing, setEditing] = useState<DiscountCode | null>(null)

  const { data, isLoading, error } = useQuery({
    queryKey: ['discounts', search, activeOnly, skip],
    queryFn: async () => {
      const { data } = await api.get<Page<DiscountCode>>('/discounts', {
        params: { search: search || undefined, active_only: activeOnly, skip, limit: LIMIT },
      })
      return data
    },
  })

  const { data: plans } = useQuery({
    queryKey: ['plans', 'active'],
    queryFn: async () => {
      const { data } = await api.get<Page<Plan>>('/plans', {
        params: { include_inactive: true, limit: 200 },
      })
      return data.items
    },
  })

  const toggle = useMutation({
    mutationFn: (discount: DiscountCode) =>
      api.patch(`/discounts/${discount.id}`, { is_active: !discount.is_active }),
    onSuccess: (_, discount) => {
      toast.success(discount.is_active ? 'Discount deactivated' : 'Discount activated')
      queryClient.invalidateQueries({ queryKey: ['discounts'] })
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  return (
    <PageShell
      title='Discounts'
      description='Promotional codes applied when selling a membership.'
      actions={
        canManage ? (
          <Button onClick={() => setCreateOpen(true)}>
            <Plus /> Add code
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
            placeholder='Search codes…'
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
              <TableHead>Code</TableHead>
              <TableHead>Value</TableHead>
              <TableHead>Scope</TableHead>
              <TableHead>Validity</TableHead>
              <TableHead>Used</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className='text-end'>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((discount) => (
              <TableRow key={discount.id}>
                <TableCell>
                  <div className='font-medium'>{discount.code}</div>
                  <div className='text-xs text-muted-foreground'>
                    {discount.description ?? '—'}
                  </div>
                </TableCell>
                <TableCell>{valueLabel(discount)}</TableCell>
                <TableCell>
                  {discount.plan_id
                    ? (plans?.find((plan) => plan.id === discount.plan_id)?.name ??
                      `Plan #${discount.plan_id}`)
                    : 'All plans'}
                </TableCell>
                <TableCell className='text-xs'>
                  {formatDate(discount.valid_from)} → {formatDate(discount.valid_until)}
                </TableCell>
                <TableCell>
                  {discount.times_used}
                  {discount.max_uses ? ` / ${discount.max_uses}` : ''}
                </TableCell>
                <TableCell>
                  <Badge variant={discount.is_active ? 'default' : 'secondary'}>
                    {discount.is_active ? 'active' : 'inactive'}
                  </Badge>
                </TableCell>
                <TableCell className='text-end'>
                  {canManage ? (
                    <div className='flex justify-end gap-1'>
                      <Button variant='ghost' size='icon' onClick={() => setEditing(discount)}>
                        <Pencil />
                      </Button>
                      <Button
                        variant='ghost'
                        size='icon'
                        title={discount.is_active ? 'Deactivate' : 'Activate'}
                        disabled={toggle.isPending}
                        onClick={() => toggle.mutate(discount)}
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
        {data && data.items.length === 0 ? (
          <EmptyState message='No discount codes found.' />
        ) : null}
      </div>

      {data ? (
        <Pagination total={data.total} skip={skip} limit={LIMIT} onChange={setSkip} />
      ) : null}

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className='max-h-[90vh] overflow-y-auto sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Add discount code</DialogTitle>
            <DialogDescription>Percentage or fixed-amount promotion.</DialogDescription>
          </DialogHeader>
          <DiscountForm editing={null} plans={plans ?? []} onDone={() => setCreateOpen(false)} />
        </DialogContent>
      </Dialog>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent className='max-h-[90vh] overflow-y-auto sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Edit {editing?.code}</DialogTitle>
            <DialogDescription>Validity, usage cap and description.</DialogDescription>
          </DialogHeader>
          {editing ? (
            <DiscountForm
              editing={editing}
              plans={plans ?? []}
              onDone={() => setEditing(null)}
            />
          ) : null}
        </DialogContent>
      </Dialog>
    </PageShell>
  )
}
