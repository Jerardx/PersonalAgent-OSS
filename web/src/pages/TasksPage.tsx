import { useEffect, useState, useCallback, type ReactNode } from 'react'
import {
  Card, Stack, Title, Text, Group, Badge, Button, Select, Loader, Center, SimpleGrid,
  Modal, TextInput, Textarea, ActionIcon, Divider,
} from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import { DateTimePicker } from '@mantine/dates'
import { IconPlus, IconTrash, IconGripVertical, IconSend } from '@tabler/icons-react'
import {
  DndContext, useDraggable, useDroppable, PointerSensor, useSensor, useSensors,
  type DragEndEvent,
} from '@dnd-kit/core'
import { api } from '../api'
import type { Task, AgentView } from '../types'
import { withNotify } from '../lib/notify'
import { useI18n } from '../i18n'

const STATUSES = ['open', 'in_progress', 'blocked', 'review', 'done'] as const
type Status = (typeof STATUSES)[number]
const LABEL: Record<Status, string> = {
  open: 'Open', in_progress: 'In progress', blocked: 'Blocked', review: 'In review', done: 'Done',
}
const COLOR: Record<Status, string> = {
  open: 'gray', in_progress: 'blue', blocked: 'orange', review: 'violet', done: 'teal',
}

function Column({ id, label, color, count, children }: {
  id: Status; label: string; color: string; count: number; children: ReactNode
}) {
  const { setNodeRef, isOver } = useDroppable({ id })
  return (
    <Card ref={setNodeRef} withBorder padding="sm" radius="md"
      style={{ minHeight: 220, outline: isOver ? '2px solid var(--mantine-color-blue-5)' : 'none' }}>
      <Group justify="space-between" mb="xs">
        <Badge variant="light" color={color} tt="none">{label}</Badge>
        <Text size="xs" c="dimmed">{count}</Text>
      </Group>
      <Stack gap="xs">{children}</Stack>
    </Card>
  )
}

function TaskCard({ task, onOpen }: { task: Task; onOpen: () => void }) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({ id: String(task.id) })
  return (
    <Card ref={setNodeRef} withBorder padding="xs" radius="sm" shadow="xs"
      style={{
        transform: transform ? `translate(${transform.x}px, ${transform.y}px)` : undefined,
        opacity: isDragging ? 0.4 : 1,
        zIndex: isDragging ? 200 : undefined,
      }}>
      <Group gap={6} wrap="nowrap" align="flex-start">
        <ActionIcon variant="subtle" color="gray" size="sm" {...listeners} {...attributes}
          style={{ cursor: 'grab' }} aria-label="drag">
          <IconGripVertical size={14} />
        </ActionIcon>
        <div style={{ flex: 1, cursor: 'pointer', minWidth: 0 }} onClick={onOpen}>
          <Text size="sm" lineClamp={3}>{task.title}</Text>
          <Group gap={4} mt={4}>
            <Badge size="xs" variant="default" tt="none">{task.agent_id}</Badge>
            {task.due && <Badge size="xs" variant="light" color="grape" tt="none">{task.due}</Badge>}
          </Group>
        </div>
      </Group>
    </Card>
  )
}

export function TasksPage() {
  const { t } = useI18n()
  const [tasks, setTasks] = useState<Task[]>([])
  const [agents, setAgents] = useState<AgentView[]>([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('all')
  const [addOpen, addH] = useDisclosure(false)
  const [sel, setSel] = useState<number | null>(null)
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 4 } }))

  const reload = useCallback(async () => {
    const [tk, ag] = await Promise.all([api.listTasks(), api.listAgents()])
    setTasks(tk)
    setAgents(ag)
    setLoading(false)
  }, [])
  useEffect(() => {
    reload().catch(() => setLoading(false))
    const tm = setInterval(() => reload().catch(() => {}), 6000)
    return () => clearInterval(tm)
  }, [reload])

  const shown = filter === 'all' ? tasks : tasks.filter((x) => x.agent_id === filter)

  const onDragEnd = (e: DragEndEvent) => {
    const id = Number(e.active.id)
    const status = e.over?.id as Status | undefined
    if (!status) return
    const task = tasks.find((x) => x.id === id)
    if (!task || task.status === status) return
    setTasks((prev) => prev.map((x) => (x.id === id ? { ...x, status } : x))) // optimistic
    api.updateTask(id, { status }).catch(() => reload())
  }

  if (loading) return <Center h={240}><Loader /></Center>
  return (
    <Stack gap="lg">
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={2}>{t('Tasks')}</Title>
          <Text c="dimmed" size="sm">
            {t('Shared task board — bots and you edit the same tasks. Drag a card to change status.')}
          </Text>
        </div>
        <Group>
          <Select size="xs" w={160} value={filter} onChange={(v) => setFilter(v || 'all')}
            data={[{ value: 'all', label: t('All bots') }, ...agents.map((a) => ({ value: a.config.name, label: a.config.name }))]} />
          <Button size="xs" leftSection={<IconPlus size={14} />} onClick={addH.open}>{t('Add task')}</Button>
        </Group>
      </Group>

      <DndContext sensors={sensors} onDragEnd={onDragEnd}>
        <SimpleGrid cols={{ base: 1, sm: 2, md: 3, lg: 5 }}>
          {STATUSES.map((s) => {
            const col = shown.filter((x) => x.status === s)
            return (
              <Column key={s} id={s} label={t(LABEL[s])} color={COLOR[s]} count={col.length}>
                {col.length === 0
                  ? <Text size="xs" c="dimmed" ta="center" py="lg">—</Text>
                  : col.map((task) => <TaskCard key={task.id} task={task} onOpen={() => setSel(task.id)} />)}
              </Column>
            )
          })}
        </SimpleGrid>
      </DndContext>

      <AddTaskModal opened={addOpen} onClose={addH.close} agents={agents} onDone={reload} />
      <TaskModal id={sel} onClose={() => setSel(null)} onChanged={reload} />
    </Stack>
  )
}

