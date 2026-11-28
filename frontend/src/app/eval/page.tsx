import { PRODUCT_NAME } from "@/lib/product";
import Link from "next/link";
import { EvalBenchmark } from "@/components/eval/EvalBenchmark";

export const metadata = { title: `Eval · ${PRODUCT_NAME}` };

export default function EvalPage() {
  return (
    <div className="flex min-h-full flex-1 flex-col">
      <header className="sticky top-0 z-20 border-b border-zinc bg-ivory">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-3 px-5 py-3">
          <Link href="/desk" className="text-[1.25rem] font-semibold tracking-[-0.03em]">
            {PRODUCT_NAME}
          </Link>
          <Link href="/desk" className="text-fine-print underline underline-offset-2">
            Back to the desk
          </Link>
        </div>
      </header>
      <main className="flex-1 tabular">
        <EvalBenchmark />
      </main>
      <footer className="border-t border-zinc px-5 py-3 text-center text-fine-print text-muted-fg">
        A candidate&apos;s prototype on synthetic data; not a Clarity product. It suggests buyers to a rep and never sends anything or gives investment advice.
      </footer>
    </div>
  );
}
