import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, Plus, RotateCcw } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage, downloadFile } from '@/lib/api'
import { formatDateTime, formatMoney } from '@/lib/format'
import { can, permissions } from '@/lib/permissions'
import type { Page, Payment, PaymentMethod, PaymentStatus } from '@/lib/types'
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
import { useAuthStore } from '@/stores/auth-store'

const LIMIT = 20

function PaymentForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient()
  const [memberId, setMemberId] = useState<number | null>(null)
  const [amount, setAmount] = useState('')
  const [method, setMethod] = useState<PaymentMethod>('cash')
  const [status, setStatus] = useState<PaymentStatus>('paid')
  const [note, setNote] = useState('')

  const mutation = useMutation({
    mutationFn: () =>
      api.post('/payments', {
        member_id: memberId,
        amount,
        method,
        status,
        note: note || null,
      }),
    onSuccess: () => {
      toast.success('Payment recorded')
      queryClient.invalidateQueries({ queryKey: ['payments'] })
      onDone()
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  })

  return (
    <form
      className='space-y-4'
      onSubmit={(event) => {
        event.preventDefault()
        if (!memberId) return
        mutation.mutate()
      }}
    >
      <div className='space-y-2'>
        <Label>Member</Label>
        <MemberSelect value={memberId} onChange={setMemberId} />
      </div>
      <div className='grid gap-3 sm:grid-cols-3'>
        <div className='space-y-2'>
          <Label htmlFor='amount'>Amount</Label>
          <Input
            id='amount'
            type='number'
            min='0.01'
            step='0.01'
            required
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
          />
        </div>
        <div className='space-y-2'>
          <Label>Method</Label>
          <Select value={method} onValueChange={(value) => setMethod(value as PaymentMethod)}>
            <SelectTrigger className='w-full'>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value='cash'>Cash</SelectItem>
              <SelectItem value='card'>Card</SelectItem>
              <SelectItem value='online'>Online</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div className='space-y-2'>
          <Label>Status</Label>
          <Select value={status} onValueChange={(value) => setStatus(value as PaymentStatus)}>
            <SelectTrigger className='w-full'>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value='paid'>Paid</SelectItem>
              <SelectItem value='pending'>Pending</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>
      <div className='space-y-2'>
        <Label htmlFor='payment-note'>Note</Label>
        <Input
          id='payment-note'
          value={note}
          onChange={(event) => setNote(event.target.value)}
          placeholder='Optional'
        />
      </div>
      <DialogFooter>
        <Button type='button' variant='outline' onClick={onDone}>
          Cancel
        </Button>
        <Button type='submit' disabled={!memberId || mutation.isPending}>
          {mutation.isPending ? 'Saving…' : 'Record payment'}
        </Button>
      </DialogFooter>
    </form>
  )
}

export function PaymentsPage() {
  const queryClient = useQueryClient()
  const role = useAuthStore((state) => state.auth.user?.role)
  const canRefund = can(role, permissions.adminOnly)
  const [status, setStatus] = useState<'all' | PaymentStatus>('all')
  const [skip, setSkip] = useState(0)
  const [createOpen, setCreateOpen] = useState(false)

  const { data, isLoading, error } = useQuery({
    queryKey: ['payments', status, skip],
    queryFn: async () => {
      const { data } = await api.get<Page<Payment>>('/payments', {
        params: { status: status === 'all' ? undefined : status, skip, limit: LIMIT },
      })
      return data
    },
  })

  const refund = useMutation({
    mutationFn: (paymentId: number) => api.post(`/payments/${paymentId}/refund`),
    onSuccess: () => {
      toast.success('Payment refunded')
      queryClient.invalidateQueries({ queryKey: ['payments'] })
    },
    onError: (mutationError) => toast.error(apiErrorMessage(mutationError)),
  })

  return (
    <PageShell
      title='Payments'
      description='Front-desk payments, refunds and receipts.'
      actions={
        <Button onClick={() => setCreateOpen(true)}>
          <Plus /> Record payment
        </Button>
      }
    >
      <div className='mb-4 flex justify-end'>
        <Select
          value={status}
          onValueChange={(value) => {
            setSkip(0)
            setStatus(value as 'all' | PaymentStatus)
          }}
        >
          <SelectTrigger className='w-40'>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value='all'>All statuses</SelectItem>
            <SelectItem value='paid'>Paid</SelectItem>
            <SelectItem value='pending'>Pending</SelectItem>
            <SelectItem value='refunded'>Refunded</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className='rounded-md border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Member</TableHead>
              <TableHead>Amount</TableHead>
              <TableHead>Method</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Recorded</TableHead>
              <TableHead className='text-end'>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((payment) => (
              <TableRow key={payment.id}>
                <TableCell>{payment.member.full_name}</TableCell>
                <TableCell className='font-medium'>{formatMoney(payment.amount)}</TableCell>
                <TableCell>{payment.method}</TableCell>
                <TableCell>
                  <Badge
                    variant={
                      payment.status === 'paid'
                        ? 'default'
                        : payment.status === 'pending'
                          ? 'outline'
                          : 'secondary'
                    }
                  >
                    {payment.status}
                  </Badge>
                </TableCell>
                <TableCell className='text-xs'>{formatDateTime(payment.created_at)}</TableCell>
                <TableCell className='text-end'>
                  <div className='flex justify-end gap-1'>
                    <Button
                      variant='ghost'
                      size='icon'
                      title='Download receipt'
                      onClick={() =>
                        downloadFile(
                          `/payments/${payment.id}/receipt.pdf`,
                          `receipt-${payment.id}.pdf`
                        ).catch((downloadError) => toast.error(apiErrorMessage(downloadError)))
                      }
                    >
                      <Download />
                    </Button>
                    {canRefund ? (
                      <Button
                        variant='ghost'
                        size='icon'
                        title='Refund'
                        disabled={payment.status !== 'paid' || refund.isPending}
                        onClick={() => {
                          if (window.confirm('Refund this payment?')) refund.mutate(payment.id)
                        }}
                      >
                        <RotateCcw />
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
        {data && data.items.length === 0 ? <EmptyState message='No payments found.' /> : null}
      </div>

      {data ? (
        <Pagination total={data.total} skip={skip} limit={LIMIT} onChange={setSkip} />
      ) : null}

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className='sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>Record payment</DialogTitle>
            <DialogDescription>Cash, card or online payment at the desk.</DialogDescription>
          </DialogHeader>
          <PaymentForm onDone={() => setCreateOpen(false)} />
        </DialogContent>
      </Dialog>
    </PageShell>
  )
}
