import { useEffect, useState, useCallback } from 'react'
import {
  Card, Stack, Title, Text, PasswordInput, TextInput, Button, Switch, Group, Badge, Center, Loader, ThemeIcon,
  Alert, Code,
} from '@mantine/core'
import { IconKey, IconDeviceFloppy, IconCheck, IconX, IconBrandGoogle, IconActivity, IconPlugConnected } from '@tabler/icons-react'
import { api } from '../api'
import type { SettingsResponse, WhoopStatus } from '../types'
import { withNotify } from '../lib/notify'
import { useI18n } from '../i18n'

const KEYS: [string, string, string][] = [
  ['openai_api_key', 'OpenAI API key', 'Embeddings for semantic memory'],
  ['elevenlabs_api_key', 'ElevenLabs API key', 'Voice-message transcription'],
  ['telegram_api_id', 'Telegram api_id', 'Userbot (from my.telegram.org)'],
  ['telegram_api_hash', 'Telegram api_hash', 'Userbot (from my.telegram.org)'],
  ['telegram_phone', 'Telegram phone', 'Userbot account phone (+countrycode)'],
  ['google_oauth_client_id', 'Google OAuth client id', 'Gmail/Calendar connector (Google Cloud → Web app client)'],
  ['google_oauth_client_secret', 'Google OAuth client secret', 'Gmail/Calendar connector (Google Cloud → Web app client)'],
  ['whoop_oauth_client_id', 'WHOOP OAuth client id', 'WHOOP fitness connector (developer.whoop.com app)'],
  ['whoop_oauth_client_secret', 'WHOOP OAuth client secret', 'WHOOP fitness connector (developer.whoop.com app)'],
  ['hikerapi_key', 'HikerAPI key', 'Instagram skill (hikerapi.com → Dashboard → API Keys)'],
]

function WhoopCard() {
  const { t } = useI18n()
  const [st, setSt] = useState<WhoopStatus | null>(null)
  const [rb, setRb] = useState<string | null>(null)
  const reload = useCallback(async () => setSt(await api.whoopStatus()), [])
  useEffect(() => { reload().catch(() => {}) }, [reload])
  useEffect(() => { if (st && rb === null) setRb(st.redirect_base) }, [st, rb])

  const connect = async () => {
    const r = await withNotify(() => api.whoopConnectStart(), t('Opening WHOOP…'))
    if (r?.authorize_url) window.open(r.authorize_url, '_blank', 'noopener')
  }
  if (!st) return null
  const rbChanged = rb !== null && rb !== st.redirect_base

  return (
    <Card withBorder padding="lg" radius="md">
      <Group gap="xs" mb="md"><IconActivity size={18} /><Text fw={650}>{t('WHOOP connector')}</Text></Group>
      {!st.configured && (
        <Alert color="yellow" mb="md">{t('Set the WHOOP OAuth client id + secret above and Save first.')}</Alert>
      )}
      <TextInput
        label={t('OAuth redirect base')}
        description={t('http://127.0.0.1:8765 works for connecting on this Mac. For self-connect from chat, set your public tunnel URL (e.g. ngrok static domain) here AND register the redirect URI below in the WHOOP app.')}
        placeholder="http://127.0.0.1:8765"
        value={rb ?? ''}
        onChange={(e) => setRb(e.currentTarget.value)}
        mb="xs"
      />
      {rbChanged && (
        <Button size="xs" variant="light" mb="md"
          onClick={() => withNotify(() => api.putSettings({ whoop_oauth_redirect_base: rb }), t('Saved'))
            .then(() => reload().then(() => setRb(null)))}>
          {t('Save redirect base')}
        </Button>
      )}
      <Text size="xs" c="dimmed" mb={4}>{t('Register this exact redirect URI in your WHOOP app:')}</Text>
      <Code block mb="md">{st.redirect_uri}</Code>

      {st.accounts.length === 0 ? (
        <Button leftSection={<IconPlugConnected size={16} />} disabled={!st.configured} onClick={connect}>
          {t('Connect WHOOP band')}
        </Button>
      ) : (
        <Stack gap="sm">
          {st.accounts.map((a) => (
            <Group key={a.account_id} justify="space-between" wrap="nowrap">
              <div>
                <Text size="sm" fw={500}>{a.display_name || a.email || a.account_id}</Text>
                <Group gap={6}>
                  <Badge size="sm" variant="light" color={a.authorized ? 'teal' : 'orange'}>
                    {a.authorized ? t('connected') : t('needs reconnect')}
                  </Badge>
                  {a.assigned_to.length > 0 && (
                    <Text size="xs" c="dimmed">→ {a.assigned_to.join(', ')}</Text>
                  )}
                </Group>
              </div>
              <Group gap="xs" wrap="nowrap">
                <Button size="xs" variant="light" onClick={connect}>{a.authorized ? t('Add band') : t('Reconnect')}</Button>
                <Button size="xs" color="red" variant="light"
                  onClick={() => withNotify(() => api.whoopDisconnect(a.account_id), t('Disconnected')).then(() => reload())}>
                  {t('Disconnect')}
                </Button>
              </Group>
            </Group>
          ))}
          <Button size="xs" variant="subtle" leftSection={<IconPlugConnected size={14} />} onClick={connect}>
            {t('Connect another band')}
          </Button>
        </Stack>
      )}

      <Text size="xs" c="dimmed" mt="md">
        {st.enabled_for.length
          ? `${t('Enabled for bots:')} ${st.enabled_for.join(', ')}`
          : t('No bot has WHOOP access yet — enable it per bot in Agents → Config.')}
      </Text>
    </Card>
  )
}

