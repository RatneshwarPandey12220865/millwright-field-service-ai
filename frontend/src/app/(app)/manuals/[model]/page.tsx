"use client";

import Link from "next/link";
import { use, useEffect } from "react";
import { ManualText } from "@/components/manual-text";
import { link, Loading, Problem } from "@/components/ui";
import { useApi } from "@/lib/api";
import type { Section } from "@/lib/types";

export default function Manual({ params }: { params: Promise<{ model: string }> }) {
  const { model } = use(params);
  const { data: sections, error } = useApi<Section[]>(`/manuals/${model}`);
  const { data: manuals } = useApi<{ model: string; name: string }[]>("/manuals");

  // The sections arrive after the page, too late for the browser's own jump to the anchor.
  // Going there again also marks the section as the target.
  const loaded = sections !== undefined;
  useEffect(() => {
    if (loaded && window.location.hash) window.location.replace(window.location.hash);
  }, [loaded]);

  if (!sections) return error ? <Problem>{error.message}</Problem> : <Loading />;
  return (
    <>
      <p>
        <Link href="/manuals" className={link}>
          Manuals
        </Link>
      </p>
      <h1 className="mt-1 text-3xl tracking-tight sm:text-4xl">
        {manuals?.find((manual) => manual.model === model)?.name}
      </h1>
      <div className="mt-8 grid gap-x-16 gap-y-8 lg:grid-cols-[15rem_1fr]">
        <nav aria-label="Sections" className="self-start lg:sticky lg:top-8">
          <ul className="space-y-1 max-lg:columns-2">
            {sections.map((section) => (
              <li key={section.key}>
                <a href={`#${section.key}`} className="block py-0.5 text-act hover:underline">
                  {section.title}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <div>
          {sections.map((section) => (
            <section
              key={section.key}
              id={section.key}
              className="scroll-mt-6 border-t border-line px-0 py-7 target:border-l-4 target:border-l-act target:bg-panel target:px-5"
            >
              <h2 className="mb-3 text-2xl">{section.title}</h2>
              <ManualText text={section.text} />
            </section>
          ))}
        </div>
      </div>
    </>
  );
}
