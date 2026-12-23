import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import DogDescription from "../DogDescription";

describe("DogDescription", () => {
  it("shows a full AI profile with nothing to press", () => {
    const text = "Rosie enjoys an unhurried walk. ".repeat(13).trim();
    render(<DogDescription description={text} />);

    expect(screen.getByText(text)).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("clips a very long text but keeps all of it in the page", () => {
    const text = "Rosie enjoys an unhurried walk. ".repeat(40).trim();
    render(<DogDescription description={text} />);
    const content = screen.getByTestId("description-content");
    const button = screen.getByRole("button", { name: "Read the rest" });

    expect(content).toHaveTextContent(text);
    expect(content).toHaveClass("line-clamp-[12]");
    expect(button).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(button);
    expect(content).not.toHaveClass("line-clamp-[12]");
    expect(button).toHaveAttribute("aria-expanded", "true");

    fireEvent.click(screen.getByRole("button", { name: "Show less" }));
    expect(content).toHaveClass("line-clamp-[12]");
  });

  it("keeps the rescue's formatting and drops scripts", () => {
    render(<DogDescription description={'<p>A <strong>gentle</strong> dog</p><script>alert("x")</script>'} />);
    const content = screen.getByTestId("description-content");

    expect(content.querySelector("strong")).toHaveTextContent("gentle");
    expect(content.innerHTML).not.toContain("script");
  });

  it("adds no filler to a short text", () => {
    render(<DogDescription description="Ready to fly!" />);
    expect(screen.getByTestId("description-content").parentElement).toHaveTextContent(/^Ready to fly!$/);
  });
});
