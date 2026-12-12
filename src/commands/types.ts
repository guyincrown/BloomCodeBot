import {
  InteractionContextType,
  SlashCommandBuilder,
  type ChatInputCommandInteraction,
  type Guild,
  type GuildMember,
  type RESTPostAPIChatInputApplicationCommandsJSONBody,
} from 'discord.js';
import { errorCard, respond } from '../ui';

export type Ctx = ChatInputCommandInteraction<'cached'>;

export interface Command {
  data: { name: string; toJSON(): RESTPostAPIChatInputApplicationCommandsJSONBody };
  execute(interaction: Ctx): Promise<void>;
}

/** Guild-only slash command, optionally hidden from members without `permissions`. */
export function slash(name: string, description: string, permissions?: bigint): SlashCommandBuilder {
  const builder = new SlashCommandBuilder()
    .setName(name)
    .setDescription(description)
    .setContexts(InteractionContextType.Guild);
  if (permissions !== undefined) builder.setDefaultMemberPermissions(permissions);
  return builder;
}

/** Runtime double check on top of the command's default permissions. */
export async function requirePerm(i: Ctx, permission: bigint): Promise<boolean> {
  if (i.memberPermissions.has(permission)) return true;
  await respond(i, errorCard('Missing permission', 'You do not have permission to use this command.'));
  return false;
}

export function fetchMe(guild: Guild): Promise<GuildMember> {
  return guild.members.fetchMe();
}

export function auditReason(i: Ctx, reason: string): string {
  return `${reason} (by ${i.user.username})`.slice(0, 512);
}
