import React from "react";
import { render, screen, waitFor } from "../../../test-utils";
import WaitingLongestRow, { resetWaitingRowForTests } from "../WaitingLongestRow";
import { getAnimals } from "@/services/animalsService";
import { reportError } from "@/utils/logger";
import type { Dog } from "@/types/dog";

jest.mock("@/lib/analytics", () => ({ trackLocationSet: jest.fn(), trackDogCardClicked: jest.fn(), trackFavoriteToggled: jest.fn() }));
jest.mock("@/services/animalsService", () => ({ getAnimals: jest.fn() }));
jest.mock("@/utils/logger", () => ({ reportError: jest.fn(), logger: { log: jest.fn(), error: jest.fn(), warn: jest.fn() } }));

const akil = { id: 1, name: "Akil", slug: "akil-1", status: "available", created_at: "2020-01-01T00:00:00" } as unknown as Dog;

describe("WaitingLongestRow (#842)", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    resetWaitingRowForTests();
  });

  it("shows the longest-listed dogs and how long they have been listed", async () => {
    (getAnimals as jest.Mock).mockResolvedValue([akil]);
    render(<WaitingLongestRow listContext="not-found" />);

    expect(await screen.findByRole("link", { name: /Akil/ })).toHaveAttribute("href", "/dogs/akil-1");
    expect(screen.getByText(/^Listed here for \d+ months$/)).toBeInTheDocument();
    expect(getAnimals).toHaveBeenCalledWith(
      expect.objectContaining({ curation_type: "longest_waiting" }),
      expect.anything(),
    );
  });

  it("leaves nothing behind when the API is down", async () => {
    (getAnimals as jest.Mock).mockRejectedValue(new Error("down"));
    render(<WaitingLongestRow listContext="not-found" />);
    expect(screen.getByTestId("waiting-row-loading")).toBeInTheDocument();

    await waitFor(() => expect(screen.queryByTestId("waiting-row-loading")).not.toBeInTheDocument());
    expect(screen.queryByText("Waiting longest")).not.toBeInTheDocument();
    expect(reportError).toHaveBeenCalled();
  });

  it("is there at once on the way back, without a second request", async () => {
    (getAnimals as jest.Mock).mockResolvedValue([akil]);
    const first = render(<WaitingLongestRow listContext="not-found" />);
    await screen.findByRole("link", { name: /Akil/ });
    first.unmount();

    render(<WaitingLongestRow listContext="no-favorites" />);
    expect(screen.getByRole("link", { name: /Akil/ })).toBeInTheDocument();
    expect(getAnimals).toHaveBeenCalledTimes(1);
  });
});
