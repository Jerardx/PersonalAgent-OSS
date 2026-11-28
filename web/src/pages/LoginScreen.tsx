import { useState } from 'react'
import {
  Center, Card, Stack, Title, Text, PasswordInput, Checkbox, Button, ThemeIcon, Group, Code,
} from '@mantine/core'
import { IconBolt, IconLock } from '@tabler/icons-react'
import { api, setToken } from '../api'
import { useI18n } from '../i18n'

export function LoginScreen({ passwordSet, onAuthed }: { passwordSet: boolean; onAuthed: () => void }) {
  const { t } = useI18n()
  const [pw, setPw] = useState('')
  const [remember, setRemember] = useState(true)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async () => {
    setErr('')
    setBusy(true)
    try {
      const r = await api.login(pw, remember)
      setToken(r.token, remember)
      onAuthed()
    } catch (e) {
      setErr((e as Error).message.replace(/^\d+:\s*/, ''))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Center h="100vh" p="md">
      <Card withBorder shadow="md" padding="xl" radius="md" w={380}>
        <Stack>
          <Group gap="sm">
            <ThemeIcon variant="gradient" gradient={{ from: 'indigo', to: 'cyan' }} size="lg" radius="md">
              <IconBolt size={18} />
            </ThemeIcon>
            <Title order={4}>PersonalAgent</Title>
          </Group>

          {!passwordSet ? (
            <>
              <Text size="sm" c="dimmed">{t('No admin password is set yet. Set one in the terminal, then reload:')}</Text>
              <Code block>python -m orchestrator.adminpw</Code>
              <Button variant="light" onClick={() => location.reload()}>{t('Reload')}</Button>
            </>
          ) : (
            <>
              <Text size="sm" c="dimmed">{t('Enter the admin password to continue.')}</Text>
              <PasswordInput leftSection={<IconLock size={16} />} placeholder={t('Password')} value={pw}
                data-autofocus error={err || undefined}
                onChange={(e) => setPw(e.currentTarget.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') submit() }} />
              <Checkbox label={t('Remember me for 30 days')} checked={remember}
                onChange={(e) => setRemember(e.currentTarget.checked)} />
              <Button onClick={submit} loading={busy} disabled={!pw}>{t('Log in')}</Button>
            </>
          )}
        </Stack>
      </Card>
    </Center>
  )
}
