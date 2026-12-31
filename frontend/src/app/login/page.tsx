"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { useSWRConfig } from "swr";
import { Indicator } from "@/components/indicator";
import { Button, Field, field, Problem } from "@/components/ui";
import { api, ApiError, useApi } from "@/lib/api";
import type { Me, Sensor, State } from "@/lib/types";

const DEMO = [
  ["Noor", "noor@sahyadri.example", "Plans the work"],
  ["Joseph", "joseph@sahyadri.example", "Technician in Nashik"],
  ["Farah", "farah@sahyadri.example", "Technician in Pune"],
] as const;

const sample = (
  name: string,
  unit: string,
  value: number,
  [normal_low, normal_high]: [number, number],
  high: number,
  state: State = "ok",
): Sensor => {
  const decimals = Number.isInteger(value) ? 0 : 1;
  const seen_at = null;
  const kind = name;
  return {
    kind,
    name,
    unit,
    decimals,
    value,
    state,
    low: null,
    high,
    normal_low,
    normal_high,
    seen_at,
  };
};

const PUMP = [
  sample("Vibration", "mm/s", 3.4, [1.5, 2.1], 4.5, "drift"),
  sample("Bearing temperature", "°C", 56, [52, 59], 80),
  sample("Discharge pressure", "bar", 5.1, [4.8, 5.3], 6.4),
  sample("Motor current", "A", 41, [39, 43], 55),
];

export default function Login() {
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const { data: health } = useApi<{ demo: boolean }>("/health");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  async function signIn(event?: FormEvent, demo?: string) {
    event?.preventDefault();
    setBusy(true);
    setProblem("");
    try {
      const body = demo ? { email: demo, password: "millwright-demo" } : { email, password };
      await api("/auth/login", "POST", body);
      await mutate(() => true, undefined, { revalidate: false }); // drop the last user's data
      const me = await api<Me>("/auth/me");
      router.push(me.role === "technician" ? "/work" : "/");
    } catch (error) {
      setProblem((error as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto grid min-h-dvh max-w-6xl content-center gap-x-24 gap-y-14 px-4 py-10 sm:px-8 lg:grid-cols-[1.4fr_1fr]">
      <section>
        <p className="text-2xl font-bold tracking-tight">Millwright</p>
        <h1 className="mt-10 max-w-xl text-4xl tracking-tight sm:text-[3.4rem] sm:leading-[1.05]">
          This pump will fail on Thursday. The bearings are already in the van.
        </h1>
        <p className="mt-5 max-w-lg text-xl text-soft">
          Millwright learns how every machine behaves, notices when one starts to drift, finds the
          cause in its manual and plans the repair.
        </p>
        <figure className="mt-10 max-w-lg">
          <div className="flex justify-between border-y border-line py-6 sm:justify-start sm:gap-9">
            {PUMP.map((sensor) => (
              <Indicator key={sensor.name} sensor={sensor} />
            ))}
          </div>
          <figcaption className="mt-3 text-soft">
            The dark band is what this pump normally shows at this load. Its vibration has left the
            band, long before it reaches the alarm limit above.
          </figcaption>
        </figure>
      </section>
      <section className="lg:pt-20">
        <h2 className="text-2xl">Sign in</h2>
        <form onSubmit={signIn} className="mt-5 space-y-4">
          <Field name="Email">
            <input
              className={field}
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </Field>
          <Field name="Password">
            <input
              className={field}
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </Field>
          <Problem>{problem}</Problem>
          <Button tone="primary" type="submit" disabled={busy} className="w-full">
            Sign in
          </Button>
        </form>
        {health?.demo && (
          <>
            <h3 className="mt-10 text-lg">Or use a demo account</h3>
            <ul className="mt-2 divide-y divide-line border-y border-line">
              {DEMO.map(([name, address, role]) => (
                <li key={address}>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => signIn(undefined, address)}
                    className="flex min-h-12 w-full items-center justify-between gap-4 px-1 text-left hover:bg-panel"
                  >
                    <span className="font-semibold">{name}</span>
                    <span className="text-soft">{role}</span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </main>
  );
}
