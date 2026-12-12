export type CaseType = 'warn' | 'timeout' | 'untimeout' | 'kick' | 'ban' | 'unban';

export interface ModCase {
  id: number;
  type: CaseType;
  userId: string;
  moderatorId: string;
  reason: string;
  createdAt: number;
  durationMs?: number;
  /** Warnings stay active until cleared; bans and timeouts until lifted. */
  active: boolean;
}

export interface Features {
  welcome: boolean;
  automod: boolean;
  invites: boolean;
  spam: boolean;
  words: boolean;
  releases: boolean;
}

export interface GuildConfig {
  logChannelId?: string;
  welcomeChannelId?: string;
  announceChannelId?: string;
  releaseChannelId?: string;
  ticketCategoryId?: string;
  modRoleId?: string;
  supportRoleId?: string;
  autoRoleId?: string;
  features: Features;
  bannedWords: string[];
}

export interface TicketData {
  id: number;
  channelId: string;
  userId: string;
  subject: string;
  createdAt: number;
  claimedBy?: string;
}

export interface GuildData {
  config: GuildConfig;
  cases: ModCase[];
  nextCase: number;
  tickets: Record<string, TicketData>;
  nextTicket: number;
}

export interface Database {
  guilds: Record<string, GuildData>;
  lastReleaseTag?: string;
}
