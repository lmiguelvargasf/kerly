import { MealProfileForm } from "@/components/MealProfileForm";

export default function Home() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-50">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-16 px-6 py-16 sm:px-10">
        <header className="flex flex-col gap-6">
          <p className="text-xs font-semibold uppercase tracking-[0.35em] text-emerald-200">
            Kerly 🌱
          </p>
          <h1 className="text-4xl font-semibold tracking-tight text-white sm:text-5xl">
            Find your next meal with confidence.
          </h1>
          <p className="max-w-2xl text-base text-slate-200 sm:text-lg">
            Kerly combines nutrition-first guidance with real-time insights so
            you can discover meals that match your goals, schedule, and taste.
          </p>
          <div className="flex flex-wrap gap-3 text-sm text-slate-300">
            <span className="rounded-full border border-white/20 px-4 py-2">
              USDA-inspired recommendations
            </span>
            <span className="rounded-full border border-white/20 px-4 py-2">
              Fast, personalized ranking
            </span>
            <span className="rounded-full border border-white/20 px-4 py-2">
              Built for healthy habits
            </span>
          </div>
        </header>

        <section className="grid gap-6 lg:grid-cols-3">
          {[
            {
              title: "Nutrition-first scoring",
              description:
                "Prioritize protein, fiber, and macro balance with signals grounded in dietary guidance.",
            },
            {
              title: "Personalized for your day",
              description:
                "Adjust recommendations based on time, cuisine, and dietary constraints without guesswork.",
            },
            {
              title: "Fast feedback loop",
              description:
                "Save favorites, learn from picks, and refine future suggestions automatically.",
            },
          ].map((card) => (
            <div
              key={card.title}
              className="rounded-2xl border border-white/10 bg-white/5 p-6 shadow-lg"
            >
              <h2 className="text-lg font-semibold text-white">{card.title}</h2>
              <p className="mt-3 text-sm text-slate-200">{card.description}</p>
            </div>
          ))}
        </section>

        <section className="flex flex-col lg:flex-row justify-center gap-8 items-start">
          <div className="w-full flex justify-center">
            <MealProfileForm />
          </div>
        </section>

        <section className="rounded-2xl border border-white/10 bg-gradient-to-br from-emerald-500/20 via-slate-900/60 to-slate-950/60 p-8">
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_260px] lg:items-center">
            <div className="space-y-3">
              <p className="text-sm font-semibold uppercase tracking-[0.25em] text-emerald-200">
                How it works
              </p>
              <h2 className="text-2xl font-semibold text-white">
                A calm, clear path to your next choice.
              </h2>
              <p className="text-sm text-slate-200">
                Kerly connects to trusted sources, scores each option against
                your nutrition goals, and surfaces the most balanced picks.
              </p>
            </div>
            <ul className="space-y-3 text-sm text-slate-200">
              <li className="flex items-start gap-3">
                <span className="mt-1 h-2 w-2 rounded-full bg-emerald-300" />
                Share your preferences and dietary needs.
              </li>
              <li className="flex items-start gap-3">
                <span className="mt-1 h-2 w-2 rounded-full bg-emerald-300" />
                Review curated, ranked meal options.
              </li>
              <li className="flex items-start gap-3">
                <span className="mt-1 h-2 w-2 rounded-full bg-emerald-300" />
                Save what works so the next pick is even better.
              </li>
            </ul>
          </div>
        </section>
      </div>
    </div>
  );
}
