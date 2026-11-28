import { Stack, Title, Text, Card, Group, Button, ThemeIcon, List, SimpleGrid, Code } from '@mantine/core'
import {
  IconRobot, IconClock, IconBrandTelegram, IconSettings, IconBolt, IconArrowRight,
  IconPuzzle, IconLayoutKanban, IconBrandGoogle, IconActivity, IconPlugConnected, IconPlug, IconKey,
} from '@tabler/icons-react'
import { useI18n } from '../i18n'
import type { View } from '../App'

export function HelpPage({ navigate }: { navigate: (v: View) => void }) {
  const { t } = useI18n()
  const sections: { view: View; icon: typeof IconRobot; title: string; desc: string }[] = [
    {
      view: 'agents', icon: IconRobot, title: 'Agents',
      desc: 'Add Telegram bots, choose runtime (Claude Code or Codex), model and permission mode, control who can message them (allowlist + groups), assign Google/WHOOP accounts, set delegation teams, edit each bot’s CLAUDE.md persona, and watch live logs.',
    },
    {
      view: 'skills', icon: IconPuzzle, title: 'Skill packs',
      desc: 'Toggle reusable skills per bot: knowledge wiki, Telegram digest, image generation, Instagram (HikerAPI) and the WHOOP fitness skill. Enable a skill, then restart the bot to load it.',
    },
    {
      view: 'mcp', icon: IconPlug, title: 'MCP',
      desc: 'Choose which MCP servers (tool sets) each bot loads: memory, scheduler, tasks, delegate, agentadmin, userbot, google, playwright. Each adds tokens to the context — enable only what the bot needs, then restart it.',
    },
    {
      view: 'tasks', icon: IconLayoutKanban, title: 'Tasks',
      desc: 'A shared Kanban board (open / in progress / blocked / review / done) that bots and you both edit. A bot sets “review” when it finishes; you drag it to “done”.',
    },
    {
      view: 'schedules', icon: IconClock, title: 'Schedules',
      desc: 'Create recurring tasks in plain language (every day / week / month, every N minutes…). The prompt is delivered to the agent when it fires; agents can schedule themselves too.',
    },
    {
      view: 'userbot', icon: IconBrandTelegram, title: 'Userbot',
      desc: 'Connect your personal Telegram account (read-only) so authorized bots can search your contacts and read your chats when you ask. Access is granted per-bot.',
    },
    {
      view: 'google', icon: IconBrandGoogle, title: 'Google',
      desc: 'Connect Gmail + Calendar accounts and assign each to specific bots. Bots read/triage mail and manage calendar events (write toggled per account).',
    },
    {
      view: 'settings', icon: IconSettings, title: 'Settings',
      desc: 'API keys — OpenAI (memory), ElevenLabs (voice), Telegram (userbot), Google + WHOOP OAuth, HikerAPI (Instagram) — plus the WHOOP connector card and the long-term-memory toggle.',
    },
  ]
  return (
    <Stack gap="lg" maw={920}>
      <div>
        <Title order={2}>{t('Help')}</Title>
      </div>

      <Card withBorder padding="lg" radius="md">
        <Group gap="sm" mb={6}>
          <ThemeIcon variant="gradient" gradient={{ from: 'indigo', to: 'cyan' }}><IconBolt size={18} /></ThemeIcon>
          <Text fw={650}>{t('What this is')}</Text>
        </Group>
        <Text size="sm" c="dimmed">
          {t('PersonalAgent connects Telegram bots to Claude Code. Each bot is an always-on agent with memory, tools, scheduling and (optionally) read access to your Telegram account. Configure everything here.')}
        </Text>
      </Card>

      <Card withBorder padding="lg" radius="md">
        <Text fw={650} mb="sm">{t('First steps')}</Text>
        <List size="sm" spacing="xs">
          <List.Item>{t('0. Before this page: run ./scripts/setup.sh, log in to Claude Code once (run claude in a terminal), and set the admin password with ./set-admin-password.command.')}</List.Item>
          <List.Item>{t('1. In Settings, add your OpenAI key (semantic memory) and ElevenLabs key (voice messages). Both are optional — see “Where to get the keys” below.')}</List.Item>
          <List.Item>{t('2. In Telegram, create a bot with @BotFather (/newbot) and copy its token.')}</List.Item>
          <List.Item>{t('3. In Agents → Add bot, give the bot a name and paste the token — it starts itself within a few seconds.')}</List.Item>
          <List.Item>{t('4. Message the bot in Telegram, then approve the pairing in that bot’s Access tab. From now on it answers you.')}</List.Item>
          <List.Item>{t('5. In MCP, enable the tool sets the bot needs; in Skill packs, the skills. Restart the bot to apply.')}</List.Item>
          <List.Item>{t('6. (Optional) Connect your Telegram account in the Userbot tab and enable access per bot.')}</List.Item>
          <List.Item>{t('7. (Optional) Connect Google / WHOOP and assign accounts per bot — see Connectors below.')}</List.Item>
        </List>
      </Card>

      <Card withBorder padding="lg" radius="md">
        <Group gap="sm" mb={6}>
          <ThemeIcon variant="light" color="orange"><IconKey size={18} /></ThemeIcon>
          <Text fw={650}>{t('Where to get the keys (Settings)')}</Text>
        </Group>
        <Text size="sm" c="dimmed" mb="sm">
          {t('Everything is optional: a bot works without any key. Each key unlocks one feature. Keys are stored only on this Mac.')}
        </Text>
        <List size="sm" spacing="xs">
          <List.Item><b>OpenAI API key</b>{t(' — platform.openai.com → API keys. Semantic (vector) memory. Without it memory still works with plain full-text search.')}</List.Item>
          <List.Item><b>ElevenLabs API key</b>{t(' — elevenlabs.io → Developers → API keys. Transcribes voice messages so the bot understands them.')}</List.Item>
          <List.Item><b>Telegram api_id / api_hash / phone</b>{t(' — my.telegram.org → API development tools (create an app). Needed only for the Userbot: then log in on the Userbot page with the code Telegram sends you.')}</List.Item>
          <List.Item><b>Google OAuth client id / secret</b>{t(' — console.cloud.google.com: create a project, enable Gmail API + Google Calendar API, set up the OAuth consent screen (add yourself as a test user), then Credentials → OAuth client ID → type “Web application”. Register the redirect URI shown on the Google page.')}</List.Item>
          <List.Item><b>WHOOP OAuth client id / secret</b>{t(' — developer.whoop.com → create an app with the read scopes; register the redirect URI shown on the Settings → WHOOP card.')}</List.Item>
          <List.Item><b>HikerAPI key</b>{t(' — hikerapi.com → Dashboard → API Keys (paid). Used by the Instagram skill.')}</List.Item>
          <List.Item><b>{t('Image generation')}</b>{t(' — no key: the codex-gpt-image skill uses your ChatGPT login via the Codex CLI (run codex login once on this Mac).')}</List.Item>
        </List>
        <Text size="xs" c="dimmed" mt="sm">
          {t('After saving a key, restart the bots that use it. The bot token itself is set per bot in Agents, not here.')}
        </Text>
      </Card>

      <Card withBorder padding="lg" radius="md">
        <Group gap="sm" mb={6}>
          <ThemeIcon variant="light" color="grape"><IconPlugConnected size={18} /></ThemeIcon>
          <Text fw={650}>{t('Connectors: Google & WHOOP')}</Text>
        </Group>
        <Text size="sm" c="dimmed" mb="sm">
          {t('Two ways to connect a service account, both read-gated per bot:')}
        </Text>
        <List size="sm" spacing="xs" mb="sm">
          <List.Item>
            <b>{t('Operator connect')}</b>{t(' — you connect on this Mac: Google on the Google page, WHOOP on the Settings → WHOOP card. Then assign the account to bots in Agents → Config.')}
          </List.Item>
          <List.Item>
            <b>{t('Self-connect from chat')}</b>{t(' — a user connects their OWN account by talking to their bot ("connect my whoop / google"); the account binds to that bot only. Good for a second person (e.g. a partner) with their own band/inbox.')}
          </List.Item>
        </List>
        <Text size="sm" fw={500} mb={4}>{t('To enable self-connect:')}</Text>
        <List size="sm" spacing="xs" type="ordered">
          <List.Item>{t('Register an OAuth app (developer.whoop.com for WHOOP, Google Cloud for Google), paste the client id/secret in Settings.')}</List.Item>
          <List.Item>{t('Run a public tunnel so the OAuth callback is reachable from a phone:')} <Code>./tunnel.command</Code> {t('(ngrok static domain).')}</List.Item>
          <List.Item>{t('Set the OAuth redirect base (Settings) to your tunnel URL and register .../oauth/{whoop,google}/callback in the OAuth app.')}</List.Item>
          <List.Item>{t('Turn on “Allow connecting accounts from chat” for the bot (Agents → Config).')}</List.Item>
        </List>
        <Text size="xs" c="dimmed" mt="sm">
          {t('Access changes are operator-only — a bot can never add itself to an allowlist or grant itself an account from chat.')}
        </Text>
      </Card>

      <Card withBorder padding="lg" radius="md">
        <Group gap="sm" mb={6}>
          <ThemeIcon variant="light" color="teal"><IconActivity size={18} /></ThemeIcon>
          <Text fw={650}>{t('Reliability')}</Text>
        </Group>
        <Text size="sm" c="dimmed">
          {t('Bots run always-on under supervision. They auto-recover from brief internet drops (a connectivity watchdog reconnects within ~30–45s) and are auto-restarted if a bot crashes or goes silent. Closing this dashboard does not stop the bots.')}
        </Text>
      </Card>

      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        {sections.map((s) => (
          <Card key={s.view} withBorder padding="lg" radius="md">
            <Group gap="sm" mb="xs">
              <ThemeIcon variant="light" size="lg"><s.icon size={20} /></ThemeIcon>
              <Text fw={650}>{t(s.title)}</Text>
            </Group>
            <Text size="sm" c="dimmed" mb="md">{t(s.desc)}</Text>
            <Button variant="light" rightSection={<IconArrowRight size={16} />} onClick={() => navigate(s.view)}>
              {t('Go to')} · {t(s.title)}
            </Button>
          </Card>
        ))}
      </SimpleGrid>
    </Stack>
  )
}
