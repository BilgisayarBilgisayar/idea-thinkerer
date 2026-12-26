// Does a value fit a shape of web/fixtures/SHAPES.json? The same as `problems` in v2/tests/webfixtures.py.

export interface Spec {
  readonly is: string;
  readonly list?: boolean;
  readonly map?: boolean;
  readonly null?: boolean;
  readonly optional?: boolean;
  readonly one_of?: readonly string[];
}

export type Shapes = Readonly<Record<string, Readonly<Record<string, Spec>>>>;

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

function fits(value: unknown, spec: Spec, place: string, shapes: Shapes, found: string[]): void {
  const kind = spec.is;
  if (kind === "unknown") return;
  if (kind in shapes) object(value, kind, place, shapes, found);
  else if (kind === "string" && typeof value !== "string") found.push(`${place}: should be words`);
  else if (kind === "number" && typeof value !== "number") found.push(`${place}: should be a number`);
  else if (kind === "boolean" && typeof value !== "boolean") found.push(`${place}: should be yes or no`);
  else if (spec.one_of !== undefined && !spec.one_of.includes(value as string)) found.push(`${place}: is none of ${spec.one_of.join(", ")}`);
}

function object(value: unknown, name: string, place: string, shapes: Shapes, found: string[]): void {
  const fields = shapes[name] ?? {};
  if (!isObject(value)) {
    found.push(`${place || name}: should be a ${name}`);
    return;
  }
  const inside = place === "" ? "" : `${place}.`;
  for (const [field, spec] of Object.entries(fields)) {
    const at = inside + field;
    if (!Object.hasOwn(value, field)) {
      if (spec.optional !== true) found.push(`${at}: is missing`);
      continue;
    }
    const got = value[field];
    if (got === null && (spec.null === true || spec.is === "unknown")) continue;
    if (spec.list === true) {
      if (!Array.isArray(got)) found.push(`${at}: should be a list`);
      else got.forEach((item, i) => fits(item, spec, `${at}[${i}]`, shapes, found));
    } else if (spec.map === true) {
      if (!isObject(got)) found.push(`${at}: should be a table`);
      else for (const [key, item] of Object.entries(got)) fits(item, spec, `${at}.${key}`, shapes, found);
    } else {
      fits(got, spec, at, shapes, found);
    }
  }
  for (const field of Object.keys(value)) if (!Object.hasOwn(fields, field)) found.push(`${inside}${field}: isn't a field of ${name}`);
}

/** What doesn't fit, each as "<place>: <words>". */
export function problems(value: unknown, type: string, shapes: Shapes): string[] {
  const found: string[] = [];
  object(value, type, "", shapes, found);
  return found;
}
