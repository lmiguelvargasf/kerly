import { render, screen } from "@testing-library/react";
import Home from "@/app/page";

test("renders the kerly landing content", async () => {
  render(<Home />);

  expect(
    await screen.findByRole("heading", {
      name: /Find your next meal with confidence/i,
    }),
  ).toBeInTheDocument();
  expect(screen.getByText(/nutrition-first guidance/i)).toBeInTheDocument();
  expect(
    screen.getByRole("heading", { name: /Nutrition-first scoring/i }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("heading", { name: /A calm, clear path/i }),
  ).toBeInTheDocument();
});
