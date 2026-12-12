import { PermissionFlagsBits, type GuildMember } from 'discord.js';
import { store } from '../store';

/** Staff = can manage messages / moderate members, or holds the configured mod role. */
export function isStaff(member: GuildMember): boolean {
  if (
    member.permissions.has(PermissionFlagsBits.Administrator) ||
    member.permissions.has(PermissionFlagsBits.ManageMessages) ||
    member.permissions.has(PermissionFlagsBits.ModerateMembers)
  ) {
    return true;
  }
  const { modRoleId } = store.guild(member.guild.id).config;
  return Boolean(modRoleId && member.roles.cache.has(modRoleId));
}

/** Returns a human readable reason when `actor` may not act on `target`, otherwise null. */
export function hierarchyError(actor: GuildMember, target: GuildMember, me: GuildMember): string | null {
  if (target.id === actor.id) return 'You cannot use this on yourself.';
  if (target.id === me.id) return 'I cannot use this on myself.';
  if (target.id === target.guild.ownerId) return 'The server owner cannot be targeted.';
  const actorIsOwner = actor.id === actor.guild.ownerId;
  if (!actorIsOwner && actor.roles.highest.position <= target.roles.highest.position) {
    return 'That member has a role equal to or higher than yours.';
  }
  if (me.roles.highest.position <= target.roles.highest.position) {
    return 'That member has a role equal to or higher than mine. Move my role higher in the role list.';
  }
  return null;
}
