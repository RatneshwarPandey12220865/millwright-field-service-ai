import Link from "next/link";
import { ago, compare } from "@/lib/format";
import type { Diagnosis, Incident } from "@/lib/types";
import { link, Mark } from "./ui";

const CONFIDENCE = {
  high: "Everything the manual describes fits",
  medium: "Most of what the manual describes fits",
  low: "Weak match, so check before you take anything apart",
};

/** "sc75#worn-screw-bearing" becomes "worn screw bearing". */
export const faultName = (section: string) => section.split("#").at(-1)!.replaceAll("-", " ");

export function Source({ section }: { section: string }) {
  const [model, key] = section.split("#");
  return (
    <Link href={`/manuals/${model}#${key}`} className={link}>
      {faultName(section)}
    </Link>
  );
}

export function Symptoms({ incident }: { incident: Incident }) {
  return (
    <ul className="space-y-3">
      {incident.symptoms.map((symptom) => (
        <li key={symptom.kind} className="flex gap-3">
          <span className="mt-1">
            <Mark state={symptom.limit ? "limit" : "drift"} />
          </span>
          <span>
            <span className="font-semibold">
              {symptom.name} {symptom.direction}
            </span>
            <span className="block text-soft">
              {compare(symptom)}. First seen {ago(symptom.since)}.
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}

export function Reasons({ diagnosis }: { diagnosis: Diagnosis }) {
  const sections = [...new Set(diagnosis.evidence.map((quote) => quote.section))];
  return (
    <div>
      <p className="max-w-prose text-lg">{diagnosis.summary}</p>
      <p className="mt-1 text-soft">{CONFIDENCE[diagnosis.confidence]}.</p>
      {sections.map((section) => (
        <figure key={section} className="mt-5">
          <figcaption className="text-soft">
            From the manual, section <Source section={section} />
          </figcaption>
          <blockquote className="mt-1.5 max-w-prose border-l-4 border-band pl-4">
            <ul>
              {diagnosis.evidence
                .filter((quote) => quote.section === section)
                .map((quote) => (
                  <li key={quote.quote}>{quote.quote}</li>
                ))}
            </ul>
          </blockquote>
        </figure>
      ))}
      {diagnosis.ruled_out.length > 0 && (
        <>
          <h3 className="mt-6 text-lg">Also considered</h3>
          <ul className="mt-1.5 space-y-1">
            {diagnosis.ruled_out.map((other) => (
              <li key={other.section}>
                <span className="inline-block first-letter:uppercase">
                  <Source section={other.section} />
                </span>
                <span className="text-soft">, ruled out: {other.reason}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
