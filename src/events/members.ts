import { Events, type Client } from 'discord.js';
import { PROJECT } from '../content';
import { sendLog } from '../services/modlog';
import { store } from '../store';
import { Card, Icon, linkButton, sendCard, ts } from '../ui';

export function register(client: Client): void {
  client.on(Events.GuildMemberAdd, async (member) => {
    const { config } = store.guild(member.guild.id);

    if (config.autoRoleId && !member.user.bot) {
      await member.roles.add(config.autoRoleId, 'Auto role').catch((err) => console.error('Auto role failed:', err));
    }

    if (config.features.welcome && config.welcomeChannelId) {
      const channel = member.guild.channels.cache.get(config.welcomeChannelId);
      if (channel?.isSendable()) {
        const card = new Card(
          Icon.welcome,
          `Welcome to ${member.guild.name}`,
          `${member} just joined. You are member number ${member.guild.memberCount}.`,
          member.user.displayAvatarURL({ size: 128 }),
        )
          .text(`Read the rules, ask questions in support, and grab the latest ${PROJECT.name} build below.`)
          .buttons(linkButton('Latest release', PROJECT.releasesUrl));
        await sendCard(channel, card, { users: [member.id] }).catch((err) => console.error('Welcome failed:', err));
      }
    }

    await sendLog(
      member.guild,
      new Card(Icon.welcome, 'Member joined').fields([
        ['Member', `${member} (${member.id})`],
        ['Account created', ts(member.user.createdTimestamp, 'R')],
      ]),
    );
  });

  client.on(Events.GuildMemberRemove, async (member) => {
    const rows: Array<[string, string]> = [['Member', `${member.user.username} (${member.id})`]];
    if (member.joinedTimestamp) rows.push(['Joined', ts(member.joinedTimestamp, 'R')]);
    await sendLog(member.guild, new Card(Icon.goodbye, 'Member left').fields(rows));
  });
}
