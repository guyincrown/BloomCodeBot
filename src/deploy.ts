// Registers the slash commands. Run once, and again whenever the command list changes:  npm run deploy
import { REST, Routes } from 'discord.js';
import { commandList } from './commands';
import { env } from './env';

const rest = new REST({ version: '10' }).setToken(env.token);
const body = commandList.map((c) => c.data.toJSON());
const route = env.guildId
  ? Routes.applicationGuildCommands(env.clientId, env.guildId)
  : Routes.applicationCommands(env.clientId);

rest
  .put(route, { body })
  .then((data) => {
    const where = env.guildId ? `server ${env.guildId}` : 'all servers (global commands can take a while to appear)';
    console.log(`Registered ${(data as unknown[]).length} command(s) for ${where}.`);
  })
  .catch((err) => {
    console.error(err);
    process.exit(1);
  });
