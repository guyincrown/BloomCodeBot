import { ChannelType, PermissionFlagsBits } from 'discord.js';
import { closeFromInteraction, panelCard, ticketFor } from '../services/tickets';
import { errorCard, respond, sendCard, successCard } from '../ui';
import { isStaff } from '../util/perms';
import { requirePerm, slash, type Command } from './types';

export const ticket: Command = {
  data: slash('ticket', 'Support ticket tools')
    .addSubcommand((s) =>
      s
        .setName('panel')
        .setDescription('Post the "Open a ticket" panel (admins)')
        .addChannelOption((o) =>
          o
            .setName('channel')
            .setDescription('Where to post it (defaults to this channel)')
            .addChannelTypes(ChannelType.GuildText, ChannelType.GuildAnnouncement),
        ),
    )
    .addSubcommand((s) =>
      s
        .setName('close')
        .setDescription('Close this ticket')
        .addStringOption((o) => o.setName('reason').setDescription('Why it is being closed').setMaxLength(200)),
    )
    .addSubcommand((s) =>
      s
        .setName('add')
        .setDescription('Add a member to this ticket')
        .addUserOption((o) => o.setName('user').setDescription('Member to add').setRequired(true)),
    )
    .addSubcommand((s) =>
      s
        .setName('remove')
        .setDescription('Remove a member from this ticket')
        .addUserOption((o) => o.setName('user').setDescription('Member to remove').setRequired(true)),
    ),

  async execute(i) {
    const sub = i.options.getSubcommand();

    if (sub === 'panel') {
      if (!(await requirePerm(i, PermissionFlagsBits.ManageGuild))) return;
      const target = i.options.getChannel('channel') ?? i.channel;
      if (!target || !target.isSendable()) {
        await respond(i, errorCard('Cannot post there', 'Pick a text channel I can send messages in.'));
        return;
      }
      await sendCard(target, panelCard());
      await respond(i, successCard('Panel posted', `The ticket panel is now in ${target}.`));
      return;
    }

    const data = ticketFor(i.guild.id, i.channelId);
    if (!data || !i.channel || i.channel.type !== ChannelType.GuildText) {
      await respond(i, errorCard('Not a ticket', 'Use this command inside an open ticket channel.'));
      return;
    }

    if (sub === 'close') {
      await closeFromInteraction(i, i.options.getString('reason') ?? 'No reason provided');
      return;
    }

    if (!isStaff(i.member)) {
      await respond(i, errorCard('Staff only', 'Only staff can change who is in a ticket.'));
      return;
    }
    const user = i.options.getUser('user', true);
    if (sub === 'add') {
      await i.channel.permissionOverwrites.edit(user, {
        ViewChannel: true,
        SendMessages: true,
        ReadMessageHistory: true,
        AttachFiles: true,
      });
      await respond(i, successCard('Member added', `${user} can now see this ticket.`), false);
    } else {
      if (user.id === data.userId) {
        await respond(i, errorCard('Cannot remove', 'The ticket owner cannot be removed. Close the ticket instead.'));
        return;
      }
      await i.channel.permissionOverwrites.delete(user);
      await respond(i, successCard('Member removed', `${user} can no longer see this ticket.`), false);
    }
  },
};
