import { useEffect, useState, useCallback } from 'react'
import {
  Card, Group, Stack, Title, Text, Badge, Button, SimpleGrid, ActionIcon, Modal,
  TextInput, PasswordInput, Select, Switch, Drawer, Tabs, Textarea, Pill, ScrollArea,
  Loader, Center, Tooltip, Divider, TagsInput, MultiSelect, SegmentedControl,
} from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import {
  IconPlayerPlay, IconPlayerStop, IconRefresh, IconRefreshAlert, IconTrash, IconPlus, IconSettings2,
  IconCircleFilled, IconSend, IconUserPlus, IconCheck,
  IconArrowUp, IconArrowDown, IconArrowLeft, IconArrowRight, IconCornerDownLeft, IconArrowBackUp,
} from '@tabler/icons-react'
import { api } from '../api'
import type { AgentView, Access, Model, PermMode, MemScope, Runtime } from '../types'
import { withNotify } from '../lib/notify'
import { useI18n } from '../i18n'

const STATE_COLOR: Record<string, string> = {
  ready: 'teal', starting: 'yellow', confirming: 'yellow', exited: 'red', stopped: 'gray',
}

// Agent name = workspace id (folder + agent_id). Must match ^[a-z0-9][a-z0-9_-]{0,30}$.
// Slugify any input (incl. Cyrillic) so the field is always valid.
const TRANSLIT: Record<string, string> = {
  а: 'a', б: 'b', в: 'v', г: 'g', д: 'd', е: 'e', ё: 'e', ж: 'zh', з: 'z', и: 'i', й: 'y',
  к: 'k', л: 'l', м: 'm', н: 'n', о: 'o', п: 'p', р: 'r', с: 's', т: 't', у: 'u', ф: 'f',
  х: 'h', ц: 'ts', ч: 'ch', ш: 'sh', щ: 'sch', ъ: '', ы: 'y', ь: '', э: 'e', ю: 'yu', я: 'ya',
}
function slugify(s: string): string {
  return s.toLowerCase().split('').map((c) => TRANSLIT[c] ?? c).join('')
    .replace(/[^a-z0-9_-]+/g, '-')
    .replace(/-{2,}/g, '-')
    .replace(/^[-_]+/, '')
    .slice(0, 31)
}

function Status({ a }: { a: AgentView }) {
  const { t } = useI18n()
  const color = a.running ? STATE_COLOR[a.state] ?? 'gray' : 'gray'
  return (
    <Badge color={color} variant="light" leftSection={<IconCircleFilled size={8} />}>
      {t(a.running ? a.state : 'stopped')}
    </Badge>
  )
}

