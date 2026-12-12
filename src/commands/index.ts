import { Collection } from 'discord.js';
import { announce } from './announce';
import { automod } from './automod';
import { clearwarnings, history, warnings } from './cases';
import { lock, purge, slowmode, unlock } from './channel';
import { config } from './config';
import { about, download, faq, ping, rules, serverinfo, userinfo } from './info';
import { ban, kick, timeout, unban, untimeout, warn } from './moderation';
import { rolemenu } from './rolemenu';
import { ticket } from './ticket';
import type { Command } from './types';

export const commandList: Command[] = [
  // Moderation
  warn, timeout, untimeout, kick, ban, unban, warnings, history, clearwarnings, purge, slowmode, lock, unlock, userinfo,
  // Community
  announce, rolemenu, ticket, automod, config,
  // Information
  about, download, faq, rules, serverinfo, ping,
];

export const commands = new Collection<string, Command>(commandList.map((c) => [c.data.name, c]));
