import type { ComponentPropsWithoutRef } from "react";
import { DogGrid } from "./DogGrid";
import { Callout } from "./Callout";

/**
 * Components MDX is rendered with. Declared outside GuideContent so the guide
 * route can render the body on the server: DogGrid is a client component,
 * which composes normally inside server-rendered MDX.
 *
 * No heading ids of our own: rehype-slug and rehype-autolink-headings already
 * set the id and anchor on every heading, and a hand-rolled id was dead anyway:
 * JSX spreads props last, so rehype's id won. It also disagreed with rehype:
 * "What's Actually Required" slugs to "whats" under rehype and "what-s" under
 * a naive replace.
 */
export const mdxComponents = {
  DogGrid,
  Callout,

  h2: (props: ComponentPropsWithoutRef<"h2">) => (
    <h2 className="mb-4 mt-12 scroll-mt-24 font-display text-3xl font-bold leading-tight tracking-tight text-ink" {...props} />
  ),
  h3: (props: ComponentPropsWithoutRef<"h3">) => (
    <h3 className="mb-2 mt-8 scroll-mt-24 font-display text-xl font-bold leading-snug text-ink sm:text-2xl" {...props} />
  ),
  // The h2 after it is the break; a rule as well only added height
  hr: () => null,
  p: (props: ComponentPropsWithoutRef<"p">) => (
    <p className="mb-4 leading-relaxed" {...props} />
  ),
  ul: (props: ComponentPropsWithoutRef<"ul">) => (
    <ul className="mb-4 list-disc space-y-1.5 pl-5" {...props} />
  ),
  ol: (props: ComponentPropsWithoutRef<"ol">) => (
    <ol className="mb-4 list-decimal space-y-1.5 pl-5" {...props} />
  ),
  // rehype-autolink-headings wraps each heading in a "#id" link: it reads as the heading, not a link
  a: (props: ComponentPropsWithoutRef<"a">) =>
    props.href?.startsWith("#") ? (
      <a className="text-inherit no-underline" {...props} />
    ) : (
      <a className="text-orange-700 underline underline-offset-4 hover:no-underline dark:text-orange-400" {...props} />
    ),
  table: (props: ComponentPropsWithoutRef<"table">) => (
    <table className="mb-6 w-full border-collapse text-left" {...props} />
  ),
  th: (props: ComponentPropsWithoutRef<"th">) => (
    <th className="border-b border-line py-2 pr-4 font-semibold last:pr-0" {...props} />
  ),
  td: (props: ComponentPropsWithoutRef<"td">) => (
    <td className="border-b border-line py-2 pr-4 align-top last:pr-0" {...props} />
  ),
  code: (props: ComponentPropsWithoutRef<"code">) => (
    <code className="bg-gray-100 dark:bg-gray-800 px-1 rounded" {...props} />
  ),
};
