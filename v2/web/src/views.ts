// Written by v2/tests/webfixtures.py from the Python view types. Don't change it by hand.

export interface Answer {
  readonly page: string;
  readonly view: unknown;
  readonly side: unknown;
  readonly live: string;
  readonly theme: "day" | "night";
  readonly token: string;
  readonly notice: string | null;
  readonly go: string | null;
}

export interface Count {
  readonly done: number;
  readonly total: number;
}

export interface Live {
  readonly live: string;
  readonly theme: "day" | "night";
}

export interface MapButton {
  readonly label: string;
  readonly action: string;
  readonly target: string;
  readonly fields: Readonly<Record<string, unknown>>;
}

export interface MapConnection {
  readonly a: string;
  readonly b: string;
  readonly label: string;
  readonly note: string;
  readonly both: boolean;
}

export interface MapDraft {
  readonly changes: readonly string[];
  readonly after: string;
  readonly busy: boolean;
}

export interface MapExtra {
  readonly title: string;
  readonly text: string;
  readonly items?: readonly MapExtraItem[];
}

export interface MapExtraItem {
  readonly text: string;
  readonly note?: string;
  readonly button?: MapButton;
}

export interface MapPart {
  readonly id: string;
  readonly name: string;
  readonly line: string;
  readonly note: string;
  readonly code: readonly string[];
  readonly parent: string;
  readonly children: readonly string[];
  readonly depth: number;
  readonly hue: string;
  readonly own: string;
  readonly done: number;
  readonly total: number;
  readonly steps: readonly MapStep[];
  readonly extra: readonly MapExtra[];
}

export interface MapStep {
  readonly n: number;
  readonly title: string;
  readonly optional: boolean;
  readonly done: boolean;
  readonly own: boolean;
  readonly part: string;
}

export interface MapView {
  readonly kind: "build" | "project" | "rough";
  readonly target: string;
  readonly title: string;
  readonly subtitle: string;
  readonly top: readonly string[];
  readonly parts: readonly MapPart[];
  readonly connections: readonly MapConnection[];
  readonly whole: Count;
  readonly loose: readonly MapStep[];
  readonly look: "board" | "calm" | "palace";
  readonly editable: boolean;
  readonly draft: MapDraft | null;
  readonly text: string;
  readonly h: string;
  readonly problems: readonly string[];
}

export interface Problem {
  readonly error: string;
  readonly why: string;
}
