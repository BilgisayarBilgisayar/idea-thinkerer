// The table of pages. Step 73 fills it (step 77 added the app page's map); a page's own code is loaded when it is
// needed (`import()`).
import { appPage } from "./pages/app.js";
export const pages = { app: appPage };
export const side = null; // the side panel: step 63
