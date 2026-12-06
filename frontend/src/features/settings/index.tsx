import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { LogOut, ShieldCheck } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiErrorMessage } from '@/lib/api'
import { PageShell } from '@/components/layout/page-shell'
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
import { Separator } from '@/components/ui/separator'
import { useAuthStore } from '@/stores/auth-store'

type PasswordFormState = {
  current_password: string
  new_password: string
  confirm_password: string
}

const emptyPasswordForm: PasswordFormState = {
  current_password: '',
  new_password: '',
  confirm_password: '',
}

function ChangePasswordForm() {
  const [form, setForm] = useState<PasswordFormState>(emptyPasswordForm)

  const mutation = useMutation({
    mutationFn: () =>
      api.post('/auth/change-password', {
        current_password: form.current_password,
        new_password: form.new_password,
      }),
    onSuccess: () => {
      toast.success('Password changed')
      setForm(emptyPasswordForm)
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  })

  return (
    <form
      className='max-w-md space-y-4'
      onSubmit={(event) => {
        event.preventDefault()
        if (form.new_password !== form.confirm_password) {
          toast.error('New passwords do not match')
          return
        }
        mutation.mutate()
      }}
    >
      <div className='space-y-2'>
        <Label htmlFor='current_password'>Current password</Label>
        <Input
          id='current_password'
          type='password'
          autoComplete='current-password'
          required
          value={form.current_password}
          onChange={(e) => setForm({ ...form, current_password: e.target.value })}
        />
      </div>
      <div className='space-y-2'>
        <Label htmlFor='new_password'>New password</Label>
        <Input
          id='new_password'
          type='password'
          autoComplete='new-password'
          required
          minLength={8}
          value={form.new_password}
          onChange={(e) => setForm({ ...form, new_password: e.target.value })}
        />
      </div>
      <div className='space-y-2'>
        <Label htmlFor='confirm_password'>Confirm new password</Label>
        <Input
          id='confirm_password'
          type='password'
          autoComplete='new-password'
          required
          minLength={8}
          value={form.confirm_password}
          onChange={(e) => setForm({ ...form, confirm_password: e.target.value })}
        />
      </div>
      <Button type='submit' disabled={mutation.isPending}>
        {mutation.isPending ? 'Saving…' : 'Change password'}
      </Button>
    </form>
  )
}

export function SettingsPage() {
  const user = useAuthStore((state) => state.auth.user)
  const reset = useAuthStore((state) => state.auth.reset)
  const navigate = useNavigate()
  const [signOutOpen, setSignOutOpen] = useState(false)

  const signOutEverywhere = useMutation({
    mutationFn: () => api.post('/auth/logout'),
    onSuccess: () => {
      reset()
      toast.success('Signed out of all sessions')
      navigate({ to: '/sign-in', search: {}, replace: true })
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  })

  return (
    <PageShell title='Settings' description='Your account, password and sessions.'>
      <div className='space-y-8'>
        <section className='space-y-3'>
          <h2 className='text-sm font-semibold'>Account</h2>
          <div className='max-w-md space-y-2 rounded-md border p-4 text-sm'>
            <div className='flex items-center justify-between'>
              <span className='text-muted-foreground'>Name</span>
              <span className='font-medium'>{user?.full_name ?? '—'}</span>
            </div>
            <div className='flex items-center justify-between'>
              <span className='text-muted-foreground'>Email</span>
              <span className='font-medium'>{user?.email ?? '—'}</span>
            </div>
            <div className='flex items-center justify-between'>
              <span className='text-muted-foreground'>Role</span>
              <Badge variant='outline'>{user?.role ?? '—'}</Badge>
            </div>
          </div>
        </section>

        <Separator />

        <section className='space-y-3'>
          <h2 className='flex items-center gap-2 text-sm font-semibold'>
            <ShieldCheck className='size-4' /> Password
          </h2>
          <ChangePasswordForm />
        </section>

        <Separator />

        <section className='space-y-3'>
          <h2 className='text-sm font-semibold'>Sessions</h2>
          <p className='max-w-md text-sm text-muted-foreground'>
            Sign out of this device only, or revoke every active session for this account.
          </p>
          <div className='flex flex-wrap gap-2'>
            <Button
              variant='outline'
              onClick={() => {
                reset()
                navigate({ to: '/sign-in', search: {}, replace: true })
              }}
            >
              <LogOut /> Sign out
            </Button>
            <Button
              variant='destructive'
              disabled={signOutEverywhere.isPending}
              onClick={() => setSignOutOpen(true)}
            >
              {signOutEverywhere.isPending ? 'Signing out…' : 'Sign out everywhere'}
            </Button>
          </div>
        </section>
      </div>

      <Dialog open={signOutOpen} onOpenChange={setSignOutOpen}>
        <DialogContent className='sm:max-w-sm'>
          <DialogHeader>
            <DialogTitle>Sign out of all sessions?</DialogTitle>
            <DialogDescription>
              Every device signed in to this account will need to sign in again.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant='outline' onClick={() => setSignOutOpen(false)}>
              Cancel
            </Button>
            <Button
              variant='destructive'
              disabled={signOutEverywhere.isPending}
              onClick={() => signOutEverywhere.mutate()}
            >
              Sign out everywhere
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </PageShell>
  )
}
