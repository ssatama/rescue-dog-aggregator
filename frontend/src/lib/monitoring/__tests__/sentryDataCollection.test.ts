/**
 * Every Sentry init must pass the restrictive dataCollection.
 *
 * Sentry v11 dropped `sendDefaultPii`, and an init without `dataCollection`
 * collects user info, IP, cookies and bodies by default. Nothing would fail if
 * an init lost the option, so this loads each one in production and checks.
 */
import { SENTRY_DATA_COLLECTION } from "../sentryDataCollection";

const init = jest.fn();

jest.mock("@sentry/nextjs", () =>
  new Proxy(
    { init: (...args: unknown[]) => init(...args) },
    {
      // Integrations, setTag, captureRouterTransitionStart, ...: no-ops here
      get: (target, prop) =>
        prop in target ? target[prop as keyof typeof target] : jest.fn(),
    },
  ),
);
const posthogInit = jest.fn();
jest.mock("posthog-js", () => ({
  __esModule: true,
  default: { init: (...args: unknown[]) => posthogInit(...args), sentryIntegration: jest.fn() },
}));
jest.mock("@/lib/analytics", () => ({
  registerDisplayMode: jest.fn(),
  trackAppInstalls: jest.fn(),
}));
jest.mock("@/lib/chunkLoadError", () => ({
  isChunkLoadError: jest.fn(),
  setupChunkErrorHandler: jest.fn(),
}));

const ENV_KEYS = ["VERCEL_ENV", "NEXT_PUBLIC_VERCEL_ENV"] as const;
const savedEnv = Object.fromEntries(ENV_KEYS.map((key) => [key, process.env[key]]));

beforeEach(() => {
  init.mockClear();
  delete window.__sentryInitialized;
  process.env.VERCEL_ENV = "production";
  process.env.NEXT_PUBLIC_VERCEL_ENV = "production";
});

afterAll(() => {
  for (const key of ENV_KEYS) {
    if (savedEnv[key] === undefined) delete process.env[key];
    else process.env[key] = savedEnv[key];
  }
});

describe("Sentry data collection", () => {
  it.each([
    ["server", "../../../../sentry.server.config"],
    ["edge", "../../../../sentry.edge.config"],
    ["client", "../../../instrumentation-client"],
  ])("the %s init passes the restrictive dataCollection", (_runtime, path) => {
    jest.isolateModules(() => {
      require(path);
    });

    expect(init).toHaveBeenCalledTimes(1);
    expect(init.mock.calls[0][0].dataCollection).toEqual(SENTRY_DATA_COLLECTION);
  });

  it.each([
    ["server", "../../../../sentry.server.config"],
    ["edge", "../../../../sentry.edge.config"],
    ["client", "../../../instrumentation-client"],
  ])("the %s init sends no typed search text", (_runtime, path) => {
    jest.isolateModules(() => {
      require(path);
    });
    const { beforeSend, beforeSendSpan } = init.mock.calls[0][0];

    const event = {
      request: { url: "https://www.rescuedogs.me/dogs?search=words", headers: { referer: "https://www.rescuedogs.me/dogs?search=words" } },
      breadcrumbs: [{ data: { url: "/api/search/suggest?q=words" } }],
    };
    expect(JSON.stringify(beforeSend(event, {}))).not.toContain("words");
    expect(JSON.stringify(beforeSendSpan({ name: "GET /api/animals/?search=words" }))).not.toContain("words");
  });

  it("PostHog gets no typed search text, in events or replay URLs", () => {
    process.env.NEXT_PUBLIC_POSTHOG_PROJECT_TOKEN = "phc_test";
    jest.isolateModules(() => {
      require("../../../instrumentation-client");
    });
    delete process.env.NEXT_PUBLIC_POSTHOG_PROJECT_TOKEN;
    const { before_send, session_recording } = posthogInit.mock.calls[0][1];

    const url = "https://www.rescuedogs.me/dogs?search=words";
    const sent = before_send({ event: "$pageview", properties: { $current_url: url }, $set_once: { $initial_current_url: url } });
    expect(sent.event).toBe("$pageview");
    expect(JSON.stringify(sent)).not.toContain("words");
    expect(session_recording.maskCapturedNetworkRequestFn({ name: url }).name).not.toContain("words");

    const snapshot = { event: "$snapshot", properties: {} };
    expect(before_send(snapshot)).toBe(snapshot);
  });

  it("keeps v10's sendDefaultPii: false", () => {
    expect(SENTRY_DATA_COLLECTION).toMatchObject({
      userInfo: false,
      cookies: false,
      httpBodies: [],
      stackFrameVariables: false,
    });
  });

  it("lets no IP, geo or cookie request header through the allow-list", () => {
    const allowed = (
      SENTRY_DATA_COLLECTION.httpHeaders as { request: { allow: string[] } }
    ).request.allow;
    const sensitive = [
      "x-forwarded-for",
      "x-real-ip",
      "x-vercel-forwarded-for",
      "x-vercel-ip-country",
      "x-vercel-ip-city",
      "forwarded",
      "cookie",
      "authorization",
    ];
    // Sentry matches an allow term anywhere in the header name, case-insensitively
    for (const header of sensitive) {
      expect(allowed.filter((term) => header.includes(term.toLowerCase()))).toEqual([]);
    }
  });

  it("drops the search query param", () => {
    expect(SENTRY_DATA_COLLECTION.urlQueryParams).toEqual({ deny: ["search", "q", "breed"] });
  });
});
