import { createFileRoute } from '@tanstack/react-router'
import { CheckinsPage } from '@/features/checkins'

export const Route = createFileRoute('/_authenticated/checkins')({
  component: CheckinsPage,
})
