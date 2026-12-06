import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Search } from 'lucide-react'
import { api, apiErrorMessage } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import type { AuditLog, Page } from '@/lib/types'
import { PageShell } from '@/components/layout/page-shell'
import { EmptyState, ErrorState, LoadingState } from '@/components/dojo/data-state'
import { Pagination } from '@/components/dojo/pagination'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'

const LIMIT = 20

export function AuditPage() {
  const [action, setAction] = useState('')
  const [entityType, setEntityType] = useState('')
  const [skip, setSkip] = useState(0)

  const { data, isLoading, error } = useQuery({
    queryKey: ['audit-logs', action, entityType, skip],
    queryFn: async () => {
      const { data } = await api.get<Page<AuditLog>>('/audit-logs', {
        params: {
          action: action || undefined,
          entity_type: entityType || undefined,
          skip,
          limit: LIMIT,
        },
      })
      return data
    },
  })

  return (
    <PageShell
      title='Audit log'
      description='Append-only trail of sensitive staff actions.'
    >
      <form
        className='mb-4 flex flex-wrap items-center gap-2'
        onSubmit={(event) => {
          event.preventDefault()
          setSkip(0)
        }}
      >
        <Input
          className='max-w-56'
          placeholder='Action, e.g. user.role_changed'
          value={action}
          onChange={(event) => setAction(event.target.value)}
        />
        <Input
          className='max-w-48'
          placeholder='Entity type, e.g. payment'
          value={entityType}
          onChange={(event) => setEntityType(event.target.value)}
        />
        <Button type='submit' variant='outline'>
          <Search /> Filter
        </Button>
      </form>

      <div className='rounded-md border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>When</TableHead>
              <TableHead>Actor</TableHead>
              <TableHead>Action</TableHead>
              <TableHead>Entity</TableHead>
              <TableHead>Detail</TableHead>
              <TableHead>IP</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((entry) => (
              <TableRow key={entry.id}>
                <TableCell className='text-xs'>{formatDateTime(entry.created_at)}</TableCell>
                <TableCell>{entry.actor_id ?? 'system'}</TableCell>
                <TableCell>
                  <Badge variant='outline'>{entry.action}</Badge>
                </TableCell>
                <TableCell className='text-xs'>
                  {entry.entity_type} #{entry.entity_id}
                </TableCell>
                <TableCell className='max-w-72 truncate text-xs' title={entry.detail ?? ''}>
                  {entry.detail ?? '—'}
                </TableCell>
                <TableCell className='text-xs'>{entry.ip_address ?? '—'}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {isLoading ? <LoadingState /> : null}
        {error ? <ErrorState message={apiErrorMessage(error)} /> : null}
        {data && data.items.length === 0 ? (
          <EmptyState message='No audit entries match this filter.' />
        ) : null}
      </div>

      {data ? (
        <Pagination total={data.total} skip={skip} limit={LIMIT} onChange={setSkip} />
      ) : null}
    </PageShell>
  )
}
