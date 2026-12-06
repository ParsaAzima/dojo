type FormatSettings = {
  locale: 'en' | 'fa'
  currency: string
}

const DEFAULT_FORMAT_SETTINGS: FormatSettings = {
  locale: 'en',
  currency: 'USD',
}

let formatSettings: FormatSettings = { ...DEFAULT_FORMAT_SETTINGS }

/**
 * Apply the club's display settings, fetched once from `GET /api/v1/club`.
 * Amounts are not converted; only the currency label and number/date
 * formatting change.
 */
export function configureFormatting(settings: Partial<FormatSettings>): void {
  formatSettings = {
    locale: settings.locale ?? formatSettings.locale,
    currency: (settings.currency ?? formatSettings.currency).toUpperCase(),
  }
}

function isPersian(): boolean {
  return formatSettings.locale === 'fa'
}

function numberLocale(): string {
  return isPersian() ? 'fa-IR' : 'en-US'
}

function dateLocale(): string {
  // fa-IR defaults to the Persian (Jalali) calendar.
  return isPersian() ? 'fa-IR' : 'en-GB'
}

export function applyDocumentDirection(locale: 'en' | 'fa'): void {
  if (typeof document === 'undefined') return
  document.documentElement.lang = locale === 'fa' ? 'fa' : 'en'
  document.documentElement.dir = locale === 'fa' ? 'rtl' : 'ltr'
}

export function formatMoney(value: string | number | null | undefined): string {
  const amount = Number(value ?? 0)
  if (Number.isNaN(amount)) {
    return new Intl.NumberFormat(numberLocale(), {
      style: 'currency',
      currency: formatSettings.currency,
    }).format(0)
  }
  try {
    return new Intl.NumberFormat(numberLocale(), {
      style: 'currency',
      currency: formatSettings.currency,
      currencyDisplay: 'narrowSymbol',
    }).format(amount)
  } catch {
    // Unknown currency code: fall back to a plain amount plus the code.
    return `${amount.toLocaleString(numberLocale(), {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })} ${formatSettings.currency}`
  }
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value.length === 10 ? `${value}T00:00:00` : value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat(dateLocale(), {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
  }).format(date)
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value.endsWith('Z') ? value : `${value}Z`)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat(dateLocale(), {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

export function humanize(value: string): string {
  return value
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (character: string) => character.toUpperCase())
}

export function roleLabel(role: string): string {
  return role.charAt(0).toUpperCase() + role.slice(1)
}
