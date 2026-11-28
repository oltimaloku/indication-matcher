"use client";

import { useEffect } from "react";
import { authState } from "@/lib/api";

/**
 * Hosted only: a visitor with no session goes to the passcode screen first. The pages themselves are
 * static and public; the server checks the passcode, and this only sends people the right way round.
 * It redirects only on a definite "required and not signed in". If the check fails or no passcode is
 * set (local use), nothing happens, so the passcode screen (which steps aside on failure) cannot loop.
 */
export function AuthGuard() {
  useEffect(() => {
    let alive = true;
    authState().then((a) => {
      if (alive && a?.required && !a.ok) window.location.replace("/passcode");
    });
    return () => {
      alive = false;
    };
  }, []);
  return null;
}
