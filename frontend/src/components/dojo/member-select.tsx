import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { Member, Page } from '@/lib/types'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

type MemberSelectProps = {
  value: number | null
  onChange: (memberId: number) => void
  placeholder?: string
  disabled?: boolean
}

export function MemberSelect({
  value,
  onChange,
  placeholder = 'Select a member',
  disabled,
}: MemberSelectProps) {
  const [search, setSearch] = useState('')
  const { data, isLoading } = useQuery({
    queryKey: ['member-select', search],
    queryFn: async () => {
      const { data } = await api.get<Page<Member>>('/members', {
        params: { search: search || undefined, limit: 20 },
      })
      return data
    },
  })

  return (
    <div className='space-y-2'>
      <Input
        placeholder='Search by name, phone or email…'
        value={search}
        onChange={(event) => setSearch(event.target.value)}
        disabled={disabled}
      />
      <Select
        value={value ? String(value) : undefined}
        onValueChange={(next) => onChange(Number(next))}
        disabled={disabled || isLoading}
      >
        <SelectTrigger className='w-full'>
          <SelectValue placeholder={isLoading ? 'Loading members…' : placeholder} />
        </SelectTrigger>
        <SelectContent>
          {data?.items.map((member) => (
            <SelectItem key={member.id} value={String(member.id)}>
              {member.full_name} · {member.phone}
            </SelectItem>
          ))}
          {data && data.items.length === 0 ? (
            <SelectItem value='__none' disabled>
              No members found
            </SelectItem>
          ) : null}
        </SelectContent>
      </Select>
    </div>
  )
}
