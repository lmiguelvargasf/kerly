import { render, screen } from "@testing-library/react";
import { restGetUserById } from "@/lib/restClient";
import UserCard from "./UserCard.client";

vi.mock("@/lib/restClient", () => ({
  restGetUserById: vi.fn(),
}));

describe("UserCard", () => {
  it("renders user email when data is available", async () => {
    vi.mocked(restGetUserById).mockResolvedValueOnce({
      id: 1,
      email: "test@example.com",
      first_name: "Test",
      last_name: "User",
    });
    render(<UserCard userId="VXNlclR5cGU6MQ==" />);
    expect(await screen.findByText("test@example.com")).toBeInTheDocument();
  });

  it("renders error message when request fails", async () => {
    vi.mocked(restGetUserById).mockRejectedValueOnce(
      new Error("User not found"),
    );
    render(<UserCard userId="VXNlclR5cGU6OTk5" />);
    expect(await screen.findByText(/User not found/i)).toBeInTheDocument();
  });
});
