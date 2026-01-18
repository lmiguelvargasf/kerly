import { render, screen } from "@testing-library/react";
import Home from "@/app/page";

test("renders the kerly landing content", async () => {
  render(<Home />);

  expect(
    await screen.findByRole("heading", {
      name: /Find your next meal with confidence\./i,
    }),
  ).toBeInTheDocument();
  expect(
    screen.getByText(
      /Kerly combines nutrition-first guidance with real-time insights/i,
    ),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("heading", { name: /Nutrition-first scoring/i }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("heading", {
      name: /A calm, clear path to your next choice\./i,
    }),
  ).toBeInTheDocument();
});
