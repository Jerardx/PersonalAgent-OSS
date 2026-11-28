import { useEffect, useState, useCallback } from 'react'
import {
  Table, Badge, Button, ActionIcon, Modal, Select, TextInput, Textarea, NumberInput,
  Group, Stack, Title, Text, Tooltip, Card, Center, Loader, Alert,
} from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import {
  IconPlus, IconPlayerPause, IconPlayerPlay, IconTrash, IconClock, IconEdit, IconInfoCircle,
} from '@tabler/icons-react'
import { api } from '../api'
import type { Schedule } from '../types'
import { withNotify } from '../lib/notify'
import { useI18n } from '../i18n'

type Repeat = 'daily' | 'weekly' | 'monthly' | 'minutes' | 'hours' | 'once' | 'cron'
type T = (s: string, v?: Record<string, string | number>) => string

const WEEKDAYS = [
  { value: 'mon', label: 'Monday' }, { value: 'tue', label: 'Tuesday' },
  { value: 'wed', label: 'Wednesday' }, { value: 'thu', label: 'Thursday' },
  { value: 'fri', label: 'Friday' }, { value: 'sat', label: 'Saturday' },
  { value: 'sun', label: 'Sunday' },
]
const DOW_LABEL: Record<string, string> = Object.fromEntries(WEEKDAYS.map((d) => [d.value, d.label]))
const REPEATS = [
  { value: 'daily', label: 'Every day' }, { value: 'weekly', label: 'Every week' },
  { value: 'monthly', label: 'Every month' }, { value: 'minutes', label: 'Every N minutes' },
  { value: 'hours', label: 'Every N hours' }, { value: 'once', label: 'Once (a specific time)' },
  { value: 'cron', label: 'Advanced (cron)' },
]

const isInt = (v: unknown) => /^\d+$/.test(String(v))
const pad = (v: unknown) => String(v).padStart(2, '0')

function describe(job: Schedule, t: T): string {
  const k = job.trigger_kind
  const d = job.trigger_detail || {}
  if (k === 'interval') {
    const s = Number(d.seconds)
    if (s % 3600 === 0) return s / 3600 === 1 ? t('Every {n} hour', { n: 1 }) : t('Every {n} hours', { n: s / 3600 })
    if (s % 60 === 0) return t('Every {n} min', { n: s / 60 })
    return `${s}s`
  }
  if (k === 'date') return d.run_date ? t('Once · {t}', { t: new Date(String(d.run_date)).toLocaleString() }) : t('Once · {t}', { t: '' })
  if (k === 'cron') {
    const { minute, hour, day, day_of_week: dow } = d as Record<string, string>
    if (isInt(minute) && isInt(hour)) {
      const time = `${pad(hour)}:${pad(minute)}`
      if (dow !== '*' && day === '*') return t('Weekly · {d} at {t}', { d: t(DOW_LABEL[String(dow).toLowerCase()] ?? String(dow)), t: time })
      if (day !== '*' && dow === '*') return t('Monthly · day {n} at {t}', { n: day, t: time })
      if (day === '*' && dow === '*') return t('Daily at {t}', { t: time })
    }
    return t('Cron: {c}', { c: `${d.minute} ${d.hour} ${d.day} ${d.month} ${d.day_of_week}` })
  }
  return job.trigger
}

interface Form {
  agent: string | null; repeat: Repeat; time: string; weekday: string
  monthday: number | string; every: number | string; onceAt: string; cronExpr: string
  prompt: string; desc: string
}

function emptyForm(agent: string | null): Form {
  return { agent, repeat: 'daily', time: '09:00', weekday: 'mon', monthday: 1, every: 30, onceAt: '', cronExpr: '0 9 * * *', prompt: '', desc: '' }
}

function jobToForm(job: Schedule): Form {
  const base = emptyForm(job.agent)
  base.prompt = job.prompt
  base.desc = job.name
  const d = job.trigger_detail || {}
  if (job.trigger_kind === 'interval') {
    const s = Number(d.seconds)
    if (s % 3600 === 0) return { ...base, repeat: 'hours', every: s / 3600 }
    return { ...base, repeat: 'minutes', every: Math.max(1, Math.round(s / 60)) }
  }
  if (job.trigger_kind === 'date') return { ...base, repeat: 'once', onceAt: d.run_date ? String(d.run_date).slice(0, 16) : '' }
  if (job.trigger_kind === 'cron') {
    const { minute, hour, day, day_of_week: dow } = d as Record<string, string>
    if (isInt(minute) && isInt(hour)) {
      const time = `${pad(hour)}:${pad(minute)}`
      if (dow !== '*' && day === '*') { const wk = String(dow).toLowerCase(); return { ...base, repeat: 'weekly', time, weekday: DOW_LABEL[wk] ? wk : 'mon' } }
      if (day !== '*' && dow === '*') return { ...base, repeat: 'monthly', time, monthday: Number(day) }
      if (day === '*' && dow === '*') return { ...base, repeat: 'daily', time }
    }
    return { ...base, repeat: 'cron', cronExpr: `${d.minute} ${d.hour} ${d.day} ${d.month} ${d.day_of_week}` }
  }
  return base
}

