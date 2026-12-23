import React from "react";
import { render, screen, within } from "../../../test-utils";
import AgeEntryPoints from "../AgeEntryPoints";
import type { Dog } from "@/types/dog";

describe("AgeEntryPoints", () => {
  it("links to the puppy and senior pages with their counts", () => {
    render(<AgeEntryPoints puppies={234} seniors={213} />);
    expect(screen.getByRole("link", { name: /Puppies.*234 dogs/ })).toHaveAttribute("href", "/dogs/puppies");
    expect(screen.getByRole("link", { name: /Seniors.*213 dogs/ })).toHaveAttribute("href", "/dogs/senior");
  });

  it("shows one of the dogs on each tile (#835)", () => {
    const puppy = { id: 1, name: "Polly", primary_image_url: "https://images.rescuedogs.me/p.jpg" } as Dog;
    render(<AgeEntryPoints puppies={234} seniors={213} puppy={puppy} />);
    expect(within(screen.getByRole("link", { name: /Puppies/ })).getByRole("presentation", { hidden: true })).toBeInTheDocument();
    expect(within(screen.getByRole("link", { name: /Seniors/ })).queryByRole("presentation", { hidden: true })).not.toBeInTheDocument();
  });

  it("leaves out an age with no dogs", () => {
    render(<AgeEntryPoints puppies={0} seniors={5} />);
    expect(screen.queryByRole("link", { name: /Puppies/ })).not.toBeInTheDocument();
  });
});

describe("AgeEntryPoints on the age hub", () => {
  it("keeps both links without counts when asked to", () => {
    render(<AgeEntryPoints puppies={0} seniors={0} keepEmpty />);

    expect(screen.getByRole("link", { name: /Puppies/ })).toHaveTextContent("PuppiesUnder a year old");
    expect(screen.getByRole("link", { name: /Seniors/ })).toHaveAttribute("href", "/dogs/senior");
  });
});
