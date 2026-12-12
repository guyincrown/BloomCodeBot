import { Client, Events, GatewayIntentBits } from 'discord.js';
import { env } from './env';
import { register as registerInteractions } from './events/interactionCreate';
import { register as registerMembers } from './events/members';
import { register as registerMessages } from './events/messages';
import { startReleaseWatcher } from './services/releases';
import { store } from './store';

const client = new Client({
  intents: [
    GatewayIntentBits.Guilds,
    GatewayIntentBits.GuildMembers, // privileged: welcome, auto role, member logs
    GatewayIntentBits.GuildMessages,
    GatewayIntentBits.MessageContent, // privileged: automod and message logs
  ],
  // Nothing pings unless a command explicitly allows it.
  allowedMentions: { parse: [] },
});

registerInteractions(client);
registerMembers(client);
registerMessages(client);

client.once(Events.ClientReady, (c) => {
  console.log(`Logged in as ${c.user.tag} in ${c.guilds.cache.size} server(s).`);
  startReleaseWatcher(c);
});

client.on(Events.Error, (err) => console.error('Client error:', err));
process.on('unhandledRejection', (err) => console.error('Unhandled rejection:', err));

function shutdown(): void {
  store.flush();
  void client.destroy();
  process.exit(0);
}
process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

void client.login(env.token);