function buildBody(f: Form): Record<string, unknown> {
  const [hh, mm] = (f.time || '09:00').split(':').map((x) => parseInt(x, 10) || 0)
  const base: Record<string, unknown> = { agent: f.agent, prompt: f.prompt, description: f.desc }
  switch (f.repeat) {
    case 'daily': return { ...base, trigger: 'cron', cron: `${mm} ${hh} * * *` }
    case 'weekly': return { ...base, trigger: 'cron', cron: `${mm} ${hh} * * ${f.weekday}` }
    case 'monthly': return { ...base, trigger: 'cron', cron: `${mm} ${hh} ${f.monthday} * *` }
    case 'minutes': return { ...base, trigger: 'interval', seconds: Number(f.every) * 60 }
    case 'hours': return { ...base, trigger: 'interval', seconds: Number(f.every) * 3600 }
    case 'once': return { ...base, trigger: 'date', date: f.onceAt }
    case 'cron': return { ...base, trigger: 'cron', cron: f.cronExpr }
  }
}

function previewText(f: Form, t: T): string {
  const time = f.time || '09:00'
  switch (f.repeat) {
    case 'daily': return t('Every day at {t}', { t: time })
    case 'weekly': return t('Every week on {d} at {t}', { d: t(DOW_LABEL[f.weekday]), t: time })
    case 'monthly': return t('Every month on day {n} at {t}', { n: f.monthday, t: time })
    case 'minutes': return t('Every {n} minutes', { n: f.every })
    case 'hours': return t('Every {n} hours', { n: f.every })
    case 'once': return f.onceAt ? t('Once at {t}', { t: new Date(f.onceAt).toLocaleString() }) : t('Pick a date & time')
    case 'cron': return t('Cron: {c}', { c: f.cronExpr })
  }
}