export function AgentsPage() {
  const { t } = useI18n()
  const [agents, setAgents] = useState<AgentView[]>([])
  const [loading, setLoading] = useState(true)
  const [addOpen, addH] = useDisclosure(false)
  const [selected, setSelected] = useState<string | null>(null)

  const reload = useCallback(async () => {
    setAgents(await api.listAgents())
    setLoading(false)
  }, [])
  useEffect(() => {
    reload().catch(() => setLoading(false))
    const tm = setInterval(() => reload().catch(() => {}), 5000)
    return () => clearInterval(tm)
  }, [reload])

  return (
    <Stack gap="lg">
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={2}>{t('Agents')}</Title>
          <Text c="dimmed" size="sm">{t('Each bot is its own always-on Claude Code workspace.')}</Text>
        </div>
        <Button leftSection={<IconPlus size={16} />} onClick={addH.open}>{t('Add bot')}</Button>
      </Group>

      {loading ? (
        <Center h={240}><Loader /></Center>
      ) : agents.length === 0 ? (
        <Card withBorder padding="xl">
          <Text c="dimmed" ta="center">{t('No bots yet — click Add bot to connect one.')}</Text>
        </Card>
      ) : (
        <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
          {agents.map((a) => (
            <Card key={a.config.name} withBorder shadow="sm" padding="lg" radius="md">
              <Group justify="space-between" mb={6}>
                <Text fw={650} size="lg">{a.config.name}</Text>
                <Status a={a} />
              </Group>
              <Group gap={6} mb="md">
                <Badge variant="light" size="sm" tt="none" color={a.config.runtime === 'codex' ? 'grape' : 'orange'}>
                  {a.config.runtime === 'codex' ? 'Codex' : 'Claude'}
                </Badge>
                <Badge variant="default" size="sm" tt="none">
                  {a.config.runtime === 'codex' ? (a.config.codex_model || t('default model')) : a.config.model}
                </Badge>
                <Badge variant="default" size="sm" tt="none" color={a.config.permission_mode === 'bypassPermissions' ? 'orange' : 'blue'}>
                  {t(a.config.permission_mode === 'bypassPermissions' ? 'bypass' : 'ask in bot')}
                </Badge>
                {!a.config.bot_token_set && <Badge variant="light" color="red" size="sm">{t('no token')}</Badge>}
              </Group>
              <Group gap="xs">
                <Button size="xs" variant="light" color="teal" leftSection={<IconPlayerPlay size={14} />}
                  onClick={() => withNotify(() => api.start(a.config.name), t('Start')).then(reload)}>{t('Start')}</Button>
                <Button size="xs" variant="light" color="gray" leftSection={<IconPlayerStop size={14} />}
                  onClick={() => withNotify(() => api.stop(a.config.name), t('Stop')).then(reload)}>{t('Stop')}</Button>
                <Tooltip label={t('Restart (keeps conversation)')}>
                  <ActionIcon variant="light" size="lg"
                    onClick={() => withNotify(() => api.restart(a.config.name), t('Restart')).then(reload)}>
                    <IconRefresh size={16} />
                  </ActionIcon>
                </Tooltip>
                <Tooltip label={t('Restart fresh (clean context)')}>
                  <ActionIcon variant="light" size="lg" color="orange"
                    onClick={() => { if (confirm(t('Restart {name} with a CLEAN context? The current conversation is discarded.', { name: a.config.name }))) withNotify(() => api.restart(a.config.name, true), t('Restart')).then(reload) }}>
                    <IconRefreshAlert size={16} />
                  </ActionIcon>
                </Tooltip>
                <Button size="xs" variant="subtle" ml="auto" leftSection={<IconSettings2 size={14} />}
                  onClick={() => setSelected(a.config.name)}>{t('Manage')}</Button>
              </Group>
            </Card>
          ))}
        </SimpleGrid>
      )}

      <AddAgentModal opened={addOpen} onClose={addH.close} onDone={reload} />
      <AgentDrawer name={selected} onClose={() => setSelected(null)} onChanged={reload} />
    </Stack>
  )
}

function AddAgentModal({ opened, onClose, onDone }: { opened: boolean; onClose: () => void; onDone: () => void }) {
  const { t } = useI18n()
  const [name, setName] = useState('')
  const [token, setToken] = useState('')
  const [model, setModel] = useState<Model>('sonnet')
  const [perm, setPerm] = useState<PermMode>('bypassPermissions')
  return (
    <Modal opened={opened} onClose={onClose} title={t('Add a Telegram bot')} centered>
      <Stack>
        <Text size="sm" c="dimmed">{t('Create a bot in @BotFather and paste its token. A new agent workspace is scaffolded automatically.')}</Text>
        <TextInput label={t('Name')} placeholder="work"
          description={t('Latin letters, digits, - and _ (auto-formatted) — used as the workspace id.')}
          value={name} onChange={(e) => setName(slugify(e.currentTarget.value))} />
        <PasswordInput label={t('Bot token')} placeholder="123456:AA…" value={token} onChange={(e) => setToken(e.currentTarget.value)} />
        <Group grow>
          <Select label={t('Model')} data={['sonnet', 'opus']} value={model} onChange={(v) => setModel(v as Model)} />
          <Select label={t('Permissions')}
            data={[{ value: 'bypassPermissions', label: t('Bypass (no prompts)') }, { value: 'default', label: t('Ask in bot') }]}
            value={perm} onChange={(v) => setPerm(v as PermMode)} />
        </Group>
        <Button mt="sm" disabled={!name.replace(/[-_]+$/, '')}
          onClick={() => withNotify(
            () => api.createAgent({ name: name.replace(/[-_]+$/, ''), bot_token: token, model, permission_mode: perm }), t('Create'))
            .then((r) => { if (r) { onDone(); onClose(); setName(''); setToken('') } })}>
          {t('Create')}
        </Button>
      </Stack>
    </Modal>
  )
}

