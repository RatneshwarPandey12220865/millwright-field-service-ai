"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useDeferredValue, useState } from "react";
import { faultName } from "@/components/diagnosis";
import { field, link, Loading, Problem } from "@/components/ui";
import { useApi } from "@/lib/api";
import type { Section } from "@/lib/types";

export default function Manuals() {
  const router = useRouter();
  const [text, setText] = useState("");
  const query = useDeferredValue(text.trim());
  const { data: manuals, error } = useApi<{ model: string; name: string }[]>("/manuals");
  const { data: hits } = useApi<Section[]>(
    query.length > 1 ? `/manuals/search?q=${encodeURIComponent(query)}` : null,
    { keepPreviousData: true },
  );
  if (!manuals) return error ? <Problem>{error.message}</Problem> : <Loading />;
  const nameOf = (model: string) => manuals.find((manual) => manual.model === model)?.name;

  return (
    <>
      <h1 className="text-3xl tracking-tight sm:text-4xl">Manuals</h1>
      <p className="mt-2 max-w-prose text-lg text-soft">
        Every diagnosis is taken from these pages and quotes them.
      </p>
      <form
        role="search"
        className="mt-6 max-w-2xl"
        onSubmit={(event) => {
          event.preventDefault();
          if (hits?.[0]) router.push(`/manuals/${hits[0].model}#${hits[0].key}`);
        }}
      >
        <input
          className={`${field} text-lg`}
          type="search"
          aria-label="Search the manuals"
          placeholder="Describe what you see, for example hot oil and low pressure"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </form>
      {query.length > 1 && hits ? (
        <ul className="mt-6 max-w-3xl divide-y divide-line border-y border-line" aria-live="polite">
          {hits.map((hit) => (
            <li key={hit.id} className="relative py-4 hover:bg-panel">
              <Link
                href={`/manuals/${hit.model}#${hit.key}`}
                className="text-lg font-semibold after:absolute after:inset-0"
              >
                {hit.title}
              </Link>
              <span className="text-soft">, {nameOf(hit.model)}</span>
              <p className="mt-1 line-clamp-2 max-w-prose text-soft">{hit.text}</p>
            </li>
          ))}
          {hits.length === 0 && <li className="py-6">No section mentions {`"${query}"`}</li>}
        </ul>
      ) : (
        <ul className="mt-10 grid gap-x-14 gap-y-10 sm:grid-cols-2">
          {manuals.map((manual) => (
            <Contents key={manual.model} {...manual} />
          ))}
        </ul>
      )}
    </>
  );
}

function Contents({ model, name }: { model: string; name: string }) {
  const { data: sections } = useApi<Section[]>(`/manuals/${model}`);
  return (
    <li className="border-t-2 border-ink pt-3">
      <h2 className="text-xl">
        <Link href={`/manuals/${model}`} className="hover:underline">
          {name}
        </Link>
      </h2>
      <p className="mt-2 text-soft">Faults it describes</p>
      <ul className="mt-1 space-y-1">
        {sections
          ?.filter((section) => section.is_fault)
          .map((section) => (
            <li key={section.id} className="first-letter:uppercase">
              <Link href={`/manuals/${model}#${section.key}`} className={link}>
                {faultName(section.id)}
              </Link>
            </li>
          ))}
      </ul>
    </li>
  );
}
