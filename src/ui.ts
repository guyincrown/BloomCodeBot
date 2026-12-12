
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

/** Clip text to a maximum length. */
export function clip(text: string, max: number): string {
  return text.length > max
    ? `${text.slice(0, Math.max(0, max - 3))}...`
    : text;
}

/** Discord timestamp markup. */
export function ts(
  ms: number,
  style: 'R' | 'f' | 'F' | 'd' | 'D' | 't' | 'T' = 'R',
): string {
  return `<t:${Math.floor(ms / 1000)}:${style}>`;
}

/** Accent color of every container. */
export const ACCENT = 0x010101;

/** Components V2 message flag. */
export const V2 = MessageFlags.IsComponentsV2;

/** Components V2 card builder. */
export class Card {
  readonly container = new ContainerBuilder().setAccentColor(ACCENT);

  constructor(
    icon: string,
    title: string,
    description?: string,
    thumbnailUrl?: string,
  ) {
    const content = clip(
      `## ${icon} ${title}${description ? `\n${description}` : ''}`,
      4000,
    );

    if (thumbnailUrl) {
      this.container.addSectionComponents(
        new SectionBuilder()
          .addTextDisplayComponents(
            new TextDisplayBuilder().setContent(content),
          )
          .setThumbnailAccessory(
            new ThumbnailBuilder().setURL(thumbnailUrl),
          ),
      );
    } else {
      this.container.addTextDisplayComponents(
        new TextDisplayBuilder().setContent(content),
      );
    }
  }

  text(content: string): this {
    this.container.addTextDisplayComponents(
      new TextDisplayBuilder().setContent(clip(content, 4000)),
    );
    return this;
  }

  divider(): this {
    this.container.addSeparatorComponents(
      new SeparatorBuilder()
        .setDivider(true)
        .setSpacing(SeparatorSpacingSize.Small),
    );
    return this;
  }

  fields(rows: Array<[label: string, value: string]>): this {
    return this.text(
      rows
        .map(([label, value]) => `**${label}:** ${value}`)
        .join('\n'),
    );
  }

  note(content: string): this {
    return this.text(`-# ${content}`);
  }

  buttons(...buttons: ButtonBuilder[]): this {
    this.container.addActionRowComponents(
      new ActionRowBuilder<MessageActionRowComponentBuilder>()
        .addComponents(...buttons),
    );
    return this;
  }

  row(row: ActionRowBuilder<MessageActionRowComponentBuilder>): this {
    this.container.addActionRowComponents(row);
    return this;
  }
}

/** Link button. */
export function linkButton(label: string, url: string): ButtonBuilder {
  return new ButtonBuilder()
    .setStyle(ButtonStyle.Link)
    .setLabel(label)
    .setURL(url);
}

/** Interactive button. */
export function button(
  customId: string,
  label: string,
  style: ButtonStyle = ButtonStyle.Secondary,
): ButtonBuilder {
  return new ButtonBuilder()
    .setCustomId(customId)
    .setLabel(label)
    .setStyle(style);
}

/** Components V2 payload. */
export function payload(card: Card) {
  return {
    components: [card.container],
    flags: V2,
  };
}

/** Send a card to a channel. */
export async function sendCard(
  channel: SendableChannels,
  card: Card,
  allowedMentions?: {
    users?: string[];
    roles?: string[];
    parse?: ('users' | 'roles' | 'everyone')[];
  },
) {
  return channel.send({
    ...payload(card),
    allowedMentions: allowedMentions ?? { parse: [] },
  });
}

/** Error card. */
export function errorCard(title: string, message: string): Card {
  return new Card('❌', title, message);
}

/** Success card. */
export function successCard(title: string, message?: string): Card {
  return new Card('✅', title, message);
}

/** Supported interactions. */
export type Repliable =
  | ChatInputCommandInteraction
  | ButtonInteraction
  | StringSelectMenuInteraction
  | ModalSubmitInteraction;

/** Reply, edit or follow up according to interaction state. */
export async function respond(
  interaction: Repliable,
  card: Card,
  ephemeral = true,
): Promise<void> {
  if (interaction.deferred) {
    await interaction.editReply({
      components: [card.container],
    });
  } else if (interaction.replied) {
    await interaction.followUp({
      components: [card.container],
      flags: ephemeral
        ? V2 | MessageFlags.Ephemeral
        : V2,
    });
  } else {
    await interaction.reply({
      components: [card.container],
      flags: ephemeral
        ? V2 | MessageFlags.Ephemeral
        : V2,
    });
  }
}

/** Defer an ephemeral Components V2 response. */
export async function deferEphemeral(
  interaction: Repliable,
): Promise<void> {
  await interaction.deferReply({
    flags: V2 | MessageFlags.Ephemeral,
  });
}

/** Defer a public Components V2 response. */
export async function deferPublic(
  interaction: Repliable,
): Promise<void> {
  await interaction.deferReply({
    flags: V2,
  });
}
