import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Outlet } from '@tanstack/react-router'
import { Loader2 } from 'lucide-react'
import { api } from '@/lib/api'
import { clubQuery } from '@/lib/club'
import { getCookie } from '@/lib/cookies'
import { useAuthStore } from '@/stores/auth-store'
import type { User } from '@/lib/types'
import { cn } from '@/lib/utils'
import { LayoutProvider } from '@/context/layout-provider'
import { SearchProvider } from '@/context/search-provider'
import { SidebarInset, SidebarProvider } from '@/components/ui/sidebar'
import { AppSidebar } from '@/components/layout/app-sidebar'
import { Footer } from '@/components/layout/footer'
import { SkipToMain } from '@/components/skip-to-main'

type AuthenticatedLayoutProps = {
  children?: React.ReactNode
}

export function AuthenticatedLayout({ children }: AuthenticatedLayoutProps) {
  const defaultOpen = getCookie('sidebar_state') !== 'false'
  const setUser = useAuthStore((state) => state.auth.setUser)
  const club = useQuery(clubQuery)

  // Refresh the cached profile on every authenticated layout mount so role
  // changes and deactivations take effect without a re-login.
  useEffect(() => {
    api
      .get<User>('/auth/me')
      .then(({ data }) =>
        setUser({
          id: data.id,
          email: data.email,
          full_name: data.full_name,
          role: data.role,
        })
      )
      .catch(() => undefined)
  }, [setUser])

  // Wait for the club's currency/locale so the first paint is already
  // formatted with the right currency, calendar and text direction.
  if (club.isLoading) {
    return (
      <div className='flex h-svh items-center justify-center gap-2 text-sm text-muted-foreground'>
        <Loader2 className='size-4 animate-spin' />
        Loading…
      </div>
    )
  }

  return (
    <SearchProvider>
      <LayoutProvider>
        <SidebarProvider defaultOpen={defaultOpen}>
          <SkipToMain />
          <AppSidebar />
          <SidebarInset
            className={cn(
              // Set content container, so we can use container queries
              '@container/content',

              // If layout is fixed, set the height
              // to 100svh to prevent overflow
              'has-data-[layout=fixed]:h-svh',

              // If layout is fixed and sidebar is inset,
              // set the height to 100svh - spacing (total margins) to prevent overflow
              'peer-data-[variant=inset]:has-data-[layout=fixed]:h-[calc(100svh-(var(--spacing)*4))]'
            )}
          >
            <div className='flex min-h-0 flex-1 flex-col'>
              {children ?? <Outlet />}
            </div>
            <Footer />
          </SidebarInset>
        </SidebarProvider>
      </LayoutProvider>
    </SearchProvider>
  )
}
