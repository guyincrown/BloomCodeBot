import { PermissionFlagsBits, type GuildMember, type SlashCommandStringOption, type SlashCommandUserOption } from 'discord.js';
import {
  caseCard,
  createCase,
  dmCard,
  escalateAfterWarn,
  notifyUser,
  sendLog,
} from '../services/modlog';
import { deferEphemeral, errorCard, respond, successCard } from '../ui';
import { MAX_TIMEOUT_MS, formatDuration, parseDuration } from '../util/duration';
import { hierarchyError } from '../util/perms';
import { auditReason, fetchMe, requirePerm, slash, type Command, type Ctx } from './types';

const NO_REASON = 'No reason provided';

/** Resolves the `user` option to a member the caller is allowed to act on. */
async function targetMember(i: Ctx): Promise<GuildMember | null> {
  const member = i.options.getMember('user');
  if (!member) {
    await respond(i, errorCard('Member not found', 'That user is not in this server.'));
    return null;
  }
  const problem = hierarchyError(i.member, member, await fetchMe(i.guild));
  if (problem) {
    await respond(i, errorCard('Not allowed', problem));
    return null;
  }
  return member;
}

const userOption = (description: string) => (o: SlashCommandUserOption) =>
  o.setName('user').setDescription(description).setRequired(true);

const reasonOption = (required = false) => (o: SlashCommandStringOption) =>
  o.setName('reason').setDescription('Reason shown in the log and to the member').setMaxLength(500).setRequired(required);

export const warn: Command = {
  data: slash('warn', 'Warn a member', PermissionFlagsBits.ModerateMembers)
    .addUserOption(userOption('Member to warn'))
    .addStringOption(reasonOption(true)),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ModerateMembers))) return;
    const member = await targetMember(i);
    if (!member) return;
    const reason = i.options.getString('reason', true);

    const entry = createCase(i.guild.id, { type: 'warn', userId: member.id, moderatorId: i.user.id, reason });
    const dmed = await notifyUser(member.user, dmCard(i.guild, entry));
    await sendLog(i.guild, caseCard(entry));
    const escalated = await escalateAfterWarn(i.guild, member);

    const note = [
      `Case #${entry.id} was recorded for ${member}.`,
      dmed ? '' : 'Their DMs are closed, so they were not notified.',
      escalated ? `They reached the warning limit and were timed out for ${formatDuration(escalated.durationMs ?? 0)}.` : '',
    ]
      .filter(Boolean)
      .join(' ');
    await respond(i, successCard('Member warned', note));
  },
};

export const timeout: Command = {
  data: slash('timeout', 'Time a member out', PermissionFlagsBits.ModerateMembers)
    .addUserOption(userOption('Member to time out'))
    .addStringOption((o) =>
      o.setName('duration').setDescription('For example 10m, 2h, 1d (max 28d)').setRequired(true).setMaxLength(20),
    )
    .addStringOption(reasonOption()),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ModerateMembers))) return;
    const member = await targetMember(i);
    if (!member) return;

    const durationMs = parseDuration(i.options.getString('duration', true));
    if (!durationMs || durationMs > MAX_TIMEOUT_MS) {
      await respond(i, errorCard('Invalid duration', 'Use something like `10m`, `2h` or `1d`, up to 28 days.'));
      return;
    }
    if (!member.moderatable) {
      await respond(i, errorCard('Cannot time out', 'I am not able to time out that member.'));
      return;
    }
    const reason = i.options.getString('reason') ?? NO_REASON;

    await member.timeout(durationMs, auditReason(i, reason));
    const entry = createCase(i.guild.id, { type: 'timeout', userId: member.id, moderatorId: i.user.id, reason, durationMs });
    await notifyUser(member.user, dmCard(i.guild, entry));
    await sendLog(i.guild, caseCard(entry));
    await respond(i, successCard('Member timed out', `${member} is timed out for ${formatDuration(durationMs)}. Case #${entry.id}.`));
  },
};

