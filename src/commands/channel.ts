import { ChannelType, PermissionFlagsBits, type Collection, type Message } from 'discord.js';
import { Card, Icon, deferEphemeral, errorCard, respond, successCard } from '../ui';
import { store } from '../store';
import { slash, requirePerm, type Command } from './types';

export const purge: Command = {
  data: slash('purge', 'Delete recent messages in this channel', PermissionFlagsBits.ManageMessages)
    .addIntegerOption((o) =>
      o.setName('amount').setDescription('How many messages to delete (1 to 100)').setMinValue(1).setMaxValue(100).setRequired(true),
    )
    .addUserOption((o) => o.setName('user').setDescription('Only delete messages from this member')),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ManageMessages))) return;
    const channel = i.channel;
    if (!channel || !('bulkDelete' in channel)) {
      await respond(i, errorCard('Cannot purge here', 'This channel does not support bulk deletion.'));
      return;
    }
    await deferEphemeral(i);
    const amount = i.options.getInteger('amount', true);
    const user = i.options.getUser('user');

    let deleted: Collection<string, Message | unknown>;
    if (user) {
      const recent = await channel.messages.fetch({ limit: 100 });
      const mine = [...recent.values()].filter((m) => m.author.id === user.id).slice(0, amount);
      deleted = await channel.bulkDelete(mine, true);
    } else {
      deleted = await channel.bulkDelete(amount, true);
    }
    await respond(i, successCard('Messages deleted', `${deleted.size} message(s) removed. Messages older than 14 days cannot be bulk deleted.`));
  },
};

export const slowmode: Command = {
  data: slash('slowmode', 'Set the slowmode of this channel', PermissionFlagsBits.ManageChannels).addIntegerOption((o) =>
    o.setName('seconds').setDescription('0 turns it off, maximum 21600').setMinValue(0).setMaxValue(21_600).setRequired(true),
  ),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ManageChannels))) return;
    const channel = i.channel;
    if (!channel || !('setRateLimitPerUser' in channel)) {
      await respond(i, errorCard('Cannot set slowmode', 'This channel does not support slowmode.'));
      return;
    }
    const seconds = i.options.getInteger('seconds', true);
    await channel.setRateLimitPerUser(seconds, `Slowmode set by ${i.user.username}`);
    await respond(
      i,
      new Card(Icon.slowmode, seconds === 0 ? 'Slowmode off' : 'Slowmode on', seconds === 0 ? `Slowmode was removed from ${channel}.` : `Members can send one message every ${seconds} second(s) in ${channel}.`),
      false,
    );
  },
};

async function setLocked(i: Parameters<Command['execute']>[0], locked: boolean): Promise<void> {
  if (!(await requirePerm(i, PermissionFlagsBits.ManageChannels))) return;
  const channel = i.channel;
  if (!channel || channel.type !== ChannelType.GuildText) {
    await respond(i, errorCard('Cannot do that here', 'Only regular text channels can be locked.'));
    return;
  }
  const reason = `${locked ? 'Locked' : 'Unlocked'} by ${i.user.username}`;
  await channel.permissionOverwrites.edit(i.guild.roles.everyone, { SendMessages: locked ? false : null }, { reason });

  // Keep staff able to talk while the channel is locked.
  const modRoleId = store.guild(i.guild.id).config.modRoleId;
  if (modRoleId && i.guild.roles.cache.has(modRoleId)) {
    await channel.permissionOverwrites.edit(modRoleId, { SendMessages: locked ? true : null }, { reason });
  }

  await respond(
    i,
    locked
      ? new Card(Icon.lock, 'Channel locked', `${channel} is locked. Only staff can send messages.`)
      : new Card(Icon.unlock, 'Channel unlocked', `${channel} is open again.`),
    false,
  );
}

export const lock: Command = {
  data: slash('lock', 'Stop members from sending messages in this channel', PermissionFlagsBits.ManageChannels),
  execute: (i) => setLocked(i, true),
};

export const unlock: Command = {
  data: slash('unlock', 'Let members send messages in this channel again', PermissionFlagsBits.ManageChannels),
  execute: (i) => setLocked(i, false),
};
