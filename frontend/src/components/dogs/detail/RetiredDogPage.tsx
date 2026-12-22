import Image from "next/image";
import Link from "next/link";
import type { Dog } from "@/types/dog";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import RetiredListingNotice from "@/components/dogs/RetiredListingNotice";
import { formatBreed } from "@/utils/dogHelpers";

/**
 * The page of a dog its rescue no longer lists: who it was and where to look
 * next. Deliberately small and server-only, because ISR bills every 8 KB
 * written and most dog pages are retired ones.
 */
export default function RetiredDogPage({ dog }: { dog: Dog }): React.JSX.Element {
  const breed = formatBreed(dog);
  const rescue = dog.organization;

  return (
    <div data-testid="retired-dog-page" className="mx-auto max-w-2xl">
      <Breadcrumbs
        items={[{ name: "Home", url: "/" }, { name: "Find Dogs", url: "/dogs" }, { name: dog.name }]}
      />
      <RetiredListingNotice active={dog.active} />
      {dog.primary_image_url && (
        <Image
          src={dog.primary_image_url}
          alt={dog.name}
          width={640}
          height={480}
          className="aspect-[4/3] w-full rounded-2xl object-cover"
        />
      )}
      <h1 className="mt-6 font-display text-3xl font-semibold text-ink">{dog.name}</h1>
      {breed && <p className="mt-1 text-subtle">{breed}</p>}
      {rescue?.slug && rescue.name && (
        <Link
          href={`/organizations/${rescue.slug}`}
          prefetch={false}
          className="mt-4 inline-block font-semibold text-orange-700 hover:underline dark:text-orange-400"
        >
          More dogs from {rescue.name}
        </Link>
      )}
    </div>
  );
}
