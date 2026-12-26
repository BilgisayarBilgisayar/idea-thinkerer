// The table of pages. Step 73 fills it; a page's own code is loaded when it is needed (`import()`).

import type { Page } from "./app.ts";
import type { Child } from "./dom.ts";

export const pages: Partial<Record<string, Page>> = {};
export const side: { draw(side: unknown): Child } | null = null;       // the side panel: step 63
