import { env } from './env';

export const PROJECT = {
  name: 'BloomCode',
  tagline: 'A modern Android mobile IDE designed for coding on the go.',
  repo: env.githubRepo,
  repoUrl: `https://github.com/${env.githubRepo}`,
  releasesUrl: `https://github.com/${env.githubRepo}/releases`,
  inviteUrl: 'https://discord.gg/a5MYaZCCdk',
  inviteCode: 'a5MYaZCCdk',
  developer: 'guyincrown',
} as const;

export const RULES: Array<{ title: string; body: string }> = [
  { title: 'Be respectful', body: 'Treat everyone with respect. No harassment, hate speech or personal attacks.' },
  { title: 'Keep it on topic', body: 'Use the channel that fits your message. Questions about the app go to support.' },
  { title: 'No spam or self-promotion', body: 'No repeated messages, mass mentions or unsolicited advertising, including invite links to other servers.' },
  { title: 'Protect your secrets', body: 'Never post bot tokens, API keys or passwords. Staff will never ask you for them. If you leaked one, reset it right away.' },
  { title: 'Nothing illegal or harmful', body: 'No malware, piracy, doxxing or NSFW content.' },
  { title: 'Follow Discord and staff', body: 'Follow the Discord Terms of Service and Community Guidelines, and respect staff decisions. Disagree in a ticket, not in public.' },
];

/** Answers are taken from the app's README and docs. */
export const FAQ: Record<string, { label: string; title: string; body: string }> = {
  install: {
    label: 'How do I install BloomCode?',
    title: 'Installing BloomCode',
    body:
      'Download the latest `BloomCode-<version>.apk` from the Releases page, open it, and allow "Install unknown apps" for your browser or file manager when Android asks. ' +
      'The APK is signed with the project\'s own release key, so future updates install over the top without uninstalling.',
  },
  'play-protect': {
    label: 'Play Protect says "App not scanned"',
    title: 'Google Play Protect notice',
    body:
      'BloomCode is distributed outside the Play Store, so Play Protect shows this notice for every app from a developer it has not seen before. It is not a virus report. ' +
      'Tap **More details**, then **Install anyway**.',
  },
  'run-code': {
    label: 'How do I run my code?',
    title: 'Running code',
    body:
      'JavaScript runs with Node.js through Termux. Install Termux from F-Droid, paste the setup command from the Termux tab into Termux, then allow "Run commands in Termux environment" and file access in BloomCode. ' +
      'Each run copies your project to Termux one way: changes made in Termux do not come back, and files deleted in BloomCode stay in the Termux copy. HTML opens in a preview.',
  },
  languages: {
    label: 'Which languages are supported?',
    title: 'Supported languages',
    body:
      'JavaScript has highlighting, completion and runs with Node.js in Termux. HTML has highlighting, completion and a WebView preview. ' +
      'CSS, TypeScript, Python, Java, C, C++ and Kotlin have highlighting and completion but no runtime (TypeScript can be compiled with `npx tsc`). ' +
      'Other file types can be created and edited as plain text.',
  },
  'discord-bot': {
    label: 'How do I run a Discord bot from the app?',
    title: 'Running a Discord bot',
    body:
      'Create a Discord bot project, install discord.js, configure your token under **Bot > Configure**, then run it. ' +
      'Tokens live in `.env` inside Termux and are redacted from output. Never paste a token into your code or into this server.',
  },
  'rich-presence': {
    label: 'How does Rich Presence work?',
    title: 'Discord Rich Presence',
    body:
      'BloomCode can show what you are doing on your Discord profile. Open Settings, then Rich Presence, to turn it on or off, enable private mode, and choose what is shared. ' +
      'Command text, env values, tokens and sensitive files are never shown. The Discord mobile app must be installed.',
  },
  git: {
    label: 'Does it support Git?',
    title: 'Git support',
    body:
      'Yes: init, clone, status, diff, stage and unstage, commit, push, pull, fetch, branches and history, with GitHub token support. ' +
      'Your GitHub token is stored encrypted with an Android Keystore key.',
  },
  limits: {
    label: 'What are the known limitations?',
    title: 'Known limitations',
    body:
      'Files over 2 MB and binary files are not opened in the editor, and highlighting is skipped above 200k characters. There is no code folding, debugger or LSP.',
  },
};
