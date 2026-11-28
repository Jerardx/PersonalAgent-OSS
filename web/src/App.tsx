import { useState, useEffect } from 'react'
import {
  AppShell, Group, Title, NavLink, Badge, ThemeIcon, SegmentedControl, Loader, Center, ActionIcon, Tooltip,
} from '@mantine/core'
import {
  IconRobot, IconClock, IconBrandTelegram, IconSettings, IconBolt, IconHelp, IconPuzzle, IconLayoutKanban, IconLogout, IconPlug, IconBrandGoogle,
} from '@tabler/icons-react'
import { AgentsPage } from './pages/AgentsPage'
import { SchedulesPage } from './pages/SchedulesPage'
import { UserbotPage } from './pages/UserbotPage'
import { GooglePage } from './pages/GooglePage'
import { SettingsPage } from './pages/SettingsPage'
import { HelpPage } from './pages/HelpPage'
import { SkillsPage } from './pages/SkillsPage'
import { McpPage } from './pages/McpPage'
import { TasksPage } from './pages/TasksPage'
import { LoginScreen } from './pages/LoginScreen'
import { api, clearToken, onUnauthorized } from './api'
import { useI18n, type Lang } from './i18n'

export type View = 'agents' | 'skills' | 'mcp' | 'tasks' | 'schedules' | 'userbot' | 'google' | 'settings' | 'help'

const NAV = [
  { key: 'agents', label: 'Agents', icon: IconRobot },
  { key: 'skills', label: 'Skill packs', icon: IconPuzzle },
  { key: 'mcp', label: 'MCP', icon: IconPlug },
  { key: 'tasks', label: 'Tasks', icon: IconLayoutKanban },
  { key: 'schedules', label: 'Schedules', icon: IconClock },
  { key: 'userbot', label: 'Userbot', icon: IconBrandTelegram },
  { key: 'google', label: 'Google', icon: IconBrandGoogle },
  { key: 'settings', label: 'Settings', icon: IconSettings },
  { key: 'help', label: 'Help', icon: IconHelp },
] as const

export function App() {
  const { t, lang, setLang } = useI18n()
  const [authed, setAuthed] = useState<boolean | null>(null)
  const [pwSet, setPwSet] = useState(true)
  const [view, setViewState] = useState<View>(
    () => (localStorage.getItem('pa.view') as View) || 'agents',
  )
  const setView = (v: View) => {
    localStorage.setItem('pa.view', v)
    setViewState(v)
  }

  useEffect(() => {
    onUnauthorized(() => setAuthed(false))
    api.authStatus()
      .then((s) => { setPwSet(s.password_set); setAuthed(s.authed) })
      .catch(() => setAuthed(false))
  }, [])

  if (authed === null) return <Center h="100vh"><Loader /></Center>
  if (!authed) return <LoginScreen passwordSet={pwSet} onAuthed={() => setAuthed(true)} />

  const logout = () => { api.logout().catch(() => {}); clearToken(); setAuthed(false) }

  return (
    <AppShell header={{ height: 56 }} navbar={{ width: 240, breakpoint: 'sm' }} padding="lg">
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group gap="sm">
            <ThemeIcon variant="gradient" gradient={{ from: 'indigo', to: 'cyan' }} radius="md" size="lg">
              <IconBolt size={18} />
            </ThemeIcon>
            <Title order={4}>PersonalAgent</Title>
            <Badge variant="light" color="gray" size="sm">{t('admin')}</Badge>
          </Group>
          <Group gap="xs">
            <SegmentedControl
              size="xs"
              value={lang}
              onChange={(v) => setLang(v as Lang)}
              data={[{ label: 'EN', value: 'en' }, { label: 'RU', value: 'ru' }]}
            />
            <Tooltip label={t('Log out')}>
              <ActionIcon variant="subtle" color="gray" onClick={logout} aria-label="logout">
                <IconLogout size={18} />
              </ActionIcon>
            </Tooltip>
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="sm">
        {NAV.map((n) => (
          <NavLink
            key={n.key}
            active={view === n.key}
            label={t(n.label)}
            leftSection={<n.icon size={18} stroke={1.6} />}
            onClick={() => setView(n.key as View)}
            mb={4}
          />
        ))}
      </AppShell.Navbar>

      <AppShell.Main>
        {view === 'agents' && <AgentsPage />}
        {view === 'skills' && <SkillsPage />}
        {view === 'mcp' && <McpPage />}
        {view === 'tasks' && <TasksPage />}
        {view === 'schedules' && <SchedulesPage />}
        {view === 'userbot' && <UserbotPage />}
        {view === 'google' && <GooglePage />}
        {view === 'settings' && <SettingsPage />}
        {view === 'help' && <HelpPage navigate={setView} />}
      </AppShell.Main>
    </AppShell>
  )
}
