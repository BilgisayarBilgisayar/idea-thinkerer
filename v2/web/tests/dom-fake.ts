// The few parts of a browser that dom.ts and app.ts may use (S2 brief, step 72, rule 4), for the page tests.

export class FNode {
  nodeType: number;
  parentNode: FNode | null = null;
  childNodes: FNode[] = [];
  data = "";
  readonly doc: FDocument;
  constructor(doc: FDocument, type: number) {
    this.doc = doc;
    this.nodeType = type;
  }
  get firstChild(): FNode | null {
    return this.childNodes[0] ?? null;
  }
  get nextSibling(): FNode | null {
    const all = this.parentNode?.childNodes;
    return all === undefined ? null : all[all.indexOf(this) + 1] ?? null;
  }
  insertBefore(node: FNode, ref: FNode | null): FNode {
    if (node === ref) return node;
    node.parentNode?.removeChild(node);
    this.childNodes.splice(ref === null ? this.childNodes.length : this.childNodes.indexOf(ref), 0, node);
    node.parentNode = this;
    this.doc.moves++;
    // a ticked radio that comes in unticks the others of its form
    if (node instanceof FElement) for (const r of [node, ...all(node)]) if (r.type === "radio" && r.checked) r.checked = true;
    return node;
  }
  appendChild(node: FNode): FNode {
    return this.insertBefore(node, null);
  }
  removeChild(node: FNode): FNode {
    this.childNodes.splice(this.childNodes.indexOf(node), 1);
    node.parentNode = null;
    for (let f: FNode | null = this.doc.activeElement; f !== null; f = f.parentNode) if (f === node) this.doc.activeElement = null;
    return node;
  }
  get textContent(): string {
    return this.nodeType === 3 ? this.data : this.childNodes.map((c) => c.textContent).join("");
  }
  set textContent(value: string) {
    this.data = value;
  }
}

/** What a real box makes of a value: no "\r", a number or a date or nothing, one line. */
function shows(tag: string, type: string, value: string): string {
  if (tag === "TEXTAREA") return value.replace(/\r\n?/g, "\n");
  if (type === "number") return /^-?\d+(\.\d+)?$/.test(value) ? value : "";
  if (type === "date") return /^\d{4}-\d\d-\d\d$/.test(value) ? value : "";
  return ["hidden", "checkbox", "radio"].includes(type) ? value : value.replace(/[\r\n]/g, "");
}

