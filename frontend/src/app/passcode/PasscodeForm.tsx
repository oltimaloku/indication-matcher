"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { API_BASE } from "@/lib/api";
import { Button, Wordmark } from "@/components/ui";

// The passcode screen. The real check is on the server (contract in
// docs/handovers/n-presentation.md):
//   GET  /api/auth             -> { required: boolean, ok: boolean }
//   POST /api/auth {passcode}  -> 200 and a session cookie, or 401
// When the backend is unreachable, or no passcode is required, or the cookie is already
// good, the screen steps aside and opens the welcome. No passcode is ever in this code.

const NEXT = "/welcome";

type State = "checking" | "ask" | "sending" | "wrong" | "locked" | "error";

export function PasscodeForm() {
  const router = useRouter();
  const [state, setState] = useState<State>("checking");
  const [passcode, setPasscode] = useState("");

  useEffect(() => {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 2500);
    fetch(`${API_BASE}/api/auth`, { credentials: "include", signal: ctrl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((a: { required?: boolean; ok?: boolean }) => {
        if (!a.required || a.ok) router.replace(NEXT);
        else setState("ask");
      })
      .catch(() => router.replace(NEXT))
      .finally(() => clearTimeout(timer));
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [router]);

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (!passcode.trim()) return;
    setState("sending");
    try {
      const r = await fetch(`${API_BASE}/api/auth`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ passcode }),
      });
      if (r.ok) router.replace(NEXT);
      else if (r.status === 401) {
        setState("wrong");
        setPasscode("");
      } else if (r.status === 429) setState("locked");
      else setState("error");
    } catch {
      setState("error");
    }
  }

  if (state === "checking") {
    return <p className="font-mono text-label text-muted-fg uppercase">Opening…</p>;
  }

  return (
    <form onSubmit={submit} className="flex w-full max-w-[360px] flex-col gap-6">
      <Wordmark className="text-[3rem]! leading-none!" />
      <div className="flex flex-col gap-2">
        <label htmlFor="passcode" className="font-mono text-label text-foreground uppercase">
          Passcode
        </label>
        <input
          id="passcode"
          type="password"
          autoComplete="current-password"
          autoFocus
          value={passcode}
          onChange={(e) => {
            setPasscode(e.target.value);
            if (state === "wrong" || state === "locked" || state === "error") setState("ask");
          }}
          aria-invalid={state === "wrong"}
          aria-describedby="passcode-note"
          className="h-10 rounded-xs border border-input bg-background px-3 font-mono text-data text-foreground outline-none hover:bg-input-hover focus-visible:ring-[3px] focus-visible:ring-focus-ring"
        />
        <p id="passcode-note" role="status" className="min-h-[1.2em] text-fine-print text-mid-black">
          {state === "wrong"
            ? "That passcode is not right. Try again."
            : state === "locked"
              ? "Too many wrong tries. Wait ten minutes, then try again."
              : state === "error"
              ? "The server did not answer. Try again in a moment."
              : "The passcode came with the link."}
        </p>
      </div>
      <Button type="submit" size="lg" arrow disabled={state === "sending"} className="self-start">
        {state === "sending" ? "Checking" : "Enter"}
      </Button>
      <p className="text-fine-print text-muted-fg">A prototype for Clarity&apos;s AI Builder take-home. Synthetic data. Not a Clarity product.</p>
    </form>
  );
}
