/**
 * Locale/ICU-independent "natural" string comparator: splits into digit and
 * non-digit runs so numbers compare by value (e.g. "9b" < "17a") and text
 * compares case-insensitively, without relying on localeCompare's numeric
 * collation, which varies across browsers/devices.
 */
export function naturalCompare(a: string, b: string): number {
  const chunks = /(\d+)|(\D+)/g;
  const aParts = a.match(chunks) ?? [];
  const bParts = b.match(chunks) ?? [];
  const len = Math.max(aParts.length, bParts.length);

  for (let i = 0; i < len; i++) {
    const aPart = aParts[i];
    const bPart = bParts[i];
    if (aPart === undefined) return -1;
    if (bPart === undefined) return 1;

    const aIsNum = /^\d+$/.test(aPart);
    const bIsNum = /^\d+$/.test(bPart);
    if (aIsNum && bIsNum) {
      const diff = parseInt(aPart, 10) - parseInt(bPart, 10);
      if (diff !== 0) return diff;
    } else {
      const aLower = aPart.toLowerCase();
      const bLower = bPart.toLowerCase();
      if (aLower !== bLower) return aLower < bLower ? -1 : 1;
    }
  }
  return 0;
}
