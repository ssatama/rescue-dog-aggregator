"use client";

import { useState } from "react";
import Link from "next/link";
import Breadcrumbs from "../../components/ui/Breadcrumbs";
import { ChevronDown } from "lucide-react";

interface FAQQuestion {
  question: string;
  answer: string;
}

interface FAQSectionData {
  id: string;
  title: string;
  questions: FAQQuestion[];
}

const FAQ_SECTIONS: FAQSectionData[] = [
  {
    id: "about",
    title: "About this site",
    questions: [
      {
        question: "Is RescueDogs.me a commercial platform?",
        answer:
          "No. RescueDogs.me is non-commercial and open-source, with no ads, no monetization and no affiliate links.",
      },
      {
        question: "What are your core principles?",
        answer:
          "Three things. Your privacy matters: no cookies, no personal tracking, no accounts. We will never commercialize the site. And dogs come first.",
      },
      {
        question: "Are you affiliated with the rescue organizations?",
        answer:
          "We're completely independent. We're not affiliated with, endorsed by, or partnered with any rescue organization. We gather their public listings in one place. You apply directly with the rescue.",
      },
    ],
  },
  {
    id: "adoption",
    title: "Adopting",
    questions: [
      {
        question: "How much does it cost to adopt a rescue dog?",
        answer:
          "European rescue adoption fees typically range from €350-€750, which includes transport to your home. This covers neutering, vaccinations, microchip, EU passport, Mediterranean disease testing, health certificates, and transport – services worth €800-€1,400 if purchased separately.",
      },
      {
        question: "How long does the adoption process take?",
        answer:
          "Expect roughly 6-10 weeks from application to arrival, covering the home check, the dog's vaccinations and health screening, and transport. Many domestic rescues have waiting lists of 3-6 months for the right match.",
      },
      {
        question: "What's included in the adoption fee?",
        answer:
          "Most fees cover: spay/neuter surgery, core vaccinations including rabies, microchipping with EU registration, EU Pet Passport, Mediterranean disease testing (Leishmaniasis, Ehrlichiosis, and more), veterinary health certificate, official documentation, and transport from the rescue to your door.",
      },
      {
        question: "What are the requirements to adopt?",
        answer:
          "Requirements vary by organization, but typically include: a secure garden for some dogs, time for a settling-in period, and home check approval. Some dogs need experienced owners. European rescues are often more flexible than domestic shelters.",
      },
    ],
  },
  {
    id: "success",
    title: "After adoption",
    questions: [
      {
        question: "Are rescue dogs good for first-time owners?",
        answer:
          "Many rescue dogs make wonderful companions for first-time owners. Organizations assess each dog's temperament and work to match you with the right fit, and most offer post-adoption support once the dog is home.",
      },
      {
        question: "Do rescue dogs have more problems than purchased dogs?",
        answer:
          "The University of Liverpool surveyed 3,080 people who adopted a rescue dog from abroad. It found that 20% of dogs arrived with a known health condition, most often a traumatic injury, and that the common behaviour problems were fear of strangers and of unusual noises. Ask the organization what they have tested for and what they have observed, and expect a straight answer.",
      },
      {
        question: "What support is available after adoption?",
        answer:
          "Most organizations offer ongoing guidance, and there are active community groups of experienced adopters. Many adopters seek some behavioural support, and report that challenges resolve with the right guidance.",
      },
    ],
  },
  {
    id: "european",
    title: "Why European rescue",
    questions: [
      {
        question: "Why focus on European rescues?",
        answer:
          "Adopters often face long waiting lists at domestic shelters, while millions of dogs across Europe – in Romania, Spain, Greece, Turkey, and beyond – face euthanasia or life on the streets.",
      },
      {
        question: "Which countries do your rescue organizations cover?",
        answer:
          "We include rescues from across Europe and the UK. The rescues we currently list, and the countries their dogs are in, are on our Rescues and Countries pages.",
      },
    ],
  },
  {
    id: "privacy",
    title: "Privacy and contact",
    questions: [
      {
        question: "Do you track users or use cookies?",
        answer:
          "No. We don't use cookies, don't require accounts, and don't track personal information. Your favorites list is stored locally in your browser. We use only anonymous, cookie-free analytics to understand general usage patterns.",
      },
      {
        question: "How can I contact you?",
        answer:
          "The About page has our contact details. The code is open-source on GitHub, where you can also report issues.",
      },
    ],
  },
];

interface FAQItemProps {
  question: string;
  answer: string;
  isOpen: boolean;
  onToggle: () => void;
}