export function SchedulesPage() {
  const { t } = useI18n()
  const [jobs, setJobs] = useState<Schedule[]>([])
  const [agents, setAgents] = useState<string[]>([])
  const [loading, setLoading] = useState(true)
  const [opened, h] = useDisclosure(false)
  const [editing, setEditing] = useState<Schedule | null>(null)

  const reload = useCallback(async () => { setJobs(await api.listSchedules()); setLoading(false) }, [])
  useEffect(() => {
    api.listAgents().then((a) => setAgents(a.map((x) => x.config.name))).catch(() => {})
    reload().catch(() => setLoading(false))
    const tm = setInterval(() => reload().catch(() => {}), 8000)
    return () => clearInterval(tm)
  }, [reload])

  return (
    <Stack gap="lg">
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={2}>{t('Schedules')}</Title>
          <Text c="dimmed" size="sm">{t('Recurring prompts delivered to an agent. Agents can schedule themselves too.')}</Text>
        </div>
        <Button leftSection={<IconPlus size={16} />} onClick={() => { setEditing(null); h.open() }}>{t('Add schedule')}</Button>
      </Group>

      <Card withBorder padding="0" radius="md">
        {loading ? <Center h={160}><Loader /></Center> : jobs.length === 0 ? (
          <Text c="dimmed" p="xl" ta="center">{t('No schedules yet.')}</Text>
        ) : (
          <Table verticalSpacing="sm" horizontalSpacing="md" highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('Agent')}</Table.Th>
                <Table.Th>{t('When')}</Table.Th>
                <Table.Th>{t('Next run')}</Table.Th>
                <Table.Th>{t('Prompt')}</Table.Th>
                <Table.Th>{t('Status')}</Table.Th>
                <Table.Th ta="right">{t('Actions')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {jobs.map((j) => (
                <Table.Tr key={j.id}>
                  <Table.Td><Badge variant="default" tt="none">{j.agent}</Badge></Table.Td>
                  <Table.Td><Text size="sm">{describe(j, t)}</Text></Table.Td>
                  <Table.Td><Text size="xs" c="dimmed">{j.next_run ? new Date(j.next_run).toLocaleString() : '—'}</Text></Table.Td>
                  <Table.Td maw={260}><Text size="sm" truncate="end">{j.prompt}</Text></Table.Td>
                  <Table.Td>{j.paused ? <Badge color="gray" variant="light">{t('paused')}</Badge> : <Badge color="teal" variant="light">{t('active')}</Badge>}</Table.Td>
                  <Table.Td>
                    <Group gap={4} justify="flex-end">
                      <Tooltip label={t('Edit')}><ActionIcon variant="light" onClick={() => { setEditing(j); h.open() }}><IconEdit size={16} /></ActionIcon></Tooltip>
                      {j.paused ? (
                        <Tooltip label={t('Resume')}><ActionIcon variant="light" color="teal" onClick={() => withNotify(() => api.resumeSchedule(j.id), t('Resume')).then(reload)}><IconPlayerPlay size={16} /></ActionIcon></Tooltip>
                      ) : (
                        <Tooltip label={t('Pause')}><ActionIcon variant="light" color="yellow" onClick={() => withNotify(() => api.pauseSchedule(j.id), t('Pause')).then(reload)}><IconPlayerPause size={16} /></ActionIcon></Tooltip>
                      )}
                      <Tooltip label={t('Delete')}><ActionIcon variant="light" color="red" onClick={() => withNotify(() => api.deleteSchedule(j.id), t('Delete')).then(reload)}><IconTrash size={16} /></ActionIcon></Tooltip>
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Card>

      <ScheduleModal opened={opened} onClose={h.close} agents={agents} editing={editing} onDone={reload} />
    </Stack>
  )
}

function ScheduleModal({ opened, onClose, agents, editing, onDone }:
  { opened: boolean; onClose: () => void; agents: string[]; editing: Schedule | null; onDone: () => void }) {
  const { t } = useI18n()
  const [f, setF] = useState<Form>(emptyForm(agents[0] ?? null))
  useEffect(() => {
    if (!opened) return
    setF(editing ? jobToForm(editing) : emptyForm(agents[0] ?? null))
  }, [opened, editing, agents])
  const set = (patch: Partial<Form>) => setF((cur) => ({ ...cur, ...patch }))

  const save = () =>
    withNotify(
      () => editing ? api.updateSchedule(editing.id, buildBody(f)) : api.addSchedule(buildBody(f)),
      t('Saved'),
    ).then((r) => { if (r) { onDone(); onClose() } })

  return (
    <Modal opened={opened} onClose={onClose} centered size="lg"
      title={<Group gap="xs"><IconClock size={18} /><span>{editing ? t('Edit schedule') : t('Add schedule')}</span></Group>}>
      <Stack>
        <Group grow>
          <Select label={t('Agent')} data={agents} value={f.agent} onChange={(v) => set({ agent: v })} />
          <Select label={t('Repeat')} data={REPEATS.map((r) => ({ value: r.value, label: t(r.label) }))} value={f.repeat} onChange={(v) => set({ repeat: v as Repeat })} />
        </Group>

        {(f.repeat === 'daily' || f.repeat === 'weekly' || f.repeat === 'monthly') && (
          <Group grow>
            {f.repeat === 'weekly' && <Select label={t('Day of week')} data={WEEKDAYS.map((d) => ({ value: d.value, label: t(d.label) }))} value={f.weekday} onChange={(v) => v && set({ weekday: v })} />}
            {f.repeat === 'monthly' && <NumberInput label={t('Day of month')} min={1} max={31} value={f.monthday} onChange={(v) => set({ monthday: v })} />}
            <TextInput label={t('Time')} type="time" value={f.time} onChange={(e) => set({ time: e.currentTarget.value })} />
          </Group>
        )}
        {(f.repeat === 'minutes' || f.repeat === 'hours') && (
          <NumberInput label={f.repeat === 'minutes' ? t('Every N minutes') : t('Every N hours')} min={1} value={f.every} onChange={(v) => set({ every: v })} />
        )}
        {f.repeat === 'once' && (
          <TextInput label={t('Date & time')} type="datetime-local" value={f.onceAt} onChange={(e) => set({ onceAt: e.currentTarget.value })} />
        )}
        {f.repeat === 'cron' && (
          <TextInput label={t('Cron expression')} description={t('min hour day month weekday')} value={f.cronExpr} onChange={(e) => set({ cronExpr: e.currentTarget.value })} />
        )}

        <Alert color="indigo" variant="light" icon={<IconInfoCircle size={16} />} py={8}>{previewText(f, t)}</Alert>

        <Textarea label={t('Prompt (sent to the agent when it fires)')} autosize minRows={2} value={f.prompt} onChange={(e) => set({ prompt: e.currentTarget.value })} />
        <TextInput label={t('Description (optional)')} value={f.desc} onChange={(e) => set({ desc: e.currentTarget.value })} />
        <Button onClick={save}>{editing ? t('Save changes') : t('Add schedule')}</Button>
      </Stack>
    </Modal>
  )
}
