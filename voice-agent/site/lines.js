export const DRINKS = {
  latte: /\blatt?e\b/,
  cappuccino: /\bcap+u+c+h?ino\b/,
  mocha: /\bmo(c|k|cc)h?a\b/,
  americano: /\bamericano\b/,
};
export const SIZES = { small: /\bsmall\b/, medium: /\b(medium|regular)\b/, large: /\b(large|big)\b/ };
export const DONE = /\b(that'?s (all|it)|that is (all|it)|nothing else|no thanks|i'?m done|done)\b/;

export const LINES = {
  greet: 'Hi, welcome to Juniper. What can I get you?',
  ask_size: 'Sure. What size? Small, medium, or large?',
  ask_drink: 'Which drink? We have latte, cappuccino, mocha, and americano.',
  nomatch: "Sorry, I didn't catch that. What can I get you?",
  empty_done: "You haven't ordered anything yet. What can I get you?",
  done: "Great, your order is in. It'll be ready in about three minutes.",
};
for (const s of Object.keys(SIZES)) for (const d of Object.keys(DRINKS)) {
  LINES[`confirm_${s}_${d}`] = `One ${s} ${d}. Anything else?`;
}
