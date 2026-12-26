// The looks of the map: what one is, what the stage gives it, and the table they register themselves in.
// A look that isn't there, or throws, is the plain one (the stage sees to it).
export const LOOKS = [["board", "Board colours"], ["calm", "Rooms colours"], ["palace", "Mind palace"]];
export const DEFAULT_LOOK = "board";
const made = new Map();
export function register(name, make) {
    made.set(name, make);
}
export function lookNamed(name) {
    return made.get(name);
}
