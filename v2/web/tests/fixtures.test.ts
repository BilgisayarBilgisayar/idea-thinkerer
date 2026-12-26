import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { problems, type Shapes } from "./shapes.ts";

const TYPES: Readonly<Record<string, string>> = { answer: "Answer", live: "Live", problem: "Problem", map: "MapView" };
const folder = new URL("../fixtures/", import.meta.url);
const read = (name: string): unknown => JSON.parse(readFileSync(new URL(name, folder), "utf8"));

test("fixtures: every one fits its shape", () => {
  const shapes = read("SHAPES.json") as Shapes;
  const names = readdirSync(folder).filter((n) => n.endsWith(".json") && n !== "SHAPES.json" && n !== "ROUTES.json");
  assert.ok(names.length >= 4);
  for (const name of names) {
    const type = TYPES[name.split("-")[0] ?? ""];
    assert.ok(type !== undefined && type in shapes, name);
    assert.deepEqual(problems(read(name), type, shapes), [], name);
  }
});

test("fixtures: a value that doesn't fit is named with its place", () => {
  const shapes: Shapes = { A: { n: { is: "number" }, list: { is: "B", list: true } }, B: { w: { is: "string" } } };
  assert.deepEqual(problems({ n: true, list: [{ w: "x" }, {}], more: 1 }, "A", shapes).map((p) => p.split(":")[0]), ["n", "list[1].w", "more"]);
});