function AgentDrawer({ name, onClose, onChanged }: { name: string | null; onClose: () => void; onChanged: () => void }) {
  const { t } = useI18n()
  const [a, setA] = useState<AgentView | null>(null)
  const reload = useCallback(async () => { if (name) setA(await api.getAgent(name)) }, [name])
  useEffect(() => { setA(null); if (name) reload().catch(() => {}) }, [name, reload])

  return (
    <Drawer opened={!!name} onClose={onClose} position="right" size="xl"
      title={<Group gap="xs"><Text fw={650}>{name}</Text>{a && <Status a={a} />}</Group>}>
      {!a ? <Center h={200}><Loader /></Center> : (
        <Stack>
          <Group>
            <Button size="xs" variant="light" color="teal" leftSection={<IconPlayerPlay size={14} />}
              onClick={() => withNotify(() => api.start(name!), t('Start')).then(() => { reload(); onChanged() })}>{t('Start')}</Button>
            <Button size="xs" variant="light" color="gray" leftSection={<IconPlayerStop size={14} />}
              onClick={() => withNotify(() => api.stop(name!), t('Stop')).then(() => { reload(); onChanged() })}>{t('Stop')}</Button>
            <Button size="xs" variant="light" leftSection={<IconRefresh size={14} />}
              onClick={() => withNotify(() => api.restart(name!), t('Restart')).then(() => { reload(); onChanged() })}>{t('Restart')}</Button>
            <Tooltip label={t('Restart fresh (clean context)')}>
              <Button size="xs" variant="light" color="orange" leftSection={<IconRefreshAlert size={14} />}
                onClick={() => { if (confirm(t('Restart {name} with a CLEAN context? The current conversation is discarded.', { name: name! }))) withNotify(() => api.restart(name!, true), t('Restart')).then(() => { reload(); onChanged() }) }}>{t('Fresh')}</Button>
            </Tooltip>
            <Button size="xs" variant="subtle" color="red" ml="auto" leftSection={<IconTrash size={14} />}
              onClick={() => { if (confirm(t('Delete agent {name}? (workspace files kept)', { name: name! }))) withNotify(() => api.deleteAgent(name!), t('Delete')).then(() => { onChanged(); onClose() }) }}>{t('Delete')}</Button>
          </Group>
          <Tabs defaultValue="config">
            <Tabs.List>
              <Tabs.Tab value="config">{t('Config')}</Tabs.Tab>
              <Tabs.Tab value="access">{t('Access')}</Tabs.Tab>
              <Tabs.Tab value="persona">CLAUDE.md</Tabs.Tab>
              <Tabs.Tab value="logs">{t('Logs')}</Tabs.Tab>
            </Tabs.List>
            <Tabs.Panel value="config" pt="md"><ConfigTab a={a} onSaved={() => { reload(); onChanged() }} /></Tabs.Panel>
            <Tabs.Panel value="access" pt="md"><AccessTab name={name!} access={a.access} /></Tabs.Panel>
            <Tabs.Panel value="persona" pt="md"><PersonaTab name={name!} initial={a.claude_md ?? ''} /></Tabs.Panel>
            <Tabs.Panel value="logs" pt="md"><LogsTab name={name!} initial={a.tail ?? ''} /></Tabs.Panel>
          </Tabs>
        </Stack>
      )}
    </Drawer>
  )
}

