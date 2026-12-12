import { Events, type Client, type Interaction } from 'discord.js';
import { commands } from '../commands';
import { ROLE_MENU_ID, handleRoleMenu } from '../commands/rolemenu';
import {
  TICKET_CLAIM,
  TICKET_CLOSE,
  TICKET_MODAL,
  TICKET_OPEN,
  claimTicket,
  closeFromInteraction,
  createTicket,
  showTicketModal,
} from '../services/tickets';
import { errorCard, respond } from '../ui';

async function route(interaction: Interaction): Promise<void> {
  if (!interaction.inCachedGuild()) return;

  if (interaction.isChatInputCommand()) {
    const command = commands.get(interaction.commandName);
    if (command) await command.execute(interaction);
    return;
  }

  if (interaction.isButton()) {
    if (interaction.customId === TICKET_OPEN) await showTicketModal(interaction);
    else if (interaction.customId === TICKET_CLAIM) await claimTicket(interaction);
    else if (interaction.customId === TICKET_CLOSE) await closeFromInteraction(interaction, 'Closed with the button');
    return;
  }

  if (interaction.isModalSubmit() && interaction.customId === TICKET_MODAL) {
    await createTicket(interaction);
    return;
  }

  if (interaction.isStringSelectMenu() && interaction.customId === ROLE_MENU_ID) {
    await handleRoleMenu(interaction);
  }
}

export function register(client: Client): void {
  client.on(Events.InteractionCreate, async (interaction) => {
    try {
      await route(interaction);
    } catch (err) {
      console.error('Interaction failed:', err);
      if (interaction.isRepliable()) {
        try {
          await respond(interaction as never, errorCard('Something went wrong', 'That did not work. Please try again in a moment.'));
        } catch {
          /* the interaction may have expired */
        }
      }
    }
  });
}
