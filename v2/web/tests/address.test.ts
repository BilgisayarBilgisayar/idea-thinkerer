import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { address, viewUrl } from "../src/address.ts";

interface Case { readonly url: string; readonly page: string | null; readonly query: Record<string, string> }

test("addresses: the shared table", () => {
  const cases = JSON.parse(readFileSync(new URL("../fixtures/ROUTES.json", import.meta.url), "utf8")) as Case[];
  assert.ok(cases.length > 30);
  for (const c of cases) {
    const found = address(c.url);
    assert.deepEqual(found === null ? null : { page: found.page, query: { ...found.query } }, c.page === null ? null : { page: c.page, query: c.query }, c.url);
  }
});

test("addresses: what to ask for", () => {
  const at = address("/app/a%20b%26?tab=map&in=x%3Dy");
  assert.ok(at !== null);
  assert.equal(viewUrl(at), "/api/view/app?name=a%20b%26&tab=map&in=x%3Dy");
});