function ConfigTab({ a, onSaved }: { a: AgentView; onSaved: () => void }) {
  const { t } = useI18n()
  const c = a.config
  const [runtime, setRuntime] = useState<Runtime>(c.runtime ?? 'claude')
  const [model, setModel] = useState<Model>(c.model)
  const [codexModel, setCodexModel] = useState(c.codex_model ?? '')
  const [perm, setPerm] = useState<PermMode>(c.permission_mode)
  const [scope, setScope] = useState<MemScope>(c.memory_scope)
  const [userbot, setUserbot] = useState(!!c.userbot_access)
  const [selfConnect, setSelfConnect] = useState(!!c.self_connect_allow)
  const [agentAdmin, setAgentAdmin] = useState(!!c.agent_admin_allow)
  const [wAccts, setWAccts] = useState<{ value: string; label: string }[]>([])
  const [wAssigned, setWAssigned] = useState<string[]>(
    (c.whoop_accounts || '').split(',').map((s) => s.trim()).filter(Boolean),
  )
  const [teams, setTeams] = useState<string[]>(
    (c.delegate_groups || '').split(',').map((s) => s.trim()).filter(Boolean),
  )
  const [allTeams, setAllTeams] = useState<string[]>([])
  const [notes, setNotes] = useState(c.notes)
  const [token, setToken] = useState('')
  const [acct, setAcct] = useState<string | null>(null)
  const [gAccts, setGAccts] = useState<{ value: string; label: string }[]>([])
  const [gAssigned, setGAssigned] = useState<string[]>(
    (c.google_accounts || '').split(',').map((s) => s.trim()).filter(Boolean),
  )
  const avail = c.available_skills ?? []
  const [skills, setSkills] = useState<string[]>(
    (c.enabled_skills ?? '').split(',').map((s) => s.trim()).filter(Boolean),
  )
  useEffect(() => {
    api.userbotStatus()
      .then((s) => setAcct(s.authorized ? (s.username ? '@' + s.username : s.user ?? null) : null))
      .catch(() => {})
    api.googleAccounts()
      .then((list) => setGAccts(list.map((g) => ({ value: g.account_id, label: g.email || g.account_id }))))
      .catch(() => {})
    api.whoopStatus()
      .then((s) => setWAccts(s.accounts.map((w) => ({ value: w.account_id, label: w.display_name || w.email || w.account_id }))))
      .catch(() => {})
    api.listAgents()
      .then((list) => {
        const s = new Set<string>()
        list.forEach((x) => (x.config.delegate_groups || '').split(',').forEach((g) => {
          const tname = g.trim()
          if (tname) s.add(tname)
        }))
        setAllTeams([...s])
      })
      .catch(() => {})
  }, [])
  return (
    <Stack>
      <SegmentedControl
        data={[{ value: 'claude', label: 'Claude Code' }, { value: 'codex', label: 'Codex' }]}
        value={runtime} onChange={(v) => setRuntime(v as Runtime)} />
      {runtime !== (c.runtime ?? 'claude') && (
        <Text size="xs" c="orange">
          {t('Switching the runtime starts a new conversation on the next Restart (memory, tasks, skills and MCP carry over).')}
        </Text>
      )}
      <Group grow>
        {runtime === 'codex' ? (
          <TextInput label={t('Codex model')} placeholder={t('Codex default')}
            description={t('Leave empty for the default from ~/.codex/config.toml')}
            value={codexModel} onChange={(e) => setCodexModel(e.currentTarget.value.trim())} />
        ) : (
          <Select label={t('Model')} data={['sonnet', 'opus']} value={model} onChange={(v) => setModel(v as Model)} />
        )}
        <Select label={t('Permission mode')}
          description={runtime === 'codex' ? t('Codex can\'t ask in Telegram: “ask” = workspace sandbox, no prompts') : undefined}
          data={[{ value: 'bypassPermissions', label: t('Bypass (no prompts)') }, { value: 'default', label: runtime === 'codex' ? t('Sandboxed') : t('Ask in bot') }]}
          value={perm} onChange={(v) => setPerm(v as PermMode)} />
      </Group>
      <Select label={t('Memory scope')}
        description={t('Scope of the memory_search tool. Not a hard isolation boundary — a bypassPermissions bot has shell access.')}
        data={[{ value: 'own', label: t('Own messages only') }, { value: 'team', label: t('Team agents') }, { value: 'all', label: t('All agents') }]}
        value={scope} onChange={(v) => setScope(v as MemScope)} />
      <Switch
        label={t('Telegram account access')}
        description={acct
          ? t("Lets this bot read {acct}'s Telegram account (read-only). Off = no access — recommended for shared / group bots.", { acct })
          : t('No Telegram account connected — connect one in the Userbot tab.')}
        checked={userbot}
        onChange={(e) => setUserbot(e.currentTarget.checked)} />
      <MultiSelect
        label={t('WHOOP bands')}
        description={wAccts.length
          ? t('WHOOP bands this bot may read (recovery / sleep / strain) via the whoop skill. Connect a band in Settings → WHOOP, or let the user self-connect from chat (below).')
          : t('No WHOOP band connected yet — connect one in Settings → WHOOP, or enable self-connect below.')}
        placeholder={wAssigned.length ? '' : t('click to assign bands')}
        data={wAccts}
        value={wAssigned}
        onChange={setWAssigned}
        searchable
        clearable
        disabled={wAccts.length === 0} />
      <Switch
        label={t('Allow connecting accounts from chat')}
        description={t('Lets the user connect their OWN Google / WHOOP account by talking to this bot (the account binds to this bot). Needs the public OAuth callback (tunnel) configured. Off = operator-only connect.')}
        checked={selfConnect}
        onChange={(e) => setSelfConnect(e.currentTarget.checked)} />
      <Switch
        label={t('Can manage other bots from chat')}
        description={t('Gives this bot the agentadmin MCP rights: create new bots (token from @BotFather), start/stop/restart, edit their CLAUDE.md / MCP / skills, delete — on request in Telegram. New bots can only be allowlisted for users already allowed on this bot. Also enable the agentadmin MCP for this bot. Off = admin-only.')}
        checked={agentAdmin}
        onChange={(e) => setAgentAdmin(e.currentTarget.checked)} />
      <TagsInput
        label={t('Delegation teams')}
        description={t('Bots in the same team can delegate to each other. Empty = out of delegation.')}
        placeholder={t('team name, Enter')}
        data={allTeams}
        value={teams}
        onChange={setTeams} />
      <MultiSelect
        label={t('Google accounts')}
        description={gAccts.length
          ? t('Gmail/Calendar accounts this bot may use. Soft gate (a bypass bot has shell access) — connect accounts on the Google page. Enable the "google" MCP + Restart to load the tools.')
          : t('No Google accounts connected yet — connect one on the Google page.')}
        placeholder={gAssigned.length ? '' : t('click to assign accounts')}
        data={gAccts}
        value={gAssigned}
        onChange={setGAssigned}
        searchable
        clearable
        disabled={gAccts.length === 0} />
      {avail.length > 0 && (
        <div>
          <Text size="sm" fw={500} mb={4}>{t('Skills')}</Text>
          <Text size="xs" c="dimmed" mb={6}>{t('Adds/removes the skill files; applies on next Restart.')}</Text>
          <Stack gap={6}>
            {avail.map((s) => (
              <Switch key={s.name} size="sm" label={s.name} checked={skills.includes(s.name)}
                onChange={(e) => setSkills(e.currentTarget.checked
                  ? [...skills, s.name]
                  : skills.filter((x) => x !== s.name))} />
            ))}
          </Stack>
        </div>
      )}
      <PasswordInput label={t('Bot token')} description={c.bot_token_set ? t('set: {hint}', { hint: c.bot_token_hint }) : t('not set')}
        placeholder={t('replace token…')} value={token} onChange={(e) => setToken(e.currentTarget.value)} />
      <TextInput label={t('Notes')} value={notes} onChange={(e) => setNotes(e.currentTarget.value)} />
      <Group>
        <Button onClick={() => {
          const b: Record<string, unknown> = { runtime, model, codex_model: codexModel, permission_mode: perm, memory_scope: scope, userbot_access: userbot, self_connect_allow: selfConnect, agent_admin_allow: agentAdmin, whoop_accounts: wAssigned.join(','), delegate_groups: teams.join(','), google_accounts: gAssigned.join(','), enabled_skills: skills.join(','), notes }
          if (token) b.bot_token = token
          withNotify(() => api.updateAgent(c.name, b), t('Saved')).then(() => { setToken(''); onSaved() })
        }}>{t('Save config')}</Button>
        <Text size="xs" c="dimmed">{t('Changes apply on next Restart.')}</Text>
      </Group>
    </Stack>
  )
}

