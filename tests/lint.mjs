// Static gates for panel/ (bounded-home-agents notes in the private home repo): ES2018 parse, Safari 12.1 deny-list, size and dependency budget.
// The limits here are hard: only a human raises them (the builder may not edit tools/panel/).
import { readFileSync, readdirSync } from 'node:fs';
import { parse } from 'acorn';

// PANEL_DIR: check a builder's worktree with these (trusted) gates
const DIR = process.env.PANEL_DIR ? new URL('file://' + process.env.PANEL_DIR.replace(/\/?$/, '/')) : new URL('../panel/', import.meta.url);
const MAX_BYTES = 60000;          // index.html was ~45 KB with telemetry (2026-11-21)
const html = readFileSync(new URL('index.html', DIR), 'utf8');
const fail = [];

const files = readdirSync(DIR).filter((f) => !f.startsWith('.'));
if (files.sort().join() !== 'index.html,muutokset.json') fail.push('panel/ must hold only index.html and muutokset.json, found: ' + files.join(', '));
// release notes: Finnish, newest first, one entry per release; the panel shows them behind ⓘ
try {
  const notes = JSON.parse(readFileSync(new URL('muutokset.json', DIR), 'utf8'));
  if (!Array.isArray(notes) || !notes.length) throw new Error('want a non-empty list');
  notes.forEach((n, i) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(n.pvm) || typeof n.teksti !== 'string' || !n.teksti.trim() || n.teksti.length > 400)
      throw new Error(`entry ${i}: want {pvm: YYYY-MM-DD, teksti: 1-400 chars}`);
    if (i && n.pvm > notes[i - 1].pvm) throw new Error('newest entry must come first');
  });
} catch (e) { fail.push('muutokset.json: ' + e.message); }
if (html.length > MAX_BYTES) fail.push(`index.html is ${html.length} bytes, budget ${MAX_BYTES}`);

const scripts = [...html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)];
if (scripts.length !== 1 || scripts[0][1].trim()) fail.push('exactly one inline <script> without attributes');
const js = scripts.length ? scripts[0][2] : '';
const css = (html.match(/<style>([\s\S]*?)<\/style>/) || ['', ''])[1];
try { parse(js, { ecmaVersion: 2018, sourceType: 'script' }); }
catch (e) { fail.push('not ES2018 (Safari 12.1): ' + e.message); }

// things Safari 12.1 lacks that still parse as ES2018 or are CSS; [regex, what, where]
const DENY = [
  [/\.replaceAll\(/, 'String.replaceAll (Safari 13.1)', js], [/\.at\(-?\d/, 'Array/String .at() (15.4)', js],
  [/\bstructuredClone\b/, 'structuredClone (15.4)', js], [/\.matchAll\(/, 'matchAll (13)', js],
  [/\ballSettled\b/, 'Promise.allSettled (13)', js], [/\bPromise\.any\b/, 'Promise.any (14)', js],
  [/\bfindLast(Index)?\(/, 'findLast (15.4)', js], [/\bObject\.hasOwn\b/, 'Object.hasOwn (15.4)', js],
  [/\bResizeObserver\b/, 'ResizeObserver (13.1)', js], [/\brequestIdleCallback\b/, 'requestIdleCallback (none)', js],
  [/\bBigInt\b|\d+n\b/, 'BigInt (14)', js], [/\.to(Sorted|Reversed|Spliced)\(/, 'change-by-copy arrays (16)', js],
  [/\bIntl\.(RelativeTimeFormat|ListFormat|Segmenter)\b/, 'newer Intl APIs', js], [/\bnavigator\.clipboard\b/, 'clipboard API (13.1)', js],
  [/\bimport\s*\(/, 'dynamic import', js], [/\bWeakRef\b|\bFinalizationRegistry\b/, 'WeakRef (14.1)', js],
  [/(^|[;{\s])gap\s*:/m, 'flex/grid `gap` (use grid-gap; flex gap is 14.1)', css + js],
  [/aspect-ratio/, 'aspect-ratio (15)', css + js], [/(^|[;{\s'"])inset\s*:/m, 'inset (14.1)', css + js],
  [/:(is|where|has|focus-visible)\(/, ':is/:where/:has (14+)', css], [/\bclamp\(/, 'clamp() (13.1)', css + js],
  [/@container|\bcolor-mix\(|\blab\(|\blch\(/, 'container queries / new colour functions', css],
  [/\bdvh\b|\bsvh\b|\blvh\b/, 'dynamic viewport units (15.4)', css + js],
];
if (css.split('}').some((r) => /position\s*:\s*sticky/.test(r) && !/-webkit-sticky/.test(r))) fail.push('Safari 12.1 needs position:-webkit-sticky');
for (const [re, what, where] of DENY) if (re.test(where)) fail.push('Safari 12.1 lacks ' + what);

// no external dependency, no framework: nothing may load from another origin
const ext = html.match(/(src|href)\s*=\s*["']?(https?:)?\/\/|@import|\bfetch\(\s*['"]https?:|new WebSocket\(\s*['"]wss?:/g);
if (ext) fail.push('external dependency: ' + ext.join(', '));

if (fail.length) { console.error('PANEL LINT FAILED\n- ' + fail.join('\n- ')); process.exit(1); }
console.log(`panel lint ok (${html.length} bytes, ES2018, Safari 12.1 deny-list, no external deps)`);
