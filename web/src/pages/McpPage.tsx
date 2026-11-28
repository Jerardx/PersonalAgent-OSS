import { useEffect, useState, useCallback } from 'react'
import { Card, Stack, Title, Text, Group, Badge, Loader, Center, ThemeIcon, Chip, Button } from '@mantine/core'
import { IconPlug, IconRefresh } from '@tabler/icons-react'
import { api } from '../api'
import type { McpAgent } from '../types'
import { withNotify } from '../lib/notify'
import { useI18n } from '../i18n'

const fmtW = (w: number) => (w >= 1000 ? `≈${(w / 1000).toFixed(1)}k` : `≈${w}`)

export function McpPage() {
  const { t } = useI18n()
  const [data, setData] = useState<McpAgent[]>([])
  const [loading, setLoading] = useState(true)

  const reload = useCallback(async () => { setData(await api.listMcp()); setLoading(false) }, [])
  useEffect(() => { reload().catch(() => setLoading(false)) }, [reload])

  const save = (agent: string, mcps: string[]) =>
    withNotify(() => api.setMcp(agent, mcps), t('Saved')).then(reload)

  if (loading) return <Center h={240}><Loader /></Center>
  const catalog = (data[0]?.servers ?? []).filter((s) => s.known)

  return (
    <Stack gap="lg">
      <div>
        <Title order={2}>{t('MCP servers')}</Title>
        <Text c="dimmed" size="sm">
          {t('Toggle which MCP servers each bot loads. Weight ≈ tokens its tool definitions add to context. Applies after the bot restarts.')}
        </Text>
      </div>

      {catalog.length > 0 && (
        <Card withBorder padding="md" radius="md">
          <Text size="xs" fw={600} c="dimmed" mb={8}>{t('What each MCP does')}</Text>
          <Stack gap={4}>
            {catalog.map((s) => (
              <Group key={s.name} gap={8} wrap="nowrap" align="baseline">
                <Text size="xs" fw={600} ff="monospace" style={{ minWidth: 92 }}>{s.name}</Text>
                <Badge size="xs" variant="default" tt="none" color={s.weight >= 1000 ? 'orange' : 'gray'}>{fmtW(s.weight)}</Badge>
                <Text size="xs" c="dimmed">{s.desc}</Text>
              </Group>
            ))}
          </Stack>
        </Card>
      )}

      {data.length === 0 ? (
        <Card withBorder padding="xl"><Text c="dimmed" ta="center">{t('No bots yet.')}</Text></Card>
      ) : data.map((a) => {
        const known = a.servers.filter((s) => s.known)
        const custom = a.servers.filter((s) => !s.known)
        const enabled = known.filter((s) => s.enabled).map((s) => s.name)
        return (
          <Card key={a.agent} withBorder padding="lg" radius="md">
            <Group justify="space-between" mb="sm">
              <Group gap="sm">
                <ThemeIcon variant="light"><IconPlug size={18} /></ThemeIcon>
                <Text fw={650}>{a.agent}</Text>
                <Badge size="sm" variant="light" tt="none" color={a.total_weight > 4000 ? 'orange' : 'teal'}>
                  {fmtW(a.total_weight)} tok
                </Badge>
              </Group>
              <Button size="xs" variant="light" leftSection={<IconRefresh size={14} />}
                onClick={() => withNotify(() => api.restart(a.agent), t('Restart'))}>
                {t('Restart to apply')}
              </Button>
            </Group>

            <Chip.Group multiple value={enabled} onChange={(v) => save(a.agent, v)}>
              <Group gap="xs">
                {known.map((s) => (
                  <Chip key={s.name} value={s.name} size="sm" variant="outline">
                    {s.name} · {fmtW(s.weight)}
                  </Chip>
                ))}
              </Group>
            </Chip.Group>

            {custom.length > 0 && (
              <Group gap="xs" mt="sm">
                {custom.map((s) => (
                  <Badge key={s.name} variant="dot" color="grape" tt="none">{s.name}</Badge>
                ))}
              </Group>
            )}
          </Card>
        )
      })}
    </Stack>
  )
}
