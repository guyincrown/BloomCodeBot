import {
  ActionRowBuilder,
  AttachmentBuilder,
  ButtonStyle,
  ChannelType,
  ModalBuilder,
  PermissionFlagsBits,
  TextInputBuilder,
  TextInputStyle,
  type ButtonInteraction,
  type ChatInputCommandInteraction,
  type Guild,
  type Message,
  type ModalSubmitInteraction,
  type OverwriteResolvable,
  type TextChannel,
  type User,
} from 'discord.js';
import { store } from '../store';
import type { TicketData } from '../types';
import {
  Card,
  Icon,
  V2,
  button,
  clip,
  deferEphemeral,
  errorCard,
  respond,
  sendCard,
  successCard,
  ts,
} from '../ui';
import { isStaff } from '../util/perms';
import { sendLog } from './modlog';

export const TICKET_OPEN = 'ticket:open';
export const TICKET_CLOSE = 'ticket:close';
export const TICKET_CLAIM = 'ticket:claim';
export const TICKET_MODAL = 'ticket:modal';

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

const MEMBER_ALLOW = [
  PermissionFlagsBits.ViewChannel,
  PermissionFlagsBits.SendMessages,
  PermissionFlagsBits.ReadMessageHistory,
  PermissionFlagsBits.AttachFiles,
  PermissionFlagsBits.EmbedLinks,
];

export function ticketFor(guildId: string, channelId: string): TicketData | undefined {
  return store.guild(guildId).tickets[channelId];
}

export function panelCard(): Card {
  return new Card(
    Icon.ticket,
    'Support',
    'Need help with BloomCode, found a bug, or have a question for the team? Open a ticket and a private channel will be created for you and the staff.',
  ).buttons(button(TICKET_OPEN, 'Open a ticket', ButtonStyle.Primary));
}

export async function showTicketModal(i: ButtonInteraction<'cached'>): Promise<void> {
  const data = store.guild(i.guild.id);

  if (!data.config.ticketCategoryId) {
    await respond(i, errorCard('Tickets are not set up', 'A staff member needs to choose a ticket category first.'));
    return;
  }

  // One open ticket per member. Forget tickets whose channel no longer exists.
  for (const ticket of Object.values(data.tickets)) {
    if (ticket.userId !== i.user.id) continue;
    if (i.guild.channels.cache.has(ticket.channelId)) {
      await respond(i, errorCard('You already have a ticket', `Please use <#${ticket.channelId}> first.`));
      return;
    }
    delete data.tickets[ticket.channelId];
  }

  const modal = new ModalBuilder()
    .setCustomId(TICKET_MODAL)
    .setTitle('Open a ticket')
    .addComponents(
      new ActionRowBuilder<TextInputBuilder>().addComponents(
        new TextInputBuilder()
          .setCustomId('subject')
          .setLabel('Subject')
          .setStyle(TextInputStyle.Short)
          .setMaxLength(100)
          .setRequired(true),
      ),
      new ActionRowBuilder<TextInputBuilder>().addComponents(
        new TextInputBuilder()
          .setCustomId('details')
          .setLabel('What do you need help with?')
          .setStyle(TextInputStyle.Paragraph)
          .setMaxLength(1500)
          .setRequired(true),
      ),
    );
  await i.showModal(modal);
}

export async function createTicket(i: ModalSubmitInteraction<'cached'>): Promise<void> {
  await deferEphemeral(i);
  const { guild } = i;
  const data = store.guild(guild.id);
  const { config } = data;

  const category = config.ticketCategoryId ? guild.channels.cache.get(config.ticketCategoryId) : undefined;
  if (!category || category.type !== ChannelType.GuildCategory) {
    await respond(i, errorCard('Tickets are not set up', 'The ticket category no longer exists. Please tell a staff member.'));
    return;
  }

  const subject = i.fields.getTextInputValue('subject').trim();
  const details = i.fields.getTextInputValue('details').trim();
  const id = data.nextTicket++;

  const overwrites: OverwriteResolvable[] = [
    { id: guild.roles.everyone.id, deny: [PermissionFlagsBits.ViewChannel] },
    { id: i.user.id, allow: MEMBER_ALLOW },
    {
      id: guild.client.user.id,
      allow: [...MEMBER_ALLOW, PermissionFlagsBits.ManageChannels, PermissionFlagsBits.ManageMessages],
    },
  ];
  const staffRoles = [...new Set([config.supportRoleId, config.modRoleId].filter((r): r is string => Boolean(r)))];
  for (const roleId of staffRoles) {
    if (guild.roles.cache.has(roleId)) {
      overwrites.push({ id: roleId, allow: [...MEMBER_ALLOW, PermissionFlagsBits.ManageMessages] });
    }
  }

  let channel: TextChannel;
  try {
    channel = await guild.channels.create({
      name: `ticket-${String(id).padStart(4, '0')}`,
      type: ChannelType.GuildText,
      parent: category.id,
      topic: `Ticket #${id} opened by ${i.user.username}`,
      permissionOverwrites: overwrites,
      reason: `Ticket opened by ${i.user.username}`,
    });
  } catch (err) {
    console.error('Could not create the ticket channel:', err);
    await respond(i, errorCard('Could not create the ticket', 'I am missing the Manage Channels permission in the ticket category.'));
    return;
  }

  data.tickets[channel.id] = { id, channelId: channel.id, userId: i.user.id, subject, createdAt: Date.now() };
  store.save();

  const support = config.supportRoleId && guild.roles.cache.has(config.supportRoleId) ? `<@&${config.supportRoleId}>` : '';
  const card = new Card(Icon.ticket, `Ticket #${id}`, `${i.user} opened this ticket. ${support}`.trim())
    .fields([['Subject', subject]])
    .divider()
    .text(clip(details, 1500))
    .buttons(
      button(TICKET_CLAIM, 'Claim', ButtonStyle.Secondary),
      button(TICKET_CLOSE, 'Close ticket', ButtonStyle.Danger),
    );
  await sendCard(channel, card, { users: [i.user.id], roles: config.supportRoleId ? [config.supportRoleId] : [] });

  await sendLog(
    guild,
    new Card(Icon.ticket, `Ticket #${id} opened`).fields([
      ['Member', `${i.user} (${i.user.id})`],
      ['Subject', subject],
      ['Channel', `${channel}`],
    ]),
  );

  await respond(i, successCard('Ticket created', `Your ticket is ready: ${channel}`));
}

