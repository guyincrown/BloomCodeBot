import {
  ActionRowBuilder,
  ButtonBuilder,
  ButtonStyle,
  ContainerBuilder,
  MessageFlags,
  SectionBuilder,
  SeparatorBuilder,
  SeparatorSpacingSize,
  TextDisplayBuilder,
  ThumbnailBuilder,
  type ButtonInteraction,
  type ChatInputCommandInteraction,
  type MessageActionRowComponentBuilder,
  type ModalSubmitInteraction,
  type SendableChannels,
  type StringSelectMenuInteraction,
} from 'discord.js';

/**
 * One emoji per title, chosen to match what the title is about.
 * These are the only emojis the bot ever sends: body text, buttons and menus have none.
 */
 export function clip(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, Math.max(0, max - 3))}...` : text;
}

/** Discord timestamp markup. */
export function ts(ms: number, style: 'R' | 'f' | 'F' | 'd' | 'D' | 't' | 'T' = 'R'): string {
  return `<t:${Math.floor(ms / 1000)}:${style}>`;
}

/**
 * Accent color of every container: black. Pure 0x000000 can be treated as "no color" by Discord,
 * so the nearest real value is used. Change it here and every message follows.
 */
export const ACCENT = 0x010101;

/**
 * A Components v2 container with the black accent strip.
 * Layout: title line, optional description, then whatever blocks the caller adds.
 */
export class Card {
  readonly container = new ContainerBuilder().setAccentColor(ACCENT);

  constructor(icon: string, title: string, description?: string, thumbnailUrl?: string) {
    const content = `## ${icon} ${title}${description ? `\n${clip(description, 3500)}` : ''}`;
    if (thumbnailUrl) {
      this.container.addSectionComponents(
        new SectionBuilder()
          .addTextDisplayComponents(new TextDisplayBuilder().setContent(content))
          .setThumbnailAccessory(new ThumbnailBuilder().setURL(thumbnailUrl)),
      );
    } else {
      this.container.addTextDisplayComponents(new TextDisplayBuilder().setContent(content));
    }
  }

  text(content: string): this {
    this.container.addTextDisplayComponents(new TextDisplayBuilder().setContent(clip(content, 3800)));
    return this;
  }

  divider(): this {
    this.container.addSeparatorComponents(
      new SeparatorBuilder().setDivider(true).setSpacing(SeparatorSpacingSize.Small),
    );
    return this;
  }

  /** "Label: value" lines in one text block. */
  fields(rows: Array<[label: string, value: string]>): this {
    return this.text(rows.map(([label, value]) => `**${label}:** ${value}`).join('\n'));
  }

  /** Small grey text, used for footers. */
  note(content: string): this {
    return this.text(`-# ${content}`);
  }

  buttons(...buttons: ButtonBuilder[]): this {
    this.container.addActionRowComponents(
      new ActionRowBuilder<MessageActionRowComponentBuilder>().addComponents(...buttons),
    );
    return this;
  }

  row(row: ActionRowBuilder<MessageActionRowComponentBuilder>): this {
    this.container.addActionRowComponents(row);
    return this;
  }
}

export function linkButton(label: string, url: string): ButtonBuilder {
  return new ButtonBuilder().setStyle(ButtonStyle.Link).setLabel(label).setURL(url);
}

export function button(customId: string, label: string, style: ButtonStyle = ButtonStyle.Secondary): ButtonBuilder {
  return new ButtonBuilder().setCustomId(customId).setLabel(label).setStyle(style);
}

export const V2 = MessageFlags.IsComponentsV2 as MessageFlags.IsComponentsV2;

/** Message payload for plain channel sends. Components v2 messages cannot carry `content` or `embeds`. */
export function payload(card: Card) {
  return { components: [card.container], flags: V2 };
}

export async function sendCard(
  channel: SendableChannels,
  card: Card,
  allowedMentions?: { users?: string[]; roles?: string[] },
) {
  return channel.send({ ...payload(card), allowedMentions: allowedMentions ?? { parse: [] } });
}

export function errorCard(title: string, message: string): Card {
  return new Card(Icon.error, title, message);
}

export function successCard(title: string, message?: string): Card {
  return new Card(Icon.success, title, message);
}

export type Repliable =
  | ChatInputCommandInteraction
  | ButtonInteraction
  | StringSelectMenuInteraction
  | ModalSubmitInteraction;

/** Reply, edit or follow up depending on where the interaction is in its lifecycle. */
export async function respond(interaction: Repliable, card: Card, ephemeral = true): Promise<void> {
  const i = interaction as ChatInputCommandInteraction;
  if (i.deferred) {
    await i.editReply({ components: [card.container], flags: V2 });
  } else if (i.replied) {
    await i.followUp({
      components: [card.container],
      flags: ephemeral ? [V2, MessageFlags.Ephemeral] : V2,
    });
  } else {
    await i.reply({
      components: [card.container],
      flags: ephemeral ? [V2, MessageFlags.Ephemeral] : V2,
    });
  }
}

export async function deferEphemeral(interaction: Repliable): Promise<void> {
  await (interaction as ChatInputCommandInteraction).deferReply({ flags: MessageFlags.Ephemeral });
}

export async function deferPublic(interaction: Repliable): Promise<void> {
  await (interaction as ChatInputCommandInteraction).deferReply();
}
