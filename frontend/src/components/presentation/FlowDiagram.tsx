import { cx } from "@/components/ui";

// One run, top to bottom: a box per step, joined by arrows, with the one loop at the end.
// Plain HTML and CSS with tokens, so it reads at phone width and in a screen reader as a list.

type Who = "Rep" | "Claude" | "Clairic" | "Clef-flash" | "Code" | "Clef";

const STEPS: { who: Who; text: string }[] = [
  { who: "Rep", text: "Names a client or a buyer, in plain words." },
  { who: "Claude", text: "Finds the client in the CRM and reads the client's last email." },
  { who: "Clairic", text: "Reads the sell indication from the email: issuer, price, shares, share type and more." },
  { who: "Code", text: "Hard rules remove the buyers who cannot take part: not eligible, or on the exclusion list." },
  { who: "Clef-flash", text: "Answers six questions about the notes of each remaining buyer. This is the filter." },
  { who: "Claude", text: "Reads the full notes of the short list that passes the filter. Answers the same six questions, each with a quote. Code checks every quote." },
  { who: "Code", text: "Scores each buyer out of 100, gives each buyer a status, and splits the shares." },
  { who: "Claude", text: "Asks the rep when one fact can change a status. Writes an introduction for each buyer to call." },
  { who: "Clef", text: "Checks each draft for advice, forecasts and the seller's name." },
  { who: "Rep", text: "Reads the report, approves the drafts, and makes the calls." },
];

/** The index of the step the loop goes back to. */
const LOOP_TO = 6;

function Box({ who, text }: { who: Who; text: string }) {
  const model = who === "Clairic" || who === "Clef-flash" || who === "Clef";
  return (
    <div
      className={cx(
        "flex flex-col gap-1 rounded-xs border px-4 py-3 sm:flex-row sm:items-baseline sm:gap-4",
        who === "Rep" ? "border-onyx bg-parchment" : who === "Code" ? "border-onyx bg-background" : "border-zinc bg-background",
      )}
    >
      <span className={cx("w-24 shrink-0 font-mono text-label uppercase", model ? "text-cobalt-bg" : "text-foreground")}>{who}</span>
      <span className="text-body leading-[1.45] text-foreground">{text}</span>
    </div>
  );
}

function Arrow() {
  return (
    <div aria-hidden="true" className="flex h-7 justify-center">
      <svg width="12" height="28" viewBox="0 0 12 28" className="text-nickel">
        <path d="M6 0v24M1.5 19.5 6 25l4.5-5.5" stroke="currentColor" strokeWidth="1.25" fill="none" />
      </svg>
    </div>
  );
}

export function FlowDiagram() {
  const head = STEPS.slice(0, LOOP_TO);
  const loop = STEPS.slice(LOOP_TO);
  return (
    <figure className="my-2">
      <ol className="flex flex-col" aria-label="One run, step by step">
        {head.map((s, i) => (
          <li key={i}>
            <Box {...s} />
            <Arrow />
          </li>
        ))}
        <li>
          {/* The loop: a bracket on the right joins the last box back to the scoring step. */}
          <div className="relative pr-14 sm:pr-24">
            <ol className="flex flex-col">
              {loop.map((s, i) => (
                <li key={i}>
                  <Box {...s} />
                  {i < loop.length - 1 ? <Arrow /> : null}
                </li>
              ))}
            </ol>
            <div aria-hidden="true" className="absolute top-6 right-3 bottom-6 w-8 rounded-r-xs border-y border-r border-dashed border-onyx sm:right-6 sm:w-14" />
            <svg aria-hidden="true" width="10" height="10" viewBox="0 0 10 10" className="absolute top-[calc(1.5rem-5px)] right-[calc(2.75rem-1px)] text-onyx sm:right-[calc(5rem-1px)]">
              <path d="M10 0 3 5l7 5" stroke="currentColor" strokeWidth="1.25" fill="none" />
            </svg>
          </div>
        </li>
      </ol>
      <figcaption className="mt-4 flex items-start gap-2 text-fine-print text-mid-black">
        <span aria-hidden="true" className="mt-1.5 inline-block w-5 shrink-0 border-t border-dashed border-onyx" />
        <span>
          The loop: an answer, a fact or a call outcome from the rep runs the rules again. From a buyer, the same steps run for each open sell
          indication.
        </span>
      </figcaption>
    </figure>
  );
}
