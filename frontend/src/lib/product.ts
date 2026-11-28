// The product's visible name, in one place. Change it here to rename every title and header.
// Package names, the MCP server name and file names keep the old name on purpose.

export const PRODUCT_NAME = "Indication Matcher";

/** One plain line under the name. */
export const PRODUCT_LINE = "Matches sell indications to buyers, and buyers to open sell indications.";

/** A page title: "The desk · Indication Matcher (prototype)". */
export const pageTitle = (page?: string) => `${page ? `${page} · ` : ""}${PRODUCT_NAME} (prototype)`;

/** The public code. The last page links to it. */
export const REPO_URL = "https://github.com/oltimaloku/indication-matcher";
export const REPO_NAME = "oltimaloku/indication-matcher";
