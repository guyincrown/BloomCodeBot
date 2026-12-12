import type { Guild, GuildMember, User } from 'discord.js';
import { store } from '../store';
import type { CaseType, ModCase } from '../types';
import { Card, Icon, payload, sendCard, ts } from '../ui';
import { formatDuration } from '../util/duration';

export const CASE_META: Record<CaseType, { label: string; icon: string }> = {
  warn: { label: 'Warning', icon: Icon.warn },
  timeout: { label: 'Timeout', icon: Icon.timeout },
  untimeout: { label: 'Timeout removed', icon: Icon.unlock },
  kick: { label: 'Kick', icon: Icon.kick },
  ban: { label: 'Ban', icon: Icon.ban },
  unban: { label: 'Unban', icon: Icon.unban },
};

/** Warnings that trigger an automatic timeout. */
const ESCALATION = [
  { at: 3, ms: 60 * 60 * 1000 },
  { at: 5, ms: 24 * 60 * 60 * 1000 },
];

export function createCase(
  guildId: string,
  input: { type: CaseType; userId: string; moderatorId: string; reason: string; durationMs?: number },
): ModCase {
  const data = store.guild(guildId);
  const entry: ModCase = {
    id: data.nextCase++,
    type: input.type,
    userId: input.userId,
    moderatorId: input.moderatorId,
    reason: input.reason,
    createdAt: Date.now(),
    durationMs: input.durationMs,
    active: input.type === 'warn' || input.type === 'timeout' || input.type === 'ban',
  };
  // Lifting an action closes the matching earlier cases.
  if (input.type === 'unban') deactivate(guildId, input.userId, 'ban');
  if (input.type === 'untimeout') deactivate(guildId, input.userId, 'timeout');
  data.cases.push(entry);
  store.save();
  return entry;
}

function deactivate(guildId: string, userId: string, type: CaseType): void {
  for (const c of store.guild(guildId).cases) {
    if (c.userId === userId && c.type === type) c.active = false;
  }
}

export function activeWarnings(guildId: string, userId: string): ModCase[] {
  return store.guild(guildId).cases.filter((c) => c.userId === userId && c.type === 'warn' && c.active);
}

export function userCases(guildId: string, userId: string): ModCase[] {
  return store.guild(guildId).cases.filter((c) => c.userId === userId);
}

export function caseCard(c: ModCase): Card {
  const meta = CASE_META[c.type];
  const card = new Card(meta.icon, `${meta.label} - Case #${c.id}`);
  const rows: Array<[string, string]> = [
    ['User', `<@${c.userId}> (${c.userId})`],
    ['Moderator', `<@${c.moderatorId}>`],
  ];
  if (c.durationMs) rows.push(['Duration', formatDuration(c.durationMs)]);
  rows.push(['Reason', c.reason], ['Date', ts(c.createdAt, 'f')]);
  return card.fields(rows);
}

/** The card a member receives in their DMs. */
export function dmCard(guild: Guild, c: Pick<ModCase, 'type' | 'reason' | 'durationMs'>): Card {
  const meta = CASE_META[c.type];
  const card = new Card(meta.icon, `${meta.label} in ${guild.name}`);
  const rows: Array<[string, string]> = [];
  if (c.durationMs) rows.push(['Duration', formatDuration(c.durationMs)]);
  rows.push(['Reason', c.reason]);
  return card.fields(rows);
}

export async function notifyUser(user: User, card: Card): Promise<boolean> {
  try {
    await user.send(payload(card));
    return true;
  } catch {
    return false; // DMs closed
  }
}

export async function sendLog(guild: Guild, card: Card): Promise<void> {
  const id = store.guild(guild.id).config.logChannelId;
  if (!id) return;
  const channel = guild.channels.cache.get(id);
  if (!channel || !channel.isSendable()) return;
  try {
    await sendCard(channel, card);
  } catch (err) {
    console.error('Could not write to the log channel:', err);
  }
}

/** Called after a warning is stored. Applies the automatic timeout ladder. */
export async function escalateAfterWarn(guild: Guild, member: GuildMember): Promise<ModCase | null> {
  const count = activeWarnings(guild.id, member.id).length;
  const step = ESCALATION.find((s) => s.at === count);
  if (!step || !member.moderatable) return null;
  const reason = `Automatic timeout after ${count} active warnings`;
  try {
    await member.timeout(step.ms, reason);
  } catch (err) {
    console.error('Automatic timeout failed:', err);
    return null;
  }
  const entry = createCase(guild.id, {
    type: 'timeout',
    userId: member.id,
    moderatorId: guild.client.user.id,
    reason,
    durationMs: step.ms,
  });
  await notifyUser(member.user, dmCard(guild, entry));
  await sendLog(guild, caseCard(entry));
  return entry;
}
