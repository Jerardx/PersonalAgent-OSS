import { useEffect, useState, useCallback } from 'react'
import {
  Card, Stack, Title, Text, Badge, Button, TextInput, PasswordInput, Stepper, Group,
  Alert, Center, Loader, ThemeIcon, Code,
} from '@mantine/core'
import { IconBrandTelegram, IconCheck, IconLogout, IconInfoCircle } from '@tabler/icons-react'
import { api } from '../api'
import type { UserbotStatus } from '../types'
import { withNotify } from '../lib/notify'
import { useI18n } from '../i18n'

export function UserbotPage() {
  const { t } = useI18n()
  const [st, setSt] = useState<UserbotStatus | null>(null)
  const [active, setActive] = useState(0)
  const [code, setCode] = useState('')
  const [pw, setPw] = useState('')
  const [last, setLast] = useState('')

  const reload = useCallback(async () => setSt(await api.userbotStatus()), [])
  useEffect(() => { reload().catch(() => setSt({ configured: false, authorized: false })) }, [reload])

  if (!st) return <Center h={200}><Loader /></Center>

  return (
    <Stack gap="lg" maw={640}>
      <div>
        <Title order={2}>{t('Userbot')}</Title>
        <Text c="dimmed" size="sm">{t('Your personal Telegram account — read-only access for agents you authorize.')}</Text>
      </div>

      {!st.configured && (
        <Alert icon={<IconInfoCircle size={18} />} color="yellow" title={t('Not configured')}>
          {t('Set telegram_api_id, telegram_api_hash and telegram_phone in Settings first.')}
        </Alert>
      )}

      {st.authorized ? (
        <Card withBorder padding="lg" radius="md">
          <Group justify="space-between">
            <Group>
              <ThemeIcon color="teal" variant="light" size="xl" radius="xl"><IconBrandTelegram size={22} /></ThemeIcon>
              <div>
                <Text fw={650}>{t('Connected')}</Text>
                <Text size="sm" c="dimmed">{st.user}{st.username ? ` · @${st.username}` : ''}</Text>
              </div>
            </Group>
            <Button color="red" variant="light" leftSection={<IconLogout size={16} />}
              onClick={() => withNotify(() => api.userbotLogout(), t('Log out')).then(() => { setActive(0); reload() })}>
              {t('Log out')}
            </Button>
          </Group>
        </Card>
      ) : (
        <Card withBorder padding="lg" radius="md">
          <Stepper active={active} onStepClick={setActive} size="sm">
            <Stepper.Step label={t('Request code')} description={t('Telegram sends a code')}>
              <Stack mt="md">
                <Text size="sm">{t('Telegram will send a login code to your app.')}</Text>
                <Button w="fit-content" disabled={!st.configured}
                  onClick={() => withNotify(() => api.userbotStart(), t('Send login code')).then((r) => { if (r) { setLast(JSON.stringify(r)); setActive(1) } })}>
                  {t('Send login code')}
                </Button>
              </Stack>
            </Stepper.Step>

            <Stepper.Step label={t('Enter code')} description={t('From your Telegram app')}>
              <Stack mt="md">
                <TextInput label={t('Login code')} placeholder="12345" value={code} onChange={(e) => setCode(e.currentTarget.value)} maw={220} />
                <Button w="fit-content"
                  onClick={() => withNotify(() => api.userbotCode(code)).then((r) => {
                    const x = r as { authorized?: boolean; need_2fa?: boolean } | undefined
                    if (!x) return
                    setLast(JSON.stringify(x))
                    if (x.authorized) { reload(); setActive(3) }
                    else if (x.need_2fa) setActive(2)
                  })}>
                  {t('Submit code')}
                </Button>
              </Stack>
            </Stepper.Step>

            <Stepper.Step label={t('2FA password')} description={t('If your account has one')}>
              <Stack mt="md">
                <PasswordInput label={t('2FA cloud password')} value={pw} onChange={(e) => setPw(e.currentTarget.value)} maw={320} />
                <Button w="fit-content"
                  onClick={() => withNotify(() => api.userbotPassword(pw)).then((r) => {
                    const x = r as { authorized?: boolean } | undefined
                    if (!x) return
                    setLast(JSON.stringify(x)); setPw('')
                    if (x.authorized) { reload(); setActive(3) }
                  })}>
                  {t('Submit password')}
                </Button>
              </Stack>
            </Stepper.Step>

            <Stepper.Completed>
              <Group mt="md"><IconCheck color="var(--mantine-color-teal-5)" /><Text>{t('Logged in.')}</Text></Group>
            </Stepper.Completed>
          </Stepper>
          {last && <Code block mt="md">{last}</Code>}
        </Card>
      )}

      <Text size="xs" c="dimmed">
        {t("Read-only — agents can search contacts and read chats, never send or delete. Grant access per-agent under each agent's Config → Userbot access.")}
      </Text>
    </Stack>
  )
}