function AccessTab({ name, access }: { name: string; access?: Access }) {
  const { t } = useI18n()
  const [acc, setAcc] = useState<Access | undefined>(access)
  const [uid, setUid] = useState('')
  const [gid, setGid] = useState('')
  const [reqMention, setReqMention] = useState(true)
  useEffect(() => setAcc(access), [access])
  if (!acc) return null
  const pending = Object.entries(acc.pending || {})
  return (
    <Stack>
      <Select label={t('DM policy')} data={['pairing', 'allowlist', 'disabled']} value={acc.dmPolicy}
        onChange={(v) => v && withNotify(() => api.setPolicy(name, v)).then((r) => r && setAcc(r))} />
      <div>
        <Text size="sm" fw={500} mb={6}>{t('Allowed user IDs')}</Text>
        <Group gap={6}>
          {acc.allowFrom.length === 0 && <Text size="sm" c="dimmed">{t('none')}</Text>}
          {acc.allowFrom.map((id) => (
            <Pill key={id} withRemoveButton onRemove={() => withNotify(() => api.removeAllow(name, id)).then((r) => r && setAcc(r))}>{id}</Pill>
          ))}
        </Group>
      </div>
      <Group align="flex-end">
        <TextInput label={t('Add user ID')} placeholder={t('numeric id')} value={uid} onChange={(e) => setUid(e.currentTarget.value)} style={{ flex: 1 }} />
        <Button leftSection={<IconUserPlus size={16} />} onClick={() => uid && withNotify(() => api.addAllow(name, uid), t('Add')).then((r) => { if (r) { setAcc(r); setUid('') } })}>{t('Add')}</Button>
      </Group>

      <Divider label={t('Groups')} labelPosition="left" />
      <Text size="xs" c="dimmed" mt={-8}>
        {t("Add the bot to a Telegram group, then add the group's id (negative, starts with -100). “Require mention” = the bot only responds when @mentioned or replied to.")}
      </Text>
      <Stack gap={6}>
        {Object.entries(acc.groups || {}).length === 0 && <Text size="sm" c="dimmed">{t('no groups')}</Text>}
        {Object.entries(acc.groups || {}).map(([id, pol]) => (
          <Group key={id} justify="space-between">
            <Group gap="xs">
              <Text size="sm" ff="monospace">{id}</Text>
              <Badge size="xs" variant="light" color={pol.requireMention ? 'blue' : 'orange'}>
                {t(pol.requireMention ? 'mention only' : 'all messages')}
              </Badge>
            </Group>
            <ActionIcon variant="light" color="red"
              onClick={() => withNotify(() => api.removeGroup(name, id), t('Remove')).then((r) => r && setAcc(r))}>
              <IconTrash size={16} />
            </ActionIcon>
          </Group>
        ))}
      </Stack>
      <Group align="flex-end">
        <TextInput label={t('Group id')} placeholder="-1001234567890" value={gid} onChange={(e) => setGid(e.currentTarget.value)} style={{ flex: 1 }} />
        <Switch label={t('Require mention')} checked={reqMention} onChange={(e) => setReqMention(e.currentTarget.checked)} mb={8} />
        <Button leftSection={<IconPlus size={16} />}
          onClick={() => gid && withNotify(() => api.addGroup(name, { group_id: gid, require_mention: reqMention }), t('Add')).then((r) => { if (r) { setAcc(r); setGid('') } })}>{t('Add')}</Button>
      </Group>

      {pending.length > 0 && (
        <>
          <Divider label={t('Pending pairings')} labelPosition="left" />
          <Stack gap="xs">
            {pending.map(([code, p]) => (
              <Group key={code} justify="space-between">
                <Text size="sm"><b>{code}</b> <Text span c="dimmed">· {t('sender {id}', { id: p.senderId })}</Text></Text>
                <Button size="xs" leftSection={<IconCheck size={14} />}
                  onClick={() => withNotify(() => api.approve(name, code), t('Approve')).then((r) => r && setAcc(r))}>{t('Approve')}</Button>
              </Group>
            ))}
          </Stack>
        </>
      )}
    </Stack>
  )
}

