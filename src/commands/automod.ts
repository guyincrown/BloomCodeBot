import { PermissionFlagsBits } from 'discord.js';
import { store } from '../store';
import { Card, Icon, respond, successCard, errorCard } from '../ui';
import { requirePerm, slash, type Command } from './types';

export const automod: Command = {
  data: slash('automod', 'Manage the word filter', PermissionFlagsBits.ManageMessages)
    .addSubcommand((s) =>
      s
        .setName('add')
        .setDescription('Add a word or phrase to the filter')
        .addStringOption((o) => o.setName('word').setDescription('Word or phrase').setRequired(true).setMaxLength(50)),
    )
    .addSubcommand((s) =>
      s
        .setName('remove')
        .setDescription('Remove a word or phrase from the filter')
        .addStringOption((o) => o.setName('word').setDescription('Word or phrase').setRequired(true).setMaxLength(50)),
    )
    .addSubcommand((s) => s.setName('list').setDescription('Show the filtered words')),

  async execute(i) {
    if (!(await requirePerm(i, PermissionFlagsBits.ManageMessages))) return;
    const config = store.guild(i.guild.id).config;
    const sub = i.options.getSubcommand();

    if (sub === 'list') {
      const card = new Card(Icon.automod, 'Word filter');
      card.text(config.bannedWords.length ? config.bannedWords.map((w) => `||${w}||`).join('  ') : 'The filter is empty.');
      await respond(i, card);
      return;
    }

    const word = i.options.getString('word', true).trim().toLowerCase();
    if (!word) {
      await respond(i, errorCard('Empty word', 'Give a word or phrase.'));
      return;
    }

    if (sub === 'add') {
      if (config.bannedWords.includes(word)) {
        await respond(i, errorCard('Already filtered', 'That word is already in the filter.'));
        return;
      }
      config.bannedWords.push(word);
      store.save();
      await respond(i, successCard('Word added', `The filter now has ${config.bannedWords.length} entr${config.bannedWords.length === 1 ? 'y' : 'ies'}.`));
      return;
    }

    const index = config.bannedWords.indexOf(word);
    if (index === -1) {
      await respond(i, errorCard('Not found', 'That word is not in the filter.'));
      return;
    }
    config.bannedWords.splice(index, 1);
    store.save();
    await respond(i, successCard('Word removed', `The filter now has ${config.bannedWords.length} entr${config.bannedWords.length === 1 ? 'y' : 'ies'}.`));
  },
};
