import { Loader2 } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'

export function LoadingState({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className='flex items-center gap-2 py-10 text-sm text-muted-foreground'>
      <Loader2 className='size-4 animate-spin' />
      {label}
    </div>
  )
}

export function ErrorState({ message }: { message: string }) {
  return (
    <Alert variant='destructive' className='my-4'>
      <AlertDescription>{message}</AlertDescription>
    </Alert>
  )
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div className='py-10 text-center text-sm text-muted-foreground'>{message}</div>
  )
}
