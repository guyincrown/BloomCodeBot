import { PermissionFlagsBits } from 'discord.js';
import { CASE_META, activeWarnings, userCases } from '../services/modlog';
import { store } from '../store';
import { Card, Icon, clip, respond, successCard, ts } from '../ui';
import { slash, requirePerm, type Command } from './types';
import type { ModCase } from '../types';

function line(c: ModCase): string {
  const meta = CASE_META[c.type];
  const state = c.active && c.type === 'warn' ? '' : c.type === 'warn' ? ' (cleared)' : '';
  return `**#${c.id}** ${meta.label}${state} ${ts(c.createdAt)} by <@${c.moderatorId}>\n${clip(c.reason, 150)}`;
}

function listCard(icon: string, title: string, userId: string, cases: ModCase[]): Card {
  const card = new Card(icon, title, `<@${userId}>`);
  if (cases.length === 0) return card.divider().text('Nothing on record.');
  const shown = cases.slice(-8).reverse();
  card.divider().text(shown.map(line).join('\n\n'));
  if (cases.length > shown.length) card.note(`Showing the latest ${shown.length} of ${cases.length}.`);
  return card;
}

export const warnings: Command = {
  data: slash('warnings', "Show a member's active warnings", PermissionFlagsBits.ModerateMembers).addUserOption((o) =>
    o.setName('user').setDescription('Member to look up').setRequired(true),
  ),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ModerateMembers))) return;
    const user = i.options.getUser('user', true);
    await respond(i, listCard(Icon.warn, 'Active warnings', user.id, activeWarnings(i.guild.id, user.id)));
  },
};

export const history: Command = {
  data: slash('history', "Show a member's full moderation history", PermissionFlagsBits.ModerateMembers).addUserOption((o) =>
    o.setName('user').setDescription('Member to look up').setRequired(true),
  ),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ModerateMembers))) return;
    const user = i.options.getUser('user', true);
    await respond(i, listCard(Icon.history, 'Moderation history', user.id, userCases(i.guild.id, user.id)));
  },
};

export const clearwarnings: Command = {
  data: slash('clearwarnings', "Clear a member's active warnings", PermissionFlagsBits.ModerateMembers).addUserOption((o) =>
    o.setName('user').setDescription('Member to clear').setRequired(true),
  ),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ModerateMembers))) return;
    const user = i.options.getUser('user', true);
    const active = activeWarnings(i.guild.id, user.id);
    for (const c of active) c.active = false;
    store.save();
    await respond(i, successCard('Warnings cleared', `${active.length} active warning(s) were cleared for ${user}. They stay in the history.`));
  },
};
