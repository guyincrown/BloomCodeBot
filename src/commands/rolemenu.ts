import {
  ActionRowBuilder,
  ChannelType,
  PermissionFlagsBits,
  StringSelectMenuBuilder,
  type MessageActionRowComponentBuilder,
  type Role,
  type StringSelectMenuInteraction,
} from 'discord.js';
import { Card, Icon, errorCard, respond, sendCard, successCard } from '../ui';
import { requirePerm, slash, type Command } from './types';

export const ROLE_MENU_ID = 'rolemenu';

/** Roles that grant moderation power are never allowed in a self-assign menu. */
const DANGEROUS =
  PermissionFlagsBits.Administrator |
  PermissionFlagsBits.ManageGuild |
  PermissionFlagsBits.ManageRoles |
  PermissionFlagsBits.ManageChannels |
  PermissionFlagsBits.KickMembers |
  PermissionFlagsBits.BanMembers |
  PermissionFlagsBits.ModerateMembers |
  PermissionFlagsBits.ManageMessages |
  PermissionFlagsBits.MentionEveryone;

export const rolemenu: Command = {
  data: slash('rolemenu', 'Post a self-assign role menu', PermissionFlagsBits.ManageRoles)
    .addStringOption((o) => o.setName('title').setDescription('Menu title').setRequired(true).setMaxLength(100))
    .addRoleOption((o) => o.setName('role1').setDescription('Role').setRequired(true))
    .addStringOption((o) => o.setName('description').setDescription('Text under the title').setMaxLength(500))
    .addRoleOption((o) => o.setName('role2').setDescription('Role'))
    .addRoleOption((o) => o.setName('role3').setDescription('Role'))
    .addRoleOption((o) => o.setName('role4').setDescription('Role'))
    .addRoleOption((o) => o.setName('role5').setDescription('Role'))
    .addChannelOption((o) =>
      o.setName('channel').setDescription('Where to post (defaults to this channel)').addChannelTypes(ChannelType.GuildText, ChannelType.GuildAnnouncement),
    ),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ManageRoles))) return;
    const me = await i.guild.members.fetchMe();

    const roles = [1, 2, 3, 4, 5]
      .map((n) => i.options.getRole(`role${n}`))
      .filter((r): r is NonNullable<typeof r> => r !== null)
      .map((r) => i.guild.roles.cache.get(r.id))
      .filter((r): r is Role => r !== undefined);
    const unique = [...new Map(roles.map((r) => [r.id, r])).values()];

    for (const role of unique) {
      if (role.id === i.guild.id || role.managed) {
        await respond(i, errorCard('Invalid role', `${role} cannot be used in a menu.`));
        return;
      }
      if (role.position >= me.roles.highest.position) {
        await respond(i, errorCard('Role too high', `${role} is above my highest role, so I could not assign it.`));
        return;
      }
      if (role.permissions.has(DANGEROUS)) {
        await respond(i, errorCard('Role too powerful', `${role} has moderation or admin permissions and cannot be self-assigned.`));
        return;
      }
    }

    const target = i.options.getChannel('channel') ?? i.channel;
    if (!target || !target.isSendable()) {
      await respond(i, errorCard('Cannot post there', 'Pick a text channel I can send messages in.'));
      return;
    }

    const menu = new StringSelectMenuBuilder()
      .setCustomId(ROLE_MENU_ID)
      .setPlaceholder('Choose your roles')
      .setMinValues(0)
      .setMaxValues(unique.length)
      .addOptions(unique.map((r) => ({ label: r.name.slice(0, 100), value: r.id })));

    const card = new Card(
      Icon.roles,
      i.options.getString('title', true),
      i.options.getString('description') ?? 'Pick the roles you want. Deselect a role to remove it.',
    ).row(new ActionRowBuilder<MessageActionRowComponentBuilder>().addComponents(menu));

    await sendCard(target, card);
    await respond(i, successCard('Role menu posted', `The menu is now in ${target}.`));
  },
};

/** Select menu handler: the chosen values become the member's roles from that menu. */
export async function handleRoleMenu(i: StringSelectMenuInteraction<'cached'>): Promise<void> {
  const offered = i.component.options.map((o) => o.value);
  const chosen = new Set(i.values);
  const toAdd = offered.filter((id) => chosen.has(id) && !i.member.roles.cache.has(id));
  const toRemove = offered.filter((id) => !chosen.has(id) && i.member.roles.cache.has(id));

  try {
    if (toAdd.length) await i.member.roles.add(toAdd, 'Role menu');
    if (toRemove.length) await i.member.roles.remove(toRemove, 'Role menu');
  } catch (err) {
    console.error('Role menu failed:', err);
    await respond(i, errorCard('Could not update roles', 'I am missing permission or one of the roles was moved above mine.'));
    return;
  }

  const card = new Card(Icon.roles, 'Roles updated');
  const rows: Array<[string, string]> = [];
  if (toAdd.length) rows.push(['Added', toAdd.map((id) => `<@&${id}>`).join(' ')]);
  if (toRemove.length) rows.push(['Removed', toRemove.map((id) => `<@&${id}>`).join(' ')]);
  if (rows.length) card.fields(rows);
  else card.text('Nothing changed.');
  await respond(i, card);
}
