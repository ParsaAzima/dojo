import { Button } from '@/components/ui/button'

type PaginationProps = {
  total: number
  skip: number
  limit: number
  onChange: (skip: number) => void
}

export function Pagination({ total, skip, limit, onChange }: PaginationProps) {
  const page = Math.floor(skip / limit) + 1
  const pages = Math.max(1, Math.ceil(total / limit))
  const from = total === 0 ? 0 : skip + 1
  const to = Math.min(skip + limit, total)

  return (
    <div className='flex flex-wrap items-center justify-between gap-3 pt-4'>
      <p className='text-sm text-muted-foreground'>
        {from}–{to} of {total}
      </p>
      <div className='flex items-center gap-2'>
        <Button
          variant='outline'
          size='sm'
          disabled={skip === 0}
          onClick={() => onChange(Math.max(0, skip - limit))}
        >
          Previous
        </Button>
        <span className='text-sm text-muted-foreground'>
          Page {page} / {pages}
        </span>
        <Button
          variant='outline'
          size='sm'
          disabled={skip + limit >= total}
          onClick={() => onChange(skip + limit)}
        >
          Next
        </Button>
      </div>
    </div>
  )
}
