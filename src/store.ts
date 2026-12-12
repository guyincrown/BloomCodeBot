import fs from 'node:fs';
import path from 'node:path';
import { env } from './env';
import type { Database, GuildData } from './types';

function freshGuild(): GuildData {
  return {
    config: {
      features: { welcome: true, automod: true, invites: true, spam: true, words: true, releases: true },
      bannedWords: [],
    },
    cases: [],
    nextCase: 1,
    tickets: {},
    nextTicket: 1,
  };
}

/** Small JSON store. No native modules, so it installs cleanly on Termux too. */
class Store {
  private db: Database = { guilds: {} };
  private timer: NodeJS.Timeout | null = null;

  constructor(private readonly file: string) {
    this.load();
  }

  private load(): void {
    try {
      if (fs.existsSync(this.file)) {
        this.db = JSON.parse(fs.readFileSync(this.file, 'utf8')) as Database;
        this.db.guilds ??= {};
      }
    } catch (err) {
      console.error('Could not read the database file, starting empty:', err);
      try {
        fs.copyFileSync(this.file, `${this.file}.corrupt-${Date.now()}`);
      } catch {
        /* nothing else to do */
      }
    }
  }

  guild(id: string): GuildData {
    const base = freshGuild();
    const existing = this.db.guilds[id];
    if (!existing) {
      this.db.guilds[id] = base;
      return base;
    }
    // Fill anything added in newer versions of the bot.
    existing.config ??= base.config;
    existing.config.features = { ...base.config.features, ...existing.config.features };
    existing.config.bannedWords ??= [];
    existing.cases ??= [];
    existing.nextCase ??= existing.cases.length + 1;
    existing.tickets ??= {};
    existing.nextTicket ??= 1;
    return existing;
  }

  get lastReleaseTag(): string | undefined {
    return this.db.lastReleaseTag;
  }

  set lastReleaseTag(tag: string | undefined) {
    this.db.lastReleaseTag = tag;
    this.save();
  }

  guildIds(): string[] {
    return Object.keys(this.db.guilds);
  }

  /** Debounced, atomic write. */
  save(): void {
    if (this.timer) return;
    this.timer = setTimeout(() => {
      this.timer = null;
      this.flush();
    }, 500);
  }

  flush(): void {
    if (this.timer) {
      clearTimeout(this.timer);
      this.timer = null;
    }
    try {
      fs.mkdirSync(path.dirname(this.file), { recursive: true });
      const tmp = `${this.file}.tmp`;
      fs.writeFileSync(tmp, JSON.stringify(this.db, null, 2));
      fs.renameSync(tmp, this.file);
    } catch (err) {
      console.error('Could not write the database file:', err);
    }
  }
}

export const store = new Store(env.dataPath);
