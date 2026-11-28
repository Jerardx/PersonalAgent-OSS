import { useEffect, useState, useCallback, useRef } from 'react'
import {
  Card, Stack, Title, Text, Badge, Button, Group, Alert, Center, Loader, ThemeIcon,
  Code, Switch, Select, CopyButton, ActionIcon, Tooltip, Chip,
} from '@mantine/core'
import {
  IconBrandGoogle, IconInfoCircle, IconPlus, IconTrash, IconCopy, IconCheck, IconRefresh,
} from '@tabler/icons-react'
import { api } from '../api'
import type { GoogleStatus, GoogleAccount } from '../types'
import { withNotify } from '../lib/notify'
import { useI18n } from '../i18n'

const SCOPE_LABEL: Record<string, string> = {
  'https://www.googleapis.com/auth/gmail.modify': 'Gmail чтение+разбор',
  'https://www.googleapis.com/auth/gmail.send': 'Gmail отправка',
  'https://www.googleapis.com/auth/gmail.readonly': 'Gmail чтение',
  'https://www.googleapis.com/auth/calendar.events': 'Календарь (события)',
  'https://www.googleapis.com/auth/calendar.readonly': 'Календарь (чтение)',
  'https://www.googleapis.com/auth/userinfo.email': 'email',
  openid: 'openid',
}

