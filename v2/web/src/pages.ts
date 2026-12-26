// The table of pages. Step 73 fills it (step 77 added the app page's map); a page's own code is loaded when it is
// needed (`import()`).

import type { Page } from "./app.ts";
import type { Child } from "./dom.ts";
import { appPage } from "./pages/app.ts";

export const pages: Partial<Record<string, Page>> = { app: appPage };
export const side: { draw(side: unknown): Child } | null = null;       // the side panel: step 63
