import 'dotenv/config';

function required(name: string): string {
  const value = process.env[name]?.trim();
  if (!value) {
    console.error(`Missing ${name}. Copy .env.example to .env and fill it in.`);
    process.exit(1);
  }
  return value;
}

export const env = {
  token: required('DISCORD_TOKEN'),
  clientId: required('CLIENT_ID'),
  guildId: process.env.GUILD_ID?.trim() || undefined,
  githubRepo: process.env.GITHUB_REPO?.trim() || 'guyincrown/BloomCode',
  releasePollMinutes: Math.max(2, Number(process.env.RELEASE_POLL_MINUTES) || 10),
  dataPath: process.env.DATA_PATH?.trim() || './data/db.json',
};