export function SettingsPage() {
  const { t } = useI18n()
  const [s, setS] = useState<SettingsResponse | null>(null)
  const [vals, setVals] = useState<Record<string, string>>({})
  const [redir, setRedir] = useState<string | null>(null)
  const reload = useCallback(async () => setS(await api.getSettings()), [])
  useEffect(() => { reload().catch(() => {}) }, [reload])
  useEffect(() => {
    if (s && redir === null) setRedir(s.keys['google_oauth_redirect_base']?.value || '')
  }, [s, redir])

  if (!s) return <Center h={200}><Loader /></Center>
  const km = s.keys
  const storedRedir = km['google_oauth_redirect_base']?.value || ''
  const redirChanged = redir !== null && redir !== storedRedir
  const dirty = Object.values(vals).some((v) => v) || redirChanged

  return (
    <Stack gap="lg" maw={680}>
      <div>
        <Title order={2}>{t('Settings')}</Title>
        <Text c="dimmed" size="sm">
          {t('API keys and feature flags. Keys are stored locally (0600) and never shown in full.')}
        </Text>
      </div>

      <Card withBorder padding="lg" radius="md">
        <Group gap="xs" mb="md"><IconKey size={18} /><Text fw={650}>{t('API keys')}</Text></Group>
        <Stack gap="lg">
          {KEYS.map(([k, label, desc]) => {
            const set = km[k]?.set
            return (
              <div key={k}>
                <Group justify="space-between" mb={6} wrap="nowrap">
                  <Group gap={10} wrap="nowrap">
                    <ThemeIcon size="md" radius="xl" variant="light" color={set ? 'teal' : 'gray'}>
                      {set ? <IconCheck size={15} /> : <IconX size={15} />}
                    </ThemeIcon>
                    <div>
                      <Text size="sm" fw={500}>{t(label)}</Text>
                      <Text size="xs" c="dimmed">{t(desc)}</Text>
                    </div>
                  </Group>
                  <Badge variant="light" color={set ? 'teal' : 'gray'} style={{ flexShrink: 0 }}>
                    {set ? `${t('Configured')} · ${km[k].hint}` : t('Not set')}
                  </Badge>
                </Group>
                <PasswordInput
                  value={vals[k] ?? ''}
                  onChange={(e) => setVals({ ...vals, [k]: e.currentTarget.value })}
                  placeholder={t('enter to set / replace')}
                />
              </div>
            )
          })}
          <Group>
            <Button leftSection={<IconDeviceFloppy size={16} />} disabled={!dirty} onClick={() => {
              const body: Record<string, string> = Object.fromEntries(Object.entries(vals).filter(([, v]) => v))
              if (redirChanged) body.google_oauth_redirect_base = redir as string
              withNotify(() => api.putSettings(body), t('Saved')).then((r) => { if (r) { setS(r); setVals({}); setRedir(null) } })
            }}>{t('Save keys')}</Button>
          </Group>
        </Stack>
      </Card>

      <Card withBorder padding="lg" radius="md">
        <Group gap="xs" mb="md"><IconBrandGoogle size={18} /><Text fw={650}>{t('Google connector')}</Text></Group>
        <TextInput
          label={t('OAuth redirect base')}
          description={t('Where Google redirects after consent. Default http://127.0.0.1:8765 works for admin connect on this Mac. Set a public https base only when enabling agent-driven connect from Telegram (tunnel).')}
          placeholder="http://127.0.0.1:8765"
          value={redir ?? ''}
          onChange={(e) => setRedir(e.currentTarget.value)}
        />
        <Text size="xs" c="dimmed" mt={8}>
          {t('The exact redirect URI to register in your Google Cloud OAuth client is shown on the Google page.')}
        </Text>
      </Card>

      <WhoopCard />

      <Card withBorder padding="lg" radius="md">
        <Text fw={650} mb="md">{t('Features')}</Text>
        <Switch
          label={t('Long-term memory')}
          description={t('Agents store and recall conversations')}
          checked={s.memory_enabled}
          onChange={(e) => withNotify(() => api.putSettings({ memory_enabled: e.currentTarget.checked }), t('Updated')).then((r) => r && setS(r))}
        />
      </Card>
    </Stack>
  )
}
