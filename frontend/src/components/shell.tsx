"use client";

import { LogOut } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, type ReactNode } from "react";
import { api, useApi } from "@/lib/api";
import { ago, olderThan } from "@/lib/format";
import type { Me } from "@/lib/types";
import { Loading, Mark, Problem } from "./ui";

const PAGES = [
  ["/", "Plant"],
  ["/work", "Work"],
  ["/manuals", "Manuals"],
  ["/performance", "Performance"],
] as const;

const MeContext = createContext<Me | null>(null);

export function useMe(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error("useMe needs Shell above it");
  return me;
}

async function signOut() {
  await api("/auth/logout", "POST");
  window.location.replace("/login");
}

/** Old readings look exactly like calm ones, so say so when they stop. */
function Feed() {
  const { data, error } = useApi<{ last_reading: string | null }>("/health", {
    refreshInterval: 15_000,
  });
  if (!data?.last_reading && !error) return null;
  const last = data?.last_reading;
  const stale = error || !last || olderThan(last, 60);
  return (
    <p className="flex items-center gap-2 text-sm text-soft">
      {stale && <Mark state="drift" size={15} />}
      {error ? "No connection to the server" : `Last reading ${ago(last!)}`}
    </p>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { data: me, error } = useApi<Me>("/auth/me");
  if (!me)
    return <div className="p-8">{error ? <Problem>{error.message}</Problem> : <Loading />}</div>;
  const here = (href: string) =>
    href === "/" ? path === "/" || path.startsWith("/machines") : path.startsWith(href);

  return (
    <MeContext value={me}>
      <header className="border-b border-line bg-panel">
        <div className="mx-auto flex max-w-[92rem] flex-wrap items-center gap-x-10 px-4 sm:px-8">
          <Link href="/" className="py-3 text-2xl font-bold tracking-tight">
            Millwright
          </Link>
          <nav
            aria-label="Main"
            className="order-last -mx-4 w-[calc(100%+2rem)] border-t border-line sm:order-none sm:mx-0 sm:w-auto sm:border-0"
          >
            <ul className="flex justify-between px-2 sm:gap-2 sm:px-0">
              {PAGES.map(([href, name]) => (
                <li key={href}>
                  <Link
                    href={href}
                    aria-current={here(href) ? "page" : undefined}
                    className="flex min-h-12 items-center border-b-4 border-transparent px-2.5 pt-1 text-lg text-soft hover:text-ink aria-[current]:border-ink aria-[current]:font-semibold aria-[current]:text-ink sm:min-h-14 sm:px-3"
                  >
                    {name}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
          <div className="ml-auto flex items-center gap-1">
            <div className="hidden pr-6 lg:block">
              <Feed />
            </div>
            <p className="text-right leading-tight">
              <span className="font-semibold">{me.name}</span>
              <span className="block text-sm text-soft">
                {me.role === "planner" ? "Planner" : "Technician"}
              </span>
            </p>
            <button
              type="button"
              onClick={signOut}
              aria-label="Sign out"
              title="Sign out"
              className="-mr-3 grid size-11 place-items-center text-soft hover:text-ink"
            >
              <LogOut size={20} />
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[92rem] px-4 py-7 sm:px-8 sm:py-9">{children}</main>
    </MeContext>
  );
}
