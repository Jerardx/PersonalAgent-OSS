import { useEffect, useState, useCallback } from 'react'
import { Card, Stack, Title, Text, Group, Badge, MultiSelect, Loader, Center, ThemeIcon } from '@mantine/core'
import { IconPuzzle } from '@tabler/icons-react'
import { api } from '../api'
import type { SkillInfo, AgentView } from '../types'
import { withNotify } from '../lib/notify'
import { useI18n } from '../i18n'

export function SkillsPage() {
  const { t } = useI18n()
  const [skills, setSkills] = useState<SkillInfo[]>([])
  const [agents, setAgents] = useState<AgentView[]>([])
  const [loading, setLoading] = useState(true)

  const reload = useCallback(async () => {
    const [s, a] = await Promise.all([api.listSkills(), api.listAgents()])
    setSkills(s)
    setAgents(a)
    setLoading(false)
  }, [])
  useEffect(() => { reload().catch(() => setLoading(false)) }, [reload])

  // set the full list of bots that have a given skill — update only the bots that changed
  const setSkillBots = (skill: SkillInfo, bots: string[]) => {
    const next = new Set(bots)
    const prev = new Set(skill.agents)
    const changed = [...new Set([...skill.agents, ...bots])].filter((b) => prev.has(b) !== next.has(b))
    return withNotify(() => Promise.all(changed.map((name) => {
      const ag = agents.find((a) => a.config.name === name)
      if (!ag) return Promise.resolve(undefined)
      const cur = (ag.config.enabled_skills || '').split(',').map((x) => x.trim()).filter(Boolean)
      const upd = next.has(name) ? [...new Set([...cur, skill.name])] : cur.filter((x) => x !== skill.name)
      return api.updateAgent(name, { enabled_skills: upd.join(',') })
    })), t('Saved')).then(reload)
  }

  if (loading) return <Center h={240}><Loader /></Center>
  return (
    <Stack gap="lg">
      <div>
        <Title order={2}>{t('Skill packs')}</Title>
        <Text c="dimmed" size="sm">
          {t('Reusable skills under skills/. Add the bots that should have each skill (applies after the bot restarts).')}
        </Text>
      </div>

      {skills.length === 0 ? (
        <Card withBorder padding="xl"><Text c="dimmed" ta="center">{t('No skills found in skills/.')}</Text></Card>
      ) : skills.map((s) => (
        <Card key={s.name} withBorder padding="lg" radius="md">
          <Group gap="sm" mb={4}>
            <ThemeIcon variant="light"><IconPuzzle size={18} /></ThemeIcon>
            <Text fw={650} ff="monospace">{s.name}</Text>
            {s.default_on && <Badge size="sm" variant="light" color="teal">{t('Default')}</Badge>}
            <Badge size="sm" variant="default" tt="none">{t('{n} bots', { n: s.agents.length })}</Badge>
          </Group>
          {s.description && <Text size="sm" c="dimmed" mb="sm">{s.description}</Text>}
          <MultiSelect
            label={t('Enabled for bots')}
            placeholder={agents.length ? t('click to pick a bot…') : t('No bots yet.')}
            data={agents.map((a) => a.config.name)}
            value={s.agents}
            onChange={(v) => setSkillBots(s, v)}
            clearable searchable
            comboboxProps={{ withinPortal: true }}
            nothingFoundMessage={t('No bots yet.')} />
        </Card>
      ))}
    </Stack>
  )
}
