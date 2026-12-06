import { createFileRoute } from '@tanstack/react-router'
import { MembershipsPage } from '@/features/memberships'

export const Route = createFileRoute('/_authenticated/memberships')({
  component: MembershipsPage,
})
