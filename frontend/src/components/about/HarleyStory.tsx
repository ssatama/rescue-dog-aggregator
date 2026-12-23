import Image from "next/image";
import { HARLEY_PHOTOS } from "../../constants/images";

export default function HarleyStory() {
  return (
    <section>
      <h2 className="mb-5 font-display text-2xl font-bold tracking-tight text-ink sm:text-3xl">
        It started with Harley
      </h2>
      <div className="mb-6 grid grid-cols-2 gap-3 sm:gap-6">
        <div className="group relative">
          <div className="relative overflow-hidden rounded-xl bg-soft">
            <Image
              src={HARLEY_PHOTOS.before}
              alt="Harley rescue dog first day in Berlin looking uncertain"
              width={800}
              height={600}
              className="w-full h-auto object-cover aspect-[3/4]"
              priority
            />
          </div>
          <div className="mt-2 text-subtle">
            <p className="text-sm">
              August 2023 · Day 1 in Berlin
            </p>
          </div>
        </div>

        <div className="group relative">
          <div className="relative overflow-hidden rounded-xl bg-soft">
            <Image
              src={HARLEY_PHOTOS.after}
              alt="Harley rescue dog happy and confident at summer cottage"
              width={800}
              height={600}
              className="w-full h-auto object-cover aspect-[3/4]"
            />
          </div>
          <div className="mt-2 text-subtle">
            <p className="text-sm">
              Summer 2024 · At the cottage
            </p>
          </div>
        </div>
      </div>
      <div>
        <p className="text-lg leading-relaxed text-ink">
          I built this platform after struggling to find my dog Harley through
          cluttered rescue sites in 2023. Most sites buried dogs under poor
          design and confusing navigation. Rescue organizations are not tech
          experts - they are experts at rescuing dogs. Every rescue dog deserves
          to be presented at their best.
        </p>
        <p className="mt-4 text-lg leading-relaxed text-ink">
          So this site puts dogs from rescues in the UK and across Europe in one
          place, with their photos, their story and what the rescue knows about
          them. The lists come from the rescues&apos; own sites three times a
          week. Every dog links to its rescue, and you apply and adopt with them
          directly.
        </p>
      </div>
    </section>
  );
}
