import { ChannelType, PermissionFlagsBits } from 'discord.js';
import { store } from '../store';
import type { Features, GuildConfig } from '../types';
import { Card, Icon, respond, successCard } from '../ui';
import { requirePerm, slash, type Command } from './types';

const CHANNEL_KEYS = {
  logs: ['logChannelId', 'Log channel'],
  welcome: ['welcomeChannelId', 'Welcome channel'],
  announcements: ['announceChannelId', 'Announcement channel'],
  releases: ['releaseChannelId', 'Release channel'],
} as const satisfies Record<string, readonly [keyof GuildConfig, string]>;

const ROLE_KEYS = {
  mod: ['modRoleId', 'Moderator role'],
  support: ['supportRoleId', 'Support role'],
  autorole: ['autoRoleId', 'Auto role'],
} as const satisfies Record<string, readonly [keyof GuildConfig, string]>;

const FEATURE_LABELS: Record<keyof Features, string> = {
  welcome: 'Welcome messages',
  automod: 'Automod (master switch)',
  invites: 'Invite link filter',
  spam: 'Spam filter',
  words: 'Word filter',
  releases: 'Release announcements',
};

export const config: Command = {
  data: slash('config', 'Configure the bot for this server', PermissionFlagsBits.ManageGuild)
    .addSubcommand((s) => s.setName('view').setDescription('Show the current settings'))
    .addSubcommand((s) =>
      s
        .setName('channel')
        .setDescription('Choose a channel for a feature')
        .addStringOption((o) =>
          o
            .setName('type')
            .setDescription('What the channel is for')
            .setRequired(true)
            .addChoices(
              { name: 'Logs (moderation, tickets, member activity)', value: 'logs' },
              { name: 'Welcome messages', value: 'welcome' },
              { name: 'Default announcements', value: 'announcements' },
              { name: 'App release announcements', value: 'releases' },
            ),
        )
        .addChannelOption((o) =>
          o
            .setName('channel')
            .setDescription('The channel')
            .setRequired(true)
            .addChannelTypes(ChannelType.GuildText, ChannelType.GuildAnnouncement),
        ),
    )
    .addSubcommand((s) =>
      s
        .setName('role')
        .setDescription('Choose a role for a feature')
        .addStringOption((o) =>
          o
            .setName('type')
            .setDescription('What the role is for')
            .setRequired(true)
            .addChoices(
              { name: 'Moderators (exempt from automod, see tickets)', value: 'mod' },
              { name: 'Support team (see and answer tickets)', value: 'support' },
              { name: 'Given to every new member', value: 'autorole' },
            ),
        )
        .addRoleOption((o) => o.setName('role').setDescription('The role').setRequired(true)),
    )
    .addSubcommand((s) =>
      s
        .setName('tickets')
        .setDescription('Choose the category where ticket channels are created')
        .addChannelOption((o) =>
          o.setName('category').setDescription('A category').setRequired(true).addChannelTypes(ChannelType.GuildCategory),
        ),
    )
    .addSubcommand((s) =>
      s
        .setName('feature')
        .setDescription('Turn a feature on or off')
        .addStringOption((o) =>
          o
            .setName('name')
            .setDescription('Feature')
            .setRequired(true)
            .addChoices(...(Object.entries(FEATURE_LABELS).map(([value, name]) => ({ name, value })))),
        )
        .addBooleanOption((o) => o.setName('enabled').setDescription('On or off').setRequired(true)),
    )
    .addSubcommand((s) =>
      s
        .setName('clear')
        .setDescription('Unset a channel or role setting')
        .addStringOption((o) =>
          o
            .setName('setting')
            .setDescription('Setting to unset')
            .setRequired(true)
            .addChoices(
              ...Object.entries(CHANNEL_KEYS).map(([value, [, name]]) => ({ name, value })),
              ...Object.entries(ROLE_KEYS).map(([value, [, name]]) => ({ name, value })),
              { name: 'Ticket category', value: 'tickets' },
            ),
        ),
    ),

  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ManageGuild))) return;
    const cfg = store.guild(i.guild.id).config;
    const sub = i.options.getSubcommand();

    if (sub === 'view') {
      const ch = (id?: string) => (id ? `<#${id}>` : 'Not set');
      const ro = (id?: string) => (id ? `<@&${id}>` : 'Not set');
      const on = (v: boolean) => (v ? 'On' : 'Off');
      const card = new Card(Icon.config, 'Server settings')
        .fields([
          ['Log channel', ch(cfg.logChannelId)],
          ['Welcome channel', ch(cfg.welcomeChannelId)],
          ['Announcement channel', ch(cfg.announceChannelId)],
          ['Release channel', ch(cfg.releaseChannelId)],
          ['Ticket category', ch(cfg.ticketCategoryId)],
        ])
        .divider()
        .fields([
          ['Moderator role', ro(cfg.modRoleId)],
          ['Support role', ro(cfg.supportRoleId)],
          ['Auto role', ro(cfg.autoRoleId)],
        ])
        .divider()
        .fields(
          (Object.keys(FEATURE_LABELS) as Array<keyof Features>).map((k) => [FEATURE_LABELS[k], on(cfg.features[k])]),
        )
        .note(`${cfg.bannedWords.length} word(s) in the word filter.`);
      await respond(i, card);
      return;
    }

    if (sub === 'channel') {
      const [key, label] = CHANNEL_KEYS[i.options.getString('type', true) as keyof typeof CHANNEL_KEYS];
      const channel = i.options.getChannel('channel', true);
      cfg[key] = channel.id as never;
      store.save();
      await respond(i, successCard('Setting saved', `${label} is now ${channel}.`));
      return;
    }

    if (sub === 'role') {
      const [key, label] = ROLE_KEYS[i.options.getString('type', true) as keyof typeof ROLE_KEYS];
      const role = i.options.getRole('role', true);
      if (key === 'autoRoleId') {
        const me = await i.guild.members.fetchMe();
        if (role.managed || role.id === i.guild.id || role.position >= me.roles.highest.position) {
          await respond(i, new Card(Icon.error, 'Cannot use that role', 'I can only hand out roles that sit below my own role and are not managed by an integration.'));
          return;
        }
      }
      cfg[key] = role.id as never;
      store.save();
      await respond(i, successCard('Setting saved', `${label} is now ${role}.`));
      return;
    }

    if (sub === 'tickets') {
      const category = i.options.getChannel('category', true);
      cfg.ticketCategoryId = category.id;
      store.save();
      await respond(i, successCard('Setting saved', `Tickets will be created in ${category}.`));
      return;
    }

    if (sub === 'feature') {
      const name = i.options.getString('name', true) as keyof Features;
      const enabled = i.options.getBoolean('enabled', true);
      cfg.features[name] = enabled;
      store.save();
      await respond(i, successCard('Setting saved', `${FEATURE_LABELS[name]} is now ${enabled ? 'on' : 'off'}.`));
      return;
    }

    const setting = i.options.getString('setting', true);
    if (setting === 'tickets') cfg.ticketCategoryId = undefined;
    else if (setting in CHANNEL_KEYS) cfg[CHANNEL_KEYS[setting as keyof typeof CHANNEL_KEYS][0]] = undefined;
    else cfg[ROLE_KEYS[setting as keyof typeof ROLE_KEYS][0]] = undefined;
    store.save();
    await respond(i, successCard('Setting cleared', 'That setting is now unset.'));
  },
};