function AddTaskModal({ opened, onClose, agents, onDone }: {
  opened: boolean; onClose: () => void; agents: AgentView[]; onDone: () => void
}) {
  const { t } = useI18n()
  const [title, setTitle] = useState('')
  const [agent, setAgent] = useState<string | null>(null)
  const [due, setDue] = useState('')
  const [detail, setDetail] = useState('')
  useEffect(() => { if (!agent && agents[0]) setAgent(agents[0].config.name) }, [agents, agent])
  return (
    <Modal opened={opened} onClose={onClose} title={t('Add task')} centered>
      <Stack>
        <TextInput label={t('Title')} value={title} onChange={(e) => setTitle(e.currentTarget.value)} data-autofocus />
        <Select label={t('Agent')} data={agents.map((a) => a.config.name)} value={agent} onChange={setAgent} />
        <DateTimePicker label={t('Due (optional)')} value={due || null} clearable
          valueFormat="YYYY-MM-DD HH:mm" onChange={(v) => setDue(v || '')} />
        <Textarea label={t('Detail')} autosize minRows={2} value={detail} onChange={(e) => setDetail(e.currentTarget.value)} />
        <Button disabled={!title.trim() || !agent}
          onClick={() => withNotify(() => api.createTask({ agent, title: title.trim(), due, detail }), t('Add'))
            .then((r) => { if (r) { onDone(); onClose(); setTitle(''); setDue(''); setDetail('') } })}>
          {t('Add task')}
        </Button>
      </Stack>
    </Modal>
  )
}

function TaskModal({ id, onClose, onChanged }: { id: number | null; onClose: () => void; onChanged: () => void }) {
  const { t } = useI18n()
  const [task, setTask] = useState<Task | null>(null)
  const [note, setNote] = useState('')
  const reload = useCallback(async () => { if (id != null) setTask(await api.getTask(id)) }, [id])
  useEffect(() => { setTask(null); if (id != null) reload().catch(() => {}) }, [id, reload])
  if (id == null) return null
  return (
    <Modal opened={id != null} onClose={onClose} size="lg" title={task ? task.title : t('Loading…')}>
      {!task ? <Center h={120}><Loader /></Center> : (
        <Stack>
          <Group align="flex-end">
            <Select label={t('Status')} w={160} value={task.status}
              data={STATUSES.map((s) => ({ value: s, label: t(LABEL[s]) }))}
              onChange={(v) => v && withNotify(() => api.updateTask(task.id, { status: v })).then(() => { reload(); onChanged() })} />
            <DateTimePicker label={t('Due (optional)')} w={200} value={task.due || null} clearable
              valueFormat="YYYY-MM-DD HH:mm"
              onChange={(v) => withNotify(() => api.updateTask(task.id, { due: v || '' })).then(() => { reload(); onChanged() })} />
            <Badge variant="default" tt="none" mb={6}>{task.agent_id}</Badge>
          </Group>
          <Textarea label={t('Detail')} autosize minRows={2} value={task.detail}
            onChange={(e) => setTask({ ...task, detail: e.currentTarget.value })}
            onBlur={(e) => withNotify(() => api.updateTask(task.id, { detail: e.currentTarget.value })).then(onChanged)} />

          <Divider label={t('Notes')} labelPosition="left" />
          <Stack gap={4}>
            {(task.notes ?? []).length === 0 && <Text size="sm" c="dimmed">{t('No notes yet.')}</Text>}
            {(task.notes ?? []).map((n) => (
              <Text key={n.id} size="sm"><Text span c="dimmed" size="xs">{n.ts}</Text> — {n.note}</Text>
            ))}
          </Stack>
          <Group align="flex-end">
            <TextInput style={{ flex: 1 }} label={t('Add note')} placeholder={t('a note…')} value={note}
              onChange={(e) => setNote(e.currentTarget.value)} />
            <Button leftSection={<IconSend size={16} />} disabled={!note.trim()}
              onClick={() => withNotify(() => api.addTaskNote(task.id, note.trim()), t('Add'))
                .then(() => { setNote(''); reload(); onChanged() })}>{t('Add')}</Button>
          </Group>

          <Group justify="flex-end" mt="sm">
            <Button variant="subtle" color="red" leftSection={<IconTrash size={14} />}
              onClick={() => withNotify(() => api.deleteTask(task.id), t('Delete')).then(() => { onChanged(); onClose() })}>
              {t('Delete')}
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  )
}
