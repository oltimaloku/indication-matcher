// The demo CRM: two synthetic clients. The source is backend/data/crm.json; scripts/sync-data.mjs
// copies it to public/data/crm.json so the replay can find a client with no backend.

import type { ApiClient } from "@/lib/api";

export interface CrmSale {
  when: string;
  what: string;
  outcome: string;
  detail: string;
}

export interface CrmContact {
  when: string;
  who: string;
  text: string;
}

export interface CrmClient {
  id: string;
  name: string;
  firstName: string;
  /** The scenario whose message is this client's last email. */
  scenarioId: string;
  issuer: string;
  about: string;
  owner: string;
  alsoWorkedWith: string;
  prefers: string;
  kyc: string;
  lastEmailDate: string;
  sales: CrmSale[];
  contacts: CrmContact[];
  holdings: { issuer: string; what: string }[];
  /** What the client's history says about a share type the message leaves out, if anything. */
  shareTypeHint?: string;
}

export async function loadCrm(): Promise<ApiClient[]> {
  const r = await fetch("/data/crm.json");
  return ((await r.json()) as { clients: ApiClient[] }).clients;
}

/** Like the agent's `search_crm`: a client whose full name, first or last name, or issuer is in the rep's words. */
export function searchCrm(clients: ApiClient[], text: string): ApiClient | null {
  const t = text.toLowerCase();
  const has = (w: string) => new RegExp(`\\b${w.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`).test(t);
  return (
    clients.find((c) => has(c.name)) ??
    clients.find((c) => has(c.first_name) || has(c.name.split(" ").slice(-1)[0])) ??
    clients.find((c) => has(c.issuer)) ??
    null
  );
}

/** The two clients in the demo CRM and the starting prompt for each (the "Try" lines). */
export const DEMO_CLIENTS = [
  {
    name: "Elena Varga",
    issuer: "OpenAI",
    opening: "I've got a client, Elena Varga, who wants to sell some of her OpenAI shares. Can you find me buyers?",
  },
  {
    name: "Marta Lindqvist",
    issuer: "Anthropic",
    opening: "Marta Lindqvist wants to sell her Anthropic fund units. Who should I call?",
  },
] as const;

/** The third starting prompt: start from a buyer and look across the open sell indications. */
export const BUYER_FIRST_OPENING = "Halvard Peak has $2M for AI names. What do we have for them?";
