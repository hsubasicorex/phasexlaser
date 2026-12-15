/* Does the real assets/phasex.js fill the manufacturer box from the URL?
 *
 * The gate next door asserts the shape of the alias statement. This asserts the
 * behaviour: the actual file is executed against a stub DOM, once per query
 * string, and the value that lands in the manufacturer field is read back.
 *
 * A stub rather than a framework, because the thing under test is one branch
 * and a stub small enough to read is a better witness than jsdom.
 *
 *     node tools/intake_prefill_test.mjs
 */
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SRC = readFileSync(join(ROOT, 'assets', 'phasex.js'), 'utf8');

let failures = 0;
function check(name, ok, detail) {
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  ' + detail : ''}`);
  if (!ok) failures++;
}

/* The smallest DOM the intake block will run against. Only the fields the
   query-string branch touches have to behave like real inputs. */
function run(search, { mfrPreset = '' } = {}) {
  const el = (id) => ({
    id, value: id === 'mfr' ? mfrPreset : '', options: [], selectedIndex: -1,
    readOnly: false, files: [], addEventListener() {}, setAttribute() {},
    removeAttribute() {}, querySelectorAll: () => [], get parentNode() { return null; },
  });
  /* Only the ids the intake page actually carries. Every other id returns
     null, the way a real intake page does - otherwise the unrelated blocks in
     phasex.js (the brand list, the nav) find elements that are not there and
     throw before the intake block ever runs. */
  const INTAKE_IDS = new Set([
    'intakeForm', 'etype', 'mfr', 'model', 'serial', 'noMachine', 'symptoms',
    'email', 'files', 'files2', 'files3', 'partNo', 'partQty', 'partFor',
    'name', 'org', 'city', 'phone', 'urgency', 'history', 'deadline',
    'maintPref', 'maintWindow', 'fleet', 'filesErr', 'formErr',
    'symptomsHint', 'maintBlock', 'partsBlock',
  ]);
  const nodes = {};
  const get = (id) => (INTAKE_IDS.has(id) ? (nodes[id] ||= el(id)) : null);

  const form = {
    addEventListener() {},
    querySelectorAll: () => [],
  };

  const sandbox = {
    console: { log() {}, warn() {}, error() {} },
    PXT: (_k, fallback) => fallback,
    URLSearchParams,
    document: {
      getElementById: (id) => (id === 'intakeForm' ? form : get(id)),
      querySelectorAll: () => [],
      querySelector: () => null,
      addEventListener() {},
      documentElement: { style: {}, classList: { add() {}, remove() {} } },
      body: { classList: { add() {}, remove() {} } },
    },
    window: {
      location: { search, hash: '', pathname: '/scientific-laser-repair/intake/' },
      matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
      addEventListener() {},
      URLSearchParams,
    },
    navigator: { connection: null, userAgent: 'test' },
    localStorage: { getItem: () => null, setItem() {} },
    setTimeout, clearTimeout, requestAnimationFrame: (f) => f(),
  };
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  try {
    vm.runInContext(SRC, sandbox);
  } catch (e) {
    return { mfr: null, model: null, error: `${e.constructor.name}: ${e.message}` };
  }
  return { mfr: get('mfr').value, model: get('model').value };
}

console.log('-- the new link shape --');
let r = run('?sector=packaging&manufacturer=Preco');
check('?manufacturer=Preco fills the manufacturer field',
  r.mfr === 'Preco', `got ${JSON.stringify(r.mfr)}`);

console.log('\n-- the older links, which must keep working --');
r = run('?brand=raycus');
check('?brand=raycus fills the manufacturer field through the alias',
  r.mfr === 'raycus', `got ${JSON.stringify(r.mfr)}`);

r = run('?brand=gw-lasertech');
check('?brand=gw-lasertech fills the manufacturer field',
  r.mfr === 'gw-lasertech', `got ${JSON.stringify(r.mfr)}`);

console.log('\n-- precedence and non-interference --');
r = run('?manufacturer=Preco&brand=raycus');
check('an explicit manufacturer wins over brand',
  r.mfr === 'Preco', `got ${JSON.stringify(r.mfr)}`);

r = run('?brand=raycus', { mfrPreset: 'Typed by the visitor' });
check('a value already in the box is not overwritten',
  r.mfr === 'Typed by the visitor', `got ${JSON.stringify(r.mfr)}`);

r = run('?manufacturer=Preco&model=FireFly');
check('model still fills alongside manufacturer',
  r.mfr === 'Preco' && r.model === 'FireFly',
  `got ${JSON.stringify(r)}`);

r = run('');
check('no query leaves the form empty', r.mfr === '', `got ${JSON.stringify(r.mfr)}`);

console.log(`\n${failures} failure(s)`);
process.exit(failures ? 1 : 0);