export const untimeout: Command = {
  data: slash('untimeout', 'Remove a timeout', PermissionFlagsBits.ModerateMembers)
    .addUserOption(userOption('Member to release'))
    .addStringOption(reasonOption()),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ModerateMembers))) return;
    const member = await targetMember(i);
    if (!member) return;
    if (!member.isCommunicationDisabled()) {
      await respond(i, errorCard('Not timed out', 'That member does not have an active timeout.'));
      return;
    }
    const reason = i.options.getString('reason') ?? NO_REASON;
    await member.timeout(null, auditReason(i, reason));
    const entry = createCase(i.guild.id, { type: 'untimeout', userId: member.id, moderatorId: i.user.id, reason });
    await sendLog(i.guild, caseCard(entry));
    await respond(i, successCard('Timeout removed', `${member} can talk again. Case #${entry.id}.`));
  },
};

export const kick: Command = {
  data: slash('kick', 'Kick a member', PermissionFlagsBits.KickMembers)
    .addUserOption(userOption('Member to kick'))
    .addStringOption(reasonOption()),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.KickMembers))) return;
    const member = await targetMember(i);
    if (!member) return;
    if (!member.kickable) {
      await respond(i, errorCard('Cannot kick', 'I am not able to kick that member.'));
      return;
    }
    await deferEphemeral(i);
    const reason = i.options.getString('reason') ?? NO_REASON;

    const entry = createCase(i.guild.id, { type: 'kick', userId: member.id, moderatorId: i.user.id, reason });
    await notifyUser(member.user, dmCard(i.guild, entry)); // must happen before they leave
    await member.kick(auditReason(i, reason));
    await sendLog(i.guild, caseCard(entry));
    await respond(i, successCard('Member kicked', `${member.user.username} was kicked. Case #${entry.id}.`));
  },
};

export const ban: Command = {
  data: slash('ban', 'Ban a member or a user ID', PermissionFlagsBits.BanMembers)
    .addUserOption(userOption('User to ban'))
    .addStringOption(reasonOption())
    .addIntegerOption((o) =>
      o
        .setName('delete_days')
        .setDescription('Delete their messages from the last N days (0 to 7)')
        .setMinValue(0)
        .setMaxValue(7),
    ),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.BanMembers))) return;
    const user = i.options.getUser('user', true);
    const member = i.options.getMember('user');
    const me = await fetchMe(i.guild);

    if (member) {
      const problem = hierarchyError(i.member, member, me);
      if (problem) {
        await respond(i, errorCard('Not allowed', problem));
        return;
      }
      if (!member.bannable) {
        await respond(i, errorCard('Cannot ban', 'I am not able to ban that member.'));
        return;
      }
    } else if (user.id === i.user.id || user.id === me.id) {
      await respond(i, errorCard('Not allowed', 'You cannot use this on that user.'));
      return;
    }

    await deferEphemeral(i);
    const reason = i.options.getString('reason') ?? NO_REASON;
    const days = i.options.getInteger('delete_days') ?? 0;

    const entry = createCase(i.guild.id, { type: 'ban', userId: user.id, moderatorId: i.user.id, reason });
    if (member) await notifyUser(user, dmCard(i.guild, entry)); // before they lose access
    await i.guild.members.ban(user, { reason: auditReason(i, reason), deleteMessageSeconds: days * 86_400 });
    await sendLog(i.guild, caseCard(entry));
    await respond(i, successCard('User banned', `${user.username} was banned. Case #${entry.id}.`));
  },
};

export const unban: Command = {
  data: slash('unban', 'Unban a user by ID', PermissionFlagsBits.BanMembers)
    .addStringOption((o) => o.setName('user_id').setDescription('ID of the banned user').setRequired(true).setMaxLength(25))
    .addStringOption(reasonOption()),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.BanMembers))) return;
    const id = i.options.getString('user_id', true).trim();
    if (!/^\d{15,25}$/.test(id)) {
      await respond(i, errorCard('Invalid ID', 'Give the numeric user ID of the banned user.'));
      return;
    }
    const reason = i.options.getString('reason') ?? NO_REASON;
    try {
      await i.guild.members.unban(id, auditReason(i, reason));
    } catch {
      await respond(i, errorCard('Not banned', 'That user is not on the ban list.'));
      return;
    }
    const entry = createCase(i.guild.id, { type: 'unban', userId: id, moderatorId: i.user.id, reason });
    await sendLog(i.guild, caseCard(entry));
    await respond(i, successCard('User unbanned', `<@${id}> can join again. Case #${entry.id}.`));
  },
};
