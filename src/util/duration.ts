const UNITS: Record<string, number> = {
  s: 1_000,
  m: 60_000,
  h: 3_600_000,
  d: 86_400_000,
  w: 604_800_000,
};

/** Discord allows timeouts of up to 28 days. */
export const MAX_TIMEOUT_MS = 28 * UNITS.d;

/** "10m", "2h", "1d12h" -> milliseconds. Returns null when the text is not a duration. */
export function parseDuration(input: string): number | null {
  const cleaned = input.trim().toLowerCase().replace(/\s+/g, '');
  if (!/^(\d+[smhdw])+$/.test(cleaned)) return null;
  let total = 0;
  for (const match of cleaned.matchAll(/(\d+)([smhdw])/g)) {
    total += Number(match[1]) * UNITS[match[2]];
  }
  return total > 0 ? total : null;
}

export function formatDuration(ms: number): string {
  const parts: string[] = [];
  let rest = Math.round(ms / 1000);
  for (const [label, size] of [['d', 86_400], ['h', 3_600], ['m', 60], ['s', 1]] as const) {
    const n = Math.floor(rest / size);
    if (n > 0) {
      parts.push(`${n}${label}`);
      rest -= n * size;
    }
  }
  return parts.join(' ') || '0s';
}
