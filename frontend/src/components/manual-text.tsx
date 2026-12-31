/** Shows the text of a manual section: paragraphs, lists, numbered steps and "Name: value" lines. */
export function ManualText({ text }: { text: string }) {
  return (
    <div className="max-w-prose space-y-3">
      {text
        .trim()
        .split(/\n{2,}/)
        .map((block) => {
          const lines = block.split("\n");
          if (lines[0]!.startsWith("- ") || /^\d+\. /.test(lines[0]!)) {
            const items = block
              .split(/\n(?=- |\d+\. )/)
              .map((item) => item.replace(/^(- |\d+\. )/, ""));
            const List = lines[0]!.startsWith("- ") ? "ul" : "ol";
            return (
              <List
                key={block}
                className={`${List === "ul" ? "list-disc" : "list-decimal"} space-y-1.5 pl-6 marker:text-soft`}
              >
                {items.map((item) => (
                  <li key={item} className="pl-1">
                    {item}
                  </li>
                ))}
              </List>
            );
          }
          if (/^[A-Z][a-z ]+:$/.test(block)) {
            return (
              <h3 key={block} className="pt-2 text-lg">
                {block.slice(0, -1)}
              </h3>
            );
          }
          if (lines.every((line) => /^[A-Z][a-z ]+: /.test(line))) {
            return (
              <dl key={block} className="grid grid-cols-[auto_1fr] gap-x-5 gap-y-1 pt-1">
                {lines.map((line) => {
                  const [name, ...value] = line.split(": ");
                  return (
                    <div key={line} className="contents">
                      <dt className="text-soft">{name}</dt>
                      <dd>{value.join(": ")}</dd>
                    </div>
                  );
                })}
              </dl>
            );
          }
          return <p key={block}>{block}</p>;
        })}
    </div>
  );
}
