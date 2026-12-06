import { api } from './api'
import { applyDocumentDirection, configureFormatting } from './format'
import type { ClubSettings } from './types'

/** Fetch the club settings and apply currency, locale and text direction. */
export async function loadClubSettings(): Promise<ClubSettings> {
  const { data } = await api.get<ClubSettings>('/club')
  configureFormatting({ currency: data.currency, locale: data.locale })
  applyDocumentDirection(data.locale)
  return data
}

export const clubQuery = {
  queryKey: ['club'] as const,
  queryFn: loadClubSettings,
  staleTime: Infinity,
}
