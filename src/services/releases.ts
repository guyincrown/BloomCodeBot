import type { Client } from 'discord.js';
import { PROJECT } from '../content';
import { env } from '../env';
import { store } from '../store';
import { Card, Icon, clip, linkButton, sendCard } from '../ui';

export interface ReleaseInfo {
  tag: string;
  version: string;
  name: string;
  notes: string;
  pageUrl: string;
  apkUrl: string | null;
  apkSize: number;
  publishedAt: number | null;
}

const API = `https://api.github.com/repos/${env.githubRepo}/releases/latest`;
const DOWNLOAD_PREFIX = `https://github.com/${env.githubRepo}/releases/download/`;

let cache: { at: number; value: ReleaseInfo | null } | null = null;

/** Mirrors the app's own update check: skip drafts and prereleases, only trust APKs from this repo. */
export async function fetchLatestRelease(force = false): Promise<ReleaseInfo | null> {
  if (!force && cache && Date.now() - cache.at < 5 * 60_000) return cache.value;

  const res = await fetch(API, {
    headers: { Accept: 'application/vnd.github+json', 'User-Agent': 'BloomCode-Discord-Bot' },
    signal: AbortSignal.timeout(10_000),
  });
  if (res.status === 404) {
    cache = { at: Date.now(), value: null };
    return null;
  }
  if (!res.ok) throw new Error(`GitHub returned HTTP ${res.status}`);

  const json = (await res.json()) as {
    draft?: boolean;
    prerelease?: boolean;
    tag_name?: string;
    name?: string;
    body?: string;
    html_url?: string;
    published_at?: string;
    assets?: Array<{ name?: string; browser_download_url?: string; size?: number }>;
  };

  if (json.draft || json.prerelease || !json.tag_name) {
    cache = { at: Date.now(), value: null };
    return null;
  }

  const apk = json.assets?.find(
    (a) => a.name?.toLowerCase().endsWith('.apk') && a.browser_download_url?.startsWith(DOWNLOAD_PREFIX),
  );
  const value: ReleaseInfo = {
    tag: json.tag_name,
    version: json.tag_name.replace(/^v/i, ''),
    name: json.name?.trim() || json.tag_name,
    notes: (json.body ?? '').trim(),
    pageUrl: json.html_url ?? PROJECT.releasesUrl,
    apkUrl: apk?.browser_download_url ?? null,
    apkSize: apk?.size ?? 0,
    publishedAt: json.published_at ? Date.parse(json.published_at) : null,
  };
  cache = { at: Date.now(), value };
  return value;
}

export function formatSize(bytes: number): string {
  if (bytes <= 0) return 'unknown';
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function releaseCard(release: ReleaseInfo, title: string, icon: string): Card {
  const card = new Card(icon, title);
  card.fields([
    ['Version', release.version],
    ['Size', formatSize(release.apkSize)],
  ]);
  if (release.notes) {
    card.divider().text(clip(release.notes, 1500));
  }
  const buttons = [linkButton('Release page', release.pageUrl)];
  if (release.apkUrl) buttons.unshift(linkButton('Download APK', release.apkUrl));
  return card.buttons(...buttons);
}

async function check(client: Client): Promise<void> {
  const release = await fetchLatestRelease(true);
  if (!release) return;

  const last = store.lastReleaseTag;
  if (last === undefined) {
    // First run: remember the current release without announcing it.
    store.lastReleaseTag = release.tag;
    return;
  }
  if (last === release.tag) return;

  for (const [guildId, guild] of client.guilds.cache) {
    const config = store.guild(guildId).config;
    if (!config.features.releases || !config.releaseChannelId) continue;
    const channel = guild.channels.cache.get(config.releaseChannelId);
    if (!channel || !channel.isSendable()) continue;
    try {
      await sendCard(channel, releaseCard(release, `${PROJECT.name} ${release.version} is out`, Icon.release));
    } catch (err) {
      console.error(`Could not announce the release in ${guild.name}:`, err);
    }
  }
  store.lastReleaseTag = release.tag;
}

export function startReleaseWatcher(client: Client): void {
  const run = () => check(client).catch((err) => console.error('Release check failed:', err));
  void run();
  setInterval(run, env.releasePollMinutes * 60_000).unref();
}
