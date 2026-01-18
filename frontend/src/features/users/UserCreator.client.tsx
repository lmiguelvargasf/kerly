"use client";

import { Suspense, useState } from "react";
import { ErrorMessage } from "@/components/ui";
import UserCard from "@/features/users/UserCard.client";
import { restRegister } from "@/lib/restClient";

type RestUser = {
  id: number;
  email: string;
  firstName: string;
  lastName: string;
};

function buildRandomUserInput() {
  const suffix = Math.random().toString(36).slice(2, 8);
  const stamp = Date.now().toString(36);
  const firstName = "Test";
  const lastName = `User-${suffix}`;

  return {
    email: `user-${stamp}-${suffix}@example.com`,
    password: `ChangeMe-${suffix}!`,
    firstName,
    lastName,
  };
}

export default function UserCreator() {
  const [createdUserId, setCreatedUserId] = useState<string | null>(null);
  const [createdUser, setCreatedUser] = useState<RestUser | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const handleCreate = async () => {
    try {
      setLoading(true);
      setErrorMessage(null);
      const userInput = buildRandomUserInput();
      const result = await restRegister(userInput);
      const user = result.user;
      setCreatedUser({
        id: user.id,
        email: user.email,
        firstName: user.first_name,
        lastName: user.last_name,
      });
      setCreatedUserId(String(user.id));
    } catch (error: unknown) {
      const message =
        error instanceof Error ? error.message : "Failed to create user.";
      setErrorMessage(message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-3">
      <button
        type="button"
        onClick={handleCreate}
        disabled={loading}
        className="rounded-md border border-black/12 px-3 py-2 text-sm font-medium hover:bg-black/4 disabled:opacity-60 dark:border-white/20 dark:hover:bg-white/8"
      >
        {loading ? "Creating user..." : "Create random user"}
      </button>
      {errorMessage ? <ErrorMessage message={errorMessage} /> : null}
      {createdUser ? (
        <div className="text-sm">
          <p>
            <strong>Created:</strong> {createdUser.firstName}{" "}
            {createdUser.lastName} ({createdUser.email})
          </p>
          <p className="text-black/60 dark:text-white/60">
            ID: {createdUser.id}
          </p>
        </div>
      ) : (
        <p className="text-sm text-black/60 dark:text-white/60">
          Click the button to create a user with random data.
        </p>
      )}
      {createdUserId ? (
        <div className="border-t border-black/8 pt-3 dark:border-white/[.14]">
          <p className="text-sm font-semibold">Query created user</p>
          <Suspense fallback={<p className="text-sm">Loading user...</p>}>
            <UserCard userId={createdUserId} />
          </Suspense>
        </div>
      ) : null}
    </div>
  );
}
