import { ChannelType, PermissionFlagsBits } from 'discord.js';
import { store } from '../store';
import { Card, Icon, clip, errorCard, respond, sendCard, successCard } from '../ui';
import { requirePerm, slash, type Command } from './types';

export const announce: Command = {
  data: slash('announce', 'Post an announcement', PermissionFlagsBits.ManageGuild)
    .addStringOption((o) => o.setName('title').setDescription('Headline').setRequired(true).setMaxLength(100))
    .addStringOption((o) =>
      o.setName('message').setDescription('Body. Write \\n for a new line.').setRequired(true).setMaxLength(1800),
    )
    .addChannelOption((o) =>
      o
        .setName('channel')
        .setDescription('Where to post (defaults to the announcement channel)')
        .addChannelTypes(ChannelType.GuildText, ChannelType.GuildAnnouncement),
    )
    .addRoleOption((o) => o.setName('ping').setDescription('Role to mention')),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ManageGuild))) return;

    const configured = store.guild(i.guild.id).config.announceChannelId;
    const target = i.options.getChannel('channel') ?? (configured ? i.guild.channels.cache.get(configured) : null);
    if (!target || !target.isSendable()) {
      await respond(i, errorCard('No channel', 'Choose a channel, or set a default with `/config channel`.'));
      return;
    }

    const role = i.options.getRole('ping');
    const body = i.options.getString('message', true).replace(/\\n/g, '\n');
    const card = new Card(Icon.announce, clip(i.options.getString('title', true), 100));
    if (role) card.text(`${role}`);
    card.text(body).divider().note(`Posted by ${i.user.username}`);

    await sendCard(target, card, role ? { roles: [role.id] } : undefined);
    await respond(i, successCard('Announcement posted', `It is now live in ${target}.`));
  },
};
