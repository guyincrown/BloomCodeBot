import { Events, type Client } from 'discord.js';
import { handleAutomod } from '../services/automod';
import { sendLog } from '../services/modlog';
import { store } from '../store';
import { Card, Icon, clip } from '../ui';

export function register(client: Client): void {
  client.on(Events.MessageCreate, async (message) => {
    if (!message.inGuild()) return;
    try {
      await handleAutomod(message);
    } catch (err) {
      console.error('Automod failed:', err);
    }
  });

  // Only cached messages carry content, so these logs cover recent messages.
  client.on(Events.MessageDelete, async (message) => {
    if (!message.inGuild() || message.partial || message.author.bot) return;
    if (store.guild(message.guild.id).tickets[message.channelId]) return;
    const body = message.content ? clip(message.content, 1000) : 'No text content.';
    await sendLog(
      message.guild,
      new Card(Icon.log, 'Message deleted').fields([
        ['Author', `${message.author} (${message.author.id})`],
        ['Channel', `${message.channel}`],
      ]).text(body),
    );
  });

  client.on(Events.MessageUpdate, async (before, after) => {
    if (!after.inGuild() || before.partial || !after.author || after.author.bot) return;
    if (before.content === after.content) return;
    if (store.guild(after.guild.id).tickets[after.channelId]) return;
    await sendLog(
      after.guild,
      new Card(Icon.log, 'Message edited')
        .fields([
          ['Author', `${after.author} (${after.author.id})`],
          ['Channel', `${after.channel}`],
          ['Jump', after.url],
        ])
        .divider()
        .text(`**Before**\n${clip(before.content || 'No text content.', 900)}`)
        .text(`**After**\n${clip(after.content || 'No text content.', 900)}`),
    );
  });
}