export class FElement extends FNode {
  readonly tagName: string;
  readonly namespaceURI: string;
  readonly attributes = new Map<string, string>();
  readonly listeners = new Map<string, Set<(e: FEvent) => void>>();
  readonly styles = new Map<string, string>();
  typed: string | null = null;
  ticked: boolean | null = null;
  picked: FElement | null | undefined = undefined;           // a select's option; undefined: as the attributes say
  readonly validity = { badInput: false };                   // set by a test: a number or date only half typed
  readonly style = {
    setProperty: (name: string, value: string): void => void this.styles.set(name, value),
    removeProperty: (name: string): void => void this.styles.delete(name),
  };
  constructor(doc: FDocument, tag: string, ns?: string) {
    super(doc, 1);
    this.tagName = ns === undefined ? tag.toUpperCase() : tag;
    this.namespaceURI = ns ?? "http://www.w3.org/1999/xhtml";
  }
  getAttribute(name: string): string | null {
    return this.attributes.get(name) ?? null;
  }
  hasAttribute(name: string): boolean {
    return this.attributes.has(name);
  }
  setAttribute(name: string, value: string): void {
    this.attributes.set(name, value);
  }
  removeAttribute(name: string): void {
    this.attributes.delete(name);
  }
  addEventListener(type: string, fn: (e: FEvent) => void): void {
    const set = this.listeners.get(type) ?? new Set();
    this.listeners.set(type, set.add(fn));
  }
  removeEventListener(type: string, fn: (e: FEvent) => void): void {
    this.listeners.get(type)?.delete(fn);
  }
  get value(): string {
    if (this.tagName === "SELECT") {
      const options = byTag(this, "option");
      if (this.picked === null) return "";
      const by = this.picked !== undefined && options.includes(this.picked) ? this.picked
        : options.filter((o) => this.picked === undefined && o.hasAttribute("selected")).at(-1) ?? options.find((o) => !o.disabled);
      return by === undefined ? "" : by.getAttribute("value") ?? by.textContent;
    }
    return shows(this.tagName, this.type, this.typed ?? (this.tagName === "TEXTAREA" ? this.textContent : this.getAttribute("value") ?? ""));
  }
  set value(v: string) {
    this.validity.badInput = false;
    if (this.tagName === "SELECT") this.picked = byTag(this, "option").find((o) => (o.getAttribute("value") ?? o.textContent) === v) ?? null;
    else this.typed = v;
  }
  get checked(): boolean {
    return this.ticked ?? this.hasAttribute("checked");
  }
  set checked(v: boolean) {
    if (v && this.type === "radio") {
      let top: FNode = this;
      while (top.parentNode !== null && (top as FElement).tagName !== "FORM") top = top.parentNode;
      for (const other of all(top)) if (other.type === "radio" && other.name === this.name) other.ticked = false;
    }
    this.ticked = v;
  }
  get open(): boolean {
    return this.hasAttribute("open");
  }
  set open(v: boolean) {
    if (v) this.setAttribute("open", "");
    else this.removeAttribute("open");
  }
  get disabled(): boolean {
    return this.hasAttribute("disabled");
  }
  get hidden(): boolean {
    return this.hasAttribute("hidden");
  }
  set hidden(v: boolean) {
    if (v) this.setAttribute("hidden", "");
    else this.removeAttribute("hidden");
  }
  get name(): string {
    return this.getAttribute("name") ?? "";
  }
  get type(): string {
    return this.getAttribute("type") ?? (this.tagName === "BUTTON" ? "submit" : this.tagName === "TEXTAREA" ? "textarea" : "text");
  }
  get elements(): FElement[] {
    return all(this).filter((n) => ["INPUT", "TEXTAREA", "SELECT", "BUTTON"].includes(n.tagName));
  }
  reset(): void {
    for (const box of this.elements) {
      if (box.type !== "hidden") {
        box.typed = null;
        box.ticked = null;
        box.picked = undefined;
      }
    }
  }
  focus(): void {
    this.doc.activeElement = this;
  }
}

export interface FEvent {
  readonly type: string;
  readonly target: FNode;
  defaultPrevented: boolean;
  preventDefault(): void;
  readonly button: number;
  readonly ctrlKey: boolean;
  readonly metaKey: boolean;
  readonly shiftKey: boolean;
  readonly altKey: boolean;
  readonly submitter: FElement | null;
}

export class FDocument {
  activeElement: FElement | null = null;
  moves = 0;
  createTextNode(data: string): FNode {
    const node = new FNode(this, 3);
    node.data = data;
    return node;
  }
  createElement(tag: string): FElement {
    return new FElement(this, tag);
  }
  createElementNS(ns: string, tag: string): FElement {
    return new FElement(this, tag, ns);
  }
}

export function all(node: FNode): FElement[] {
  return node.childNodes.flatMap((c) => (c instanceof FElement ? [c, ...all(c)] : []));
}

export function newPage(): { doc: FDocument; host: FElement; dom: Document; element: Element } {
  const doc = new FDocument();
  const host = doc.createElement("main");
  return { doc, host, dom: doc as unknown as Document, element: host as unknown as Element };
}

export const byName = (host: FNode, name: string): FElement => all(host).find((n) => n.getAttribute("name") === name) as FElement;
export const byTag = (host: FNode, tag: string): FElement[] => all(host).filter((n) => n.tagName.toLowerCase() === tag);

export async function settle(): Promise<void> {
  for (let i = 0; i < 40; i++) await Promise.resolve();
  await new Promise<void>((done) => setTimeout(done, 0));
}

export async function fire(target: FElement, type: string, more: Partial<FEvent> = {}): Promise<FEvent> {
  const event: FEvent = {
    type, target, defaultPrevented: false, button: 0, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false, submitter: null,
    preventDefault() {
      event.defaultPrevented = true;
    },
    ...more,
  };
  for (let n: FNode | null = target; n !== null; n = n.parentNode) {
    if (n instanceof FElement) for (const fn of n.listeners.get(type) ?? []) fn(event);
  }
  await settle();
  return event;
}