function PersonaTab({ name, initial }: { name: string; initial: string }) {
  const { t } = useI18n()
  const [text, setText] = useState(initial)
  return (
    <Stack>
      <Textarea autosize minRows={16} maxRows={28} value={text} onChange={(e) => setText(e.currentTarget.value)}
        styles={{ input: { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', fontSize: 13 } }} />
      <Group>
        <Button onClick={() => withNotify(() => api.putClaudeMd(name, text), t('Saved'))}>{t('Save CLAUDE.md')}</Button>
      </Group>
    </Stack>
  )
}

function LogsTab({ name, initial }: { name: string; initial: string }) {
  const { t } = useI18n()
  const [tail, setTail] = useState(initial)
  const [auto, setAuto] = useState(true)
  const [prompt, setPrompt] = useState('')
  const refresh = useCallback(async () => setTail((await api.tail(name, 400)).tail), [name])
  useEffect(() => {
    if (!auto) return
    const tm = setInterval(() => { refresh().catch(() => {}) }, 3000)
    return () => clearInterval(tm)
  }, [auto, refresh])
  // Send a navigation key into the session, then refresh quickly so the UI
  // reflects the moved cursor / new prompt state.
  const sendKey = (key: string) => withNotify(() => api.key(name, key))
    .then(() => setTimeout(() => refresh().catch(() => {}), 250))
  return (
    <Stack>
      <Group justify="space-between">
        <Switch label={t('Auto-refresh')} checked={auto} onChange={(e) => setAuto(e.currentTarget.checked)} />
        <Button size="xs" variant="light" leftSection={<IconRefresh size={14} />} onClick={() => refresh()}>{t('Refresh')}</Button>
      </Group>
      <ScrollArea h={720} type="auto" style={{ border: '1px solid var(--mantine-color-dark-4)', borderRadius: 8, background: '#0a0c10' }} p="sm">
        <pre className="pane-pre">{tail || t('(no output)')}</pre>
      </ScrollArea>
      <Group gap="xs">
        <Text size="xs" c="dimmed">{t('Keys')}:</Text>
        <Tooltip label={t('Up')}><ActionIcon variant="default" onClick={() => sendKey('Up')}><IconArrowUp size={16} /></ActionIcon></Tooltip>
        <Tooltip label={t('Down')}><ActionIcon variant="default" onClick={() => sendKey('Down')}><IconArrowDown size={16} /></ActionIcon></Tooltip>
        <Tooltip label={t('Left')}><ActionIcon variant="default" onClick={() => sendKey('Left')}><IconArrowLeft size={16} /></ActionIcon></Tooltip>
        <Tooltip label={t('Right')}><ActionIcon variant="default" onClick={() => sendKey('Right')}><IconArrowRight size={16} /></ActionIcon></Tooltip>
        <Tooltip label={t('Enter')}><ActionIcon variant="filled" color="blue" onClick={() => sendKey('Enter')}><IconCornerDownLeft size={16} /></ActionIcon></Tooltip>
        <Button size="xs" variant="default" onClick={() => sendKey('Escape')}>Esc</Button>
        <Button size="xs" variant="default" onClick={() => sendKey('Space')}>{t('Space')}</Button>
        <Tooltip label="Tab"><Button size="xs" variant="default" onClick={() => sendKey('Tab')}>Tab</Button></Tooltip>
        <Tooltip label={t('Backspace')}><ActionIcon variant="default" onClick={() => sendKey('BSpace')}><IconArrowBackUp size={16} /></ActionIcon></Tooltip>
      </Group>
      <Group align="flex-end">
        <TextInput label={t('Inject a prompt')} placeholder={t('type a message to the session…')} value={prompt}
          onChange={(e) => setPrompt(e.currentTarget.value)} style={{ flex: 1 }} />
        <Button leftSection={<IconSend size={16} />}
          onClick={() => prompt && withNotify(() => api.inject(name, prompt), t('Send')).then(() => { setPrompt(''); setTimeout(() => refresh().catch(() => {}), 800) })}>{t('Send')}</Button>
      </Group>
    </Stack>
  )
}