export async function claimTicket(i: ButtonInteraction<'cached'>): Promise<void> {
  const ticket = ticketFor(i.guild.id, i.channelId);
  if (!ticket) {
    await respond(i, errorCard('Not a ticket', 'This channel is not an open ticket.'));
    return;
  }
  if (!isStaff(i.member)) {
    await respond(i, errorCard('Staff only', 'Only staff can claim tickets.'));
    return;
  }
  ticket.claimedBy = i.user.id;
  store.save();
  await respond(i, new Card(Icon.ticket, 'Ticket claimed', `${i.user} will handle this ticket.`), false);
}

/** Close from a button or a command. Staff and the ticket's owner may close. */
export async function closeFromInteraction(
  i: ButtonInteraction<'cached'> | ChatInputCommandInteraction<'cached'>,
  reason: string,
): Promise<void> {
  const channel = i.channel;
  const ticket = ticketFor(i.guild.id, i.channelId);
  if (!ticket || !channel || channel.type !== ChannelType.GuildText) {
    await respond(i, errorCard('Not a ticket', 'This channel is not an open ticket.'));
    return;
  }
  if (ticket.userId !== i.user.id && !isStaff(i.member)) {
    await respond(i, errorCard('Not allowed', 'Only staff or the person who opened the ticket can close it.'));
    return;
  }
  await respond(i, new Card(Icon.ticket, 'Closing ticket', 'A transcript is being saved. This channel will be deleted in 5 seconds.'), false);
  await sleep(5_000);
  await closeTicket(i.guild, channel, ticket, i.user, reason);
}

function textOf(component: unknown): string[] {
  if (!component || typeof component !== 'object') return [];
  const node = component as { content?: unknown; components?: unknown[] };
  if (typeof node.content === 'string') return [node.content];
  return Array.isArray(node.components) ? node.components.flatMap(textOf) : [];
}

function transcriptLine(m: Message): string {
  const body = m.content || m.components.flatMap(textOf).join(' | ');
  const files = m.attachments.map((a) => a.url);
  const extra = files.length ? ` [attachments: ${files.join(', ')}]` : '';
  return `[${new Date(m.createdTimestamp).toISOString()}] ${m.author.username}: ${body}${extra}`;
}

async function buildTranscript(channel: TextChannel, ticket: TicketData): Promise<string> {
  const lines: string[] = [];
  let before: string | undefined;
  for (let page = 0; page < 10; page++) {
    const batch = await channel.messages.fetch({ limit: 100, before });
    if (batch.size === 0) break;
    const list = [...batch.values()];
    lines.push(...list.map(transcriptLine));
    before = list[list.length - 1].id;
    if (batch.size < 100) break;
  }
  lines.reverse();
  return [`Ticket #${ticket.id} - ${ticket.subject}`, `Opened: ${new Date(ticket.createdAt).toISOString()}`, '', ...lines].join('\n');
}

export async function closeTicket(
  guild: Guild,
  channel: TextChannel,
  ticket: TicketData,
  closedBy: User,
  reason: string,
): Promise<void> {
  let transcript: string | null = null;
  try {
    transcript = await buildTranscript(channel, ticket);
  } catch (err) {
    console.error('Could not build the transcript:', err);
  }

  const logCard = new Card(Icon.ticket, `Ticket #${ticket.id} closed`).fields([
    ['Opened by', `<@${ticket.userId}>`],
    ['Closed by', `${closedBy}`],
    ['Subject', ticket.subject],
    ['Reason', reason],
    ['Opened', ts(ticket.createdAt, 'f')],
  ]);
  await sendLog(guild, logCard);

  const logChannelId = store.guild(guild.id).config.logChannelId;
  const logChannel = logChannelId ? guild.channels.cache.get(logChannelId) : undefined;
  if (transcript && logChannel?.isSendable()) {
    try {
      // A file-only message is a normal message, so it needs no Components v2 flag.
      await logChannel.send({
        files: [new AttachmentBuilder(Buffer.from(transcript, 'utf8'), { name: `ticket-${ticket.id}.txt` })],
      });
    } catch (err) {
      console.error('Could not post the transcript:', err);
    }
  }

  const opener = await guild.client.users.fetch(ticket.userId).catch(() => null);
  if (opener) {
    await opener
      .send({
        components: [new Card(Icon.ticket, `Your ticket in ${guild.name} was closed`).fields([['Reason', reason]]).container],
        flags: V2,
      })
      .catch(() => undefined);
  }

  delete store.guild(guild.id).tickets[channel.id];
  store.save();
  await channel.delete(`Ticket closed by ${closedBy.username}`).catch((err) => console.error('Could not delete the ticket channel:', err));
}
