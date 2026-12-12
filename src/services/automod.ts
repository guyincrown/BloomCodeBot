import { PermissionFlagsBits, type GuildMember, type Message } from 'discord.js';
import { PROJECT } from '../content';
import { store } from '../store';
import { Card, Icon, sendCard } from '../ui';
import { MAX_TIMEOUT_MS } from '../util/duration';
import { caseCard, createCase, dmCard, escalateAfterWarn, notifyUser, sendLog } from './modlog';

const INVITE_RE = /(?:discord\.gg|discord(?:app)?\.com\/invite)\/([a-z0-9-]+)/gi;
const SPAM_WINDOW_MS = 8_000;
const SPAM_LIMIT = 6;
const SPAM_TIMEOUT_MS = 5 * 60_000;
const MENTION_LIMIT = 5;

const recent = new Map<string, number[]>();

function exempt(member: GuildMember): boolean {
  const config = store.guild(member.guild.id).config;
  return (
    member.permissions.has(PermissionFlagsBits.Administrator) ||
    member.permissions.has(PermissionFlagsBits.ManageMessages) ||
    Boolean(config.modRoleId && member.roles.cache.has(config.modRoleId))
  );
}

function escapeRegex(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function matchesWord(content: string, words: string[]): string | null {
  for (const word of words) {
    const re = new RegExp(`(^|[^\\p{L}\\p{N}])${escapeRegex(word)}($|[^\\p{L}\\p{N}])`, 'iu');
    if (re.test(content)) return word;
  }
  return null;
}

function foreignInvite(content: string, vanity: string | null): boolean {
  for (const match of content.matchAll(INVITE_RE)) {
    const code = match[1].toLowerCase();
    if (code === PROJECT.inviteCode.toLowerCase()) continue;
    if (vanity && code === vanity.toLowerCase()) continue;
    return true;
  }
  return false;
}

async function removeMessage(message: Message): Promise<void> {
  try {
    await message.delete();
  } catch {
    /* already gone or missing permission */
  }
}

async function notice(message: Message<true>, text: string): Promise<void> {
  if (!message.channel.isSendable()) return;
  try {
    const sent = await sendCard(message.channel, new Card(Icon.automod, 'Message removed', text), {
      users: [message.author.id],
    });
    setTimeout(() => sent.delete().catch(() => undefined), 8_000).unref();
  } catch {
    /* ignore */
  }
}

/** Removes the message and records a warning, which feeds the automatic timeout ladder. */
async function warnFor(message: Message<true>, member: GuildMember, reason: string): Promise<void> {
  await removeMessage(message);
  const entry = createCase(message.guild.id, {
    type: 'warn',
    userId: member.id,
    moderatorId: message.client.user.id,
    reason: `Automod: ${reason}`,
  });
  await notice(message, `${member}, ${reason.toLowerCase()}. This counts as a warning.`);
  await notifyUser(member.user, dmCard(message.guild, entry));
  await sendLog(message.guild, caseCard(entry));
  await escalateAfterWarn(message.guild, member);
}

export async function handleAutomod(message: Message<true>): Promise<void> {
  if (message.author.bot || message.webhookId || !message.member) return;
  const { config } = store.guild(message.guild.id);
  if (!config.features.automod) return;
  const member = message.member;
  if (exempt(member)) return;

  const content = message.content;

  if (config.features.spam) {
    const key = `${message.guild.id}:${message.author.id}`;
    const now = Date.now();
    const list = (recent.get(key) ?? []).filter((t) => now - t < SPAM_WINDOW_MS);
    list.push(now);
    recent.set(key, list);
    if (list.length >= SPAM_LIMIT) {
      recent.delete(key);
      await removeMessage(message);
      if (member.moderatable) {
        const reason = 'Automod: sending messages too fast';
        try {
          await member.timeout(Math.min(SPAM_TIMEOUT_MS, MAX_TIMEOUT_MS), reason);
          const entry = createCase(message.guild.id, {
            type: 'timeout',
            userId: member.id,
            moderatorId: message.client.user.id,
            reason,
            durationMs: SPAM_TIMEOUT_MS,
          });
          await notifyUser(member.user, dmCard(message.guild, entry));
          await sendLog(message.guild, caseCard(entry));
        } catch (err) {
          console.error('Spam timeout failed:', err);
        }
      }
      await notice(message, `${member}, slow down.`);
      return;
    }
  }

  if (config.features.invites && foreignInvite(content, message.guild.vanityURLCode)) {
    await warnFor(message, member, 'Invite links to other servers are not allowed');
    return;
  }

  if (message.mentions.users.size + message.mentions.roles.size >= MENTION_LIMIT) {
    await warnFor(message, member, 'Too many mentions in one message');
    return;
  }

  if (config.features.words && config.bannedWords.length > 0 && matchesWord(content, config.bannedWords)) {
    await warnFor(message, member, 'That language is not allowed here');
  }
}
