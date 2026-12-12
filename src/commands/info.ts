import { ChannelType, PermissionFlagsBits } from 'discord.js';
import { FAQ, PROJECT, RULES } from '../content';
import { fetchLatestRelease, releaseCard } from '../services/releases';
import { userCases } from '../services/modlog';
import { Card, Icon, deferPublic, errorCard, linkButton, respond, sendCard, successCard, ts } from '../ui';
import { requirePerm, slash, type Command } from './types';

export const ping: Command = {
  data: slash('ping', 'Check that the bot is responding'),
  async execute(i) {
    await respond(i, new Card(Icon.ping, 'Pong', `Gateway latency is ${Math.round(i.client.ws.ping)} ms.`));
  },
};

export const about: Command = {
  data: slash('about', `What ${PROJECT.name} is`),
  async execute(i) {
    const card = new Card(Icon.about, PROJECT.name, PROJECT.tagline)
      .text(
        'Code editor with syntax highlighting and completion, projects, Git and GitHub, JavaScript and Discord.js development through Termux, and Discord Rich Presence.',
      )
      .divider()
      .fields([
        ['Platform', 'Android 8.0 and up'],
        ['Developer', PROJECT.developer],
      ])
      .buttons(linkButton('Releases', PROJECT.releasesUrl), linkButton('Source', PROJECT.repoUrl));
    await respond(i, card, false);
  },
};

export const download: Command = {
  data: slash('download', `Get the latest ${PROJECT.name} release`),
  async execute(i) {
    await deferPublic(i);
    try {
      const release = await fetchLatestRelease();
      if (!release) {
        await respond(i, new Card(Icon.download, 'No release yet', 'Nothing has been published yet. Check back soon.').buttons(linkButton('Releases', PROJECT.releasesUrl)), false);
        return;
      }
      await respond(i, releaseCard(release, `Download ${PROJECT.name} ${release.version}`, Icon.download), false);
    } catch (err) {
      console.error('Release lookup failed:', err);
      await respond(i, errorCard('Could not reach GitHub', 'Try again in a moment, or use the releases page.').buttons(linkButton('Releases', PROJECT.releasesUrl)), false);
    }
  },
};

export const faq: Command = {
  data: slash('faq', `Answers to common ${PROJECT.name} questions`).addStringOption((o) =>
    o
      .setName('topic')
      .setDescription('What you want to know')
      .setRequired(true)
      .addChoices(...Object.entries(FAQ).map(([value, entry]) => ({ name: entry.label, value }))),
  ),
  async execute(i) {
    const entry = FAQ[i.options.getString('topic', true)];
    if (!entry) {
      await respond(i, errorCard('Unknown topic', 'Pick one of the listed topics.'));
      return;
    }
    await respond(i, new Card(Icon.faq, entry.title, entry.body), false);
  },
};

function rulesCard(): Card {
  const card = new Card(Icon.rules, 'Server rules');
  card.text(RULES.map((r, n) => `**${n + 1}. ${r.title}**\n${r.body}`).join('\n\n'));
  return card.divider().note(`Invite link: ${PROJECT.inviteUrl}`);
}

export const rules: Command = {
  data: slash('rules', 'Show or post the server rules')
    .addSubcommand((s) => s.setName('show').setDescription('Show the rules to you'))
    .addSubcommand((s) =>
      s
        .setName('post')
        .setDescription('Post the rules in a channel (admins)')
        .addChannelOption((o) =>
          o.setName('channel').setDescription('Where to post (defaults to this channel)').addChannelTypes(ChannelType.GuildText, ChannelType.GuildAnnouncement),
        ),
    ),
  async execute(i) {
    if (i.options.getSubcommand() === 'show') {
      await respond(i, rulesCard());
      return;
    }
    if (!(await requirePerm(i, PermissionFlagsBits.ManageGuild))) return;
    const target = i.options.getChannel('channel') ?? i.channel;
    if (!target || !target.isSendable()) {
      await respond(i, errorCard('Cannot post there', 'Pick a text channel I can send messages in.'));
      return;
    }
    await sendCard(target, rulesCard());
    await respond(i, successCard('Rules posted', `The rules are now in ${target}.`));
  },
};

export const userinfo: Command = {
  data: slash('userinfo', 'Show details about a member', PermissionFlagsBits.ModerateMembers).addUserOption((o) =>
    o.setName('user').setDescription('Member (defaults to you)'),
  ),
  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ModerateMembers))) return;
    const user = i.options.getUser('user') ?? i.user;
    const member = i.options.getMember('user') ?? (user.id === i.user.id ? i.member : null);
    const cases = userCases(i.guild.id, user.id);

    const rows: Array<[string, string]> = [
      ['User', `${user} (${user.id})`],
      ['Account created', ts(user.createdTimestamp, 'f')],
    ];
    if (member) {
      rows.push(['Joined', member.joinedTimestamp ? ts(member.joinedTimestamp, 'f') : 'Unknown']);
      rows.push(['Highest role', `${member.roles.highest}`]);
      rows.push(['Roles', String(member.roles.cache.size - 1)]);
      if (member.isCommunicationDisabled()) rows.push(['Timed out until', ts(member.communicationDisabledUntilTimestamp, 'f')]);
    } else {
      rows.push(['In server', 'No']);
    }
    rows.push(['Moderation cases', String(cases.length)]);
    await respond(i, new Card(Icon.user, user.username, undefined, user.displayAvatarURL({ size: 128 })).fields(rows));
  },
};

export const serverinfo: Command = {
  data: slash('serverinfo', 'Show details about this server'),
  async execute(i) {
    const g = i.guild;
    const card = new Card(Icon.server, g.name, g.description ?? undefined, g.iconURL({ size: 128 }) ?? undefined).fields([
      ['Members', String(g.memberCount)],
      ['Created', ts(g.createdTimestamp, 'D')],
      ['Channels', String(g.channels.cache.filter((c) => c.type !== ChannelType.GuildCategory).size)],
      ['Roles', String(g.roles.cache.size - 1)],
      ['Boost level', String(g.premiumTier)],
    ]);
    await respond(i, card, false);
  },
};
