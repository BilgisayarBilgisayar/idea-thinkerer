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

export interface Live {
  readonly live: string;
  readonly theme: "day" | "night";
}

export interface Problem {
  readonly error: string;
  readonly why: string;
}
