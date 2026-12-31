// Typed searches sit in URLs: `/dogs?search=...`, `?breed=` (the breed box
// writes it on every key), and `?q=` on the suggestion requests. The privacy page promises analytics never see what was typed, so
// every telemetry SDK passes its payloads through here before sending.

const TYPED_PARAMS = /((?:^|[?&])(?:search|q|breed|standardized_breed)=)[^&#\s"]+/gi;

/** Marks elements that show typed text. PostHog then neither records them in
 * replays nor reports their clicks, and Sentry's replay blocks them too. */
export const SHOWS_TYPED_TEXT = "ph-no-capture";

/** A copy of `value` with the typed text removed from every URL in it, however
 * deeply nested. Class instances (dates, Sentry scopes) are passed through. */
export function withoutSearchText<T>(value: T): T {
  return clean(value, new Map()) as T;
}

function clean(value: unknown, seen: Map<object, unknown>): unknown {
  if (typeof value === "string") return value.replace(TYPED_PARAMS, "$1[removed]");
  if (value === null || typeof value !== "object") return value;
  if (seen.has(value)) return seen.get(value);

  if (Array.isArray(value)) {
    const copy: unknown[] = [];
    seen.set(value, copy);
    for (const item of value) copy.push(clean(item, seen));
    return copy;
  }
  const prototype = Object.getPrototypeOf(value);
  if (prototype !== null && Object.getPrototypeOf(prototype) !== null) return value;

  const copy: Record<string, unknown> = {};
  seen.set(value, copy);
  // Keys too: PostHog's heatmaps are keyed by page URL
  for (const [key, item] of Object.entries(value)) copy[clean(key, seen) as string] = clean(item, seen);
  return copy;
}