export function GooglePage() {
  const { t } = useI18n()
  const [st, setSt] = useState<GoogleStatus | null>(null)
  const [accts, setAccts] = useState<GoogleAccount[]>([])
  const [preset, setPreset] = useState('full')
  const pollRef = useRef<number | null>(null)

  const reloadAccts = useCallback(async () => setAccts(await api.googleAccounts()), [])
  const reload = useCallback(async () => {
    setSt(await api.googleStatus())
    await reloadAccts()
  }, [reloadAccts])

  useEffect(() => {
    reload().catch(() => setSt({ available: false, configured: false, redirect_uri: '', redirect_base: '' }))
    const onFocus = () => reloadAccts().catch(() => {})
    window.addEventListener('focus', onFocus)
    return () => {
      window.removeEventListener('focus', onFocus)
      if (pollRef.current) window.clearInterval(pollRef.current)
    }
  }, [reload, reloadAccts])

  const connect = async () => {
    const r = await withNotify(() => api.googleConnectStart(preset), t('Opening Google…'))
    if (!r) return
    window.open(r.authorize_url, '_blank', 'noopener')
    // poll for the new account to land via the callback
    let n = 0
    if (pollRef.current) window.clearInterval(pollRef.current)
    pollRef.current = window.setInterval(() => {
      n += 1
      reloadAccts().catch(() => {})
      if (n > 40 && pollRef.current) window.clearInterval(pollRef.current)
    }, 2500)
  }

  if (!st) return <Center h={200}><Loader /></Center>

  return (
    <Stack gap="lg" maw={720}>
      <div>
        <Title order={2}>{t('Google')}</Title>
        <Text c="dimmed" size="sm">
          {t('Connect Gmail + Calendar accounts and assign each to specific bots. Read-first; per-account write toggle.')}
        </Text>
      </div>

      {!st.available && (
        <Alert icon={<IconInfoCircle size={18} />} color="red" title={t('Google libraries not installed')}>
          {t('Run the dependency install (google-api-python-client etc.) and restart the orchestrator.')}
        </Alert>
      )}

      {st.available && !st.configured && (
        <Alert icon={<IconInfoCircle size={18} />} color="yellow" title={t('Not configured')}>
          {t('Set google_oauth_client_id + client_secret (and optionally a redirect base) in Settings first.')}
        </Alert>
      )}

      {st.available && (
        <Card withBorder padding="lg" radius="md">
          <Group gap="xs" mb={6}><IconInfoCircle size={16} /><Text fw={650}>{t('Setup (one-time, in Google Cloud)')}</Text></Group>
          <Text size="sm" c="dimmed" mb={8}>
            {t('Create an OAuth client of type "Web application", enable the Gmail + Calendar APIs, add yourself (and any user) under Test users, then register this exact redirect URI:')}
          </Text>
          <Group gap={8} wrap="nowrap">
            <Code style={{ flex: 1, wordBreak: 'break-all' }}>{st.redirect_uri || '(set redirect base in Settings)'}</Code>
            {st.redirect_uri && (
              <CopyButton value={st.redirect_uri}>
                {({ copied, copy }) => (
                  <Tooltip label={copied ? t('Copied') : t('Copy')}>
                    <ActionIcon variant="light" color={copied ? 'teal' : 'gray'} onClick={copy}>
                      {copied ? <IconCheck size={16} /> : <IconCopy size={16} />}
                    </ActionIcon>
                  </Tooltip>
                )}
              </CopyButton>
            )}
          </Group>
        </Card>
      )}

      <Card withBorder padding="lg" radius="md">
        <Group justify="space-between" mb="md">
          <Group gap="xs"><IconBrandGoogle size={18} /><Text fw={650}>{t('Connect an account')}</Text></Group>
          <ActionIcon variant="subtle" color="gray" onClick={() => reloadAccts()} aria-label="refresh">
            <IconRefresh size={16} />
          </ActionIcon>
        </Group>
        <Group align="flex-end">
          <Select
            label={t('Scopes')}
            data={[
              { value: 'full', label: t('Gmail (read+send) + Calendar') },
              { value: 'readonly', label: t('Read-only (Gmail + Calendar)') },
              { value: 'calendar_only', label: t('Calendar only') },
            ]}
            value={preset}
            onChange={(v) => setPreset(v || 'full')}
            w={280}
          />
          <Button leftSection={<IconPlus size={16} />} disabled={!st.configured} onClick={connect}>
            {t('Connect a Google account')}
          </Button>
        </Group>
        <Text size="xs" c="dimmed" mt={8}>
          {t('Opens Google in a new tab. Sign in to the account to connect and approve — it appears below when done.')}
        </Text>
      </Card>

      {accts.length > 0 && (
        <Stack gap="sm">
          <Text fw={650}>{t('Connected accounts')}</Text>
          {accts.map((g) => (
            <Card key={g.account_id} withBorder padding="md" radius="md">
              <Group justify="space-between" align="flex-start">
                <Group align="flex-start">
                  <ThemeIcon color={g.authorized ? 'teal' : 'red'} variant="light" size="xl" radius="xl">
                    <IconBrandGoogle size={20} />
                  </ThemeIcon>
                  <div>
                    <Group gap={8}>
                      <Text fw={650}>{g.email || g.account_id}</Text>
                      <Badge size="sm" variant="light" color={g.connected_via === 'agent' ? 'grape' : 'gray'}>
                        {g.connected_via === 'agent' ? `${t('via bot')} ${g.connected_by}` : t('via admin')}
                      </Badge>
                      {!g.authorized && <Badge size="sm" color="red" variant="light">{t('needs reconnect')}</Badge>}
                    </Group>
                    <Group gap={6} mt={6}>
                      {g.scopes.filter((s) => s !== 'openid').map((s) => (
                        <Chip key={s} size="xs" checked={false} variant="outline" readOnly>
                          {SCOPE_LABEL[s] || s.split('/').pop()}
                        </Chip>
                      ))}
                    </Group>
                    <Text size="xs" c="dimmed" mt={6}>
                      {t('Assigned to')}: {g.assigned_to.length ? g.assigned_to.join(', ') : t('no bots yet — assign under each bot\'s Config')}
                    </Text>
                  </div>
                </Group>
                <Stack gap="xs" align="flex-end">
                  <Switch
                    label={t('Write')}
                    checked={g.write_enabled}
                    onChange={(e) => withNotify(() => api.googleSetWrite(g.account_id, e.currentTarget.checked), t('Updated')).then(() => reloadAccts())}
                  />
                  <Button size="xs" color="red" variant="light" leftSection={<IconTrash size={14} />}
                    onClick={() => {
                      if (!confirm(t('Disconnect {email}? This revokes the token at Google and removes it from all bots.', { email: g.email || g.account_id }))) return
                      withNotify(() => api.googleDisconnect(g.account_id), t('Disconnected')).then(() => reloadAccts())
                    }}>
                    {t('Disconnect')}
                  </Button>
                </Stack>
              </Group>
            </Card>
          ))}
        </Stack>
      )}

      <Text size="xs" c="dimmed">
        {t('Per-account access is a soft gate: a bypassPermissions bot has shell access and could read token files directly. Real isolation needs an OS-level boundary. Tokens are stored 0600 and git-ignored. Apps in Google "Testing" status expire refresh tokens ~weekly — reconnect when prompted.')}
      </Text>
    </Stack>
  )
}