function FAQItem({ question, answer, isOpen, onToggle }: FAQItemProps): React.JSX.Element {
  return (
    <div className="border-b border-line last:border-b-0">
      <button
        onClick={onToggle}
        className="group flex w-full items-start justify-between gap-4 rounded-lg px-1 py-4 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        aria-expanded={isOpen}
      >
        <span className="text-base font-semibold text-ink sm:text-lg">
          {question}
        </span>
        <ChevronDown
          className={`mt-1 h-5 w-5 flex-shrink-0 text-subtle transition-transform duration-300 ease-out motion-reduce:transition-none ${isOpen ? "rotate-180" : ""}`}
          aria-hidden="true"
        />
      </button>
      <div
        className={`overflow-hidden transition-all duration-300 ease-out motion-reduce:transition-none ${isOpen ? "max-h-96 opacity-100 pb-5" : "max-h-0 opacity-0"}`}
      >
        <p className="px-1 leading-relaxed text-subtle">
          {answer}
        </p>
      </div>
    </div>
  );
}

interface FAQSectionProps {
  section: FAQSectionData;
  openItems: string[];
  toggleItem: (itemId: string) => void;
}

function FAQSection({ section, openItems, toggleItem }: FAQSectionProps): React.JSX.Element {
  return (
    <section className="scroll-mt-24" id={section.id}>
      <h2 className="mb-4 font-display text-2xl font-bold tracking-tight text-ink">{section.title}</h2>
      <div className="rounded-xl border border-line bg-surface px-4 sm:px-6">
        {section.questions.map((faq, index) => {
          const itemId = `${section.id}-${index}`;
          return (
            <FAQItem
              key={itemId}
              question={faq.question}
              answer={faq.answer}
              isOpen={openItems.includes(itemId)}
              onToggle={() => toggleItem(itemId)}
            />
          );
        })}
      </div>
    </section>
  );
}

export default function FaqClient(): React.JSX.Element {
  const [openItems, setOpenItems] = useState<string[]>([]);
  const breadcrumbItems = [{ name: "Home", url: "/" }, { name: "FAQ" }];

  const toggleItem = (itemId: string): void => {
    setOpenItems((prev) =>
      prev.includes(itemId)
        ? prev.filter((id) => id !== itemId)
        : [...prev, itemId]
    );
  };

  const expandAll = (): void => {
    const allIds = FAQ_SECTIONS.flatMap((section) =>
      section.questions.map((_, index) => `${section.id}-${index}`)
    );
    setOpenItems(allIds);
  };

  const collapseAll = (): void => setOpenItems([]);

  return (
    <>
      <div className="mx-auto max-w-3xl py-6 lg:py-8">
        <Breadcrumbs items={breadcrumbItems} />
        <h1 className="font-display text-3xl font-bold tracking-tight text-ink sm:text-4xl">
          Frequently asked questions
        </h1>
        <p className="mt-2 text-base text-subtle">
          About adopting a rescue dog from Europe, and about this site. Not here?{" "}
          <Link href="/about#contact" className="font-semibold text-orange-700 underline underline-offset-4 hover:no-underline dark:text-orange-400">
            Get in touch
          </Link>
          .
        </p>
        <div className="mt-6 mb-10 flex flex-wrap items-center justify-between gap-3">
          <nav aria-label="FAQ sections" className="flex flex-wrap gap-2">
            {FAQ_SECTIONS.map((section) => (
              <a
                key={section.id}
                href={`#${section.id}`}
                className="inline-flex h-9 items-center rounded-full border border-line bg-surface px-3.5 text-sm font-medium text-ink transition-colors hover:bg-soft focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {section.title}
              </a>
            ))}
          </nav>
          <div className="flex gap-3 text-sm">
            <button type="button" onClick={expandAll} className="text-subtle underline-offset-4 hover:text-ink hover:underline">
              Expand all
            </button>
            <button type="button" onClick={collapseAll} className="text-subtle underline-offset-4 hover:text-ink hover:underline">
              Collapse all
            </button>
          </div>
        </div>
        <div className="space-y-10">
          {FAQ_SECTIONS.map((section) => (
            <FAQSection
              key={section.id}
              section={section}
              openItems={openItems}
              toggleItem={toggleItem}
            />
          ))}
        </div>
        <div className="mt-10 border-t border-line pt-6">
          <p className="text-sm text-subtle">
            Learn more:{" "}
            <Link
              href="/dogs"
              className="text-orange-700 underline underline-offset-4 hover:no-underline dark:text-orange-400"
            >
              Browse dogs
            </Link>
            {" · "}
            <Link
              href="/guides"
              className="text-orange-700 underline underline-offset-4 hover:no-underline dark:text-orange-400"
            >
              Guides
            </Link>
            {" · "}
            <Link
              href="/about"
              className="text-orange-700 underline underline-offset-4 hover:no-underline dark:text-orange-400"
            >
              About Us
            </Link>
            {" · "}
            <Link
              href="/privacy"
              className="text-orange-700 underline underline-offset-4 hover:no-underline dark:text-orange-400"
            >
              Privacy Policy
            </Link>
            {" · "}
            <Link
              href="/organizations"
              className="text-orange-700 underline underline-offset-4 hover:no-underline dark:text-orange-400"
            >
              The rescues we list
            </Link>
          </p>
        </div>
      </div>
    </>
  );
}
