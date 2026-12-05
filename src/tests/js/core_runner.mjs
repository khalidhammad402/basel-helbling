import { readFileSync } from 'node:fs';
import * as core from '../../frontend/core.js';
import { classifyRatios } from '../../frontend/faceshape.js';

const { options, calls } = JSON.parse(readFileSync(0, 'utf8'));
const fill = (value) => (value === '$options' ? options : value);

const special = {
  shuffleAttempts(count) {
    const orders = [];
    for (let i = 0; i < count; i += 1) orders.push(core.shuffleOrder(options, orders[i - 1]));
    return orders;
  },
  history(initial, steps) {
    const history = core.createHistory(initial);
    return steps.map(([name, arg]) => {
      const out = history[name](arg);
      return { out: out ?? null, current: history.current, canUndo: history.canUndo, canRedo: history.canRedo };
    });
  },
  classifyRatios,
  surpriseRun(start, presses) {
    const runs = [];
    let draft = start;
    for (let i = 0; i < presses; i += 1) {
      const next = core.randomise(draft, options, undefined, Math.random, start);
      runs.push({ stars: core.disguiseScore(next, start, options), same: JSON.stringify(next) === JSON.stringify(draft), draft: next });
      draft = next;
    }
    return runs;
  },
};

const results = calls.map(([name, ...args]) => {
  const fn = special[name] ?? core[name];
  return fn(...args.map(fill)) ?? null;
});
process.stdout.write(JSON.stringify(results));
