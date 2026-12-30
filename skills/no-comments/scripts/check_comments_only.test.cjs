const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { test } = require('node:test');

const script = path.join(__dirname, 'check_comments_only.cjs');
const modules = path.dirname(path.dirname(require.resolve('typescript/package.json')));

function run(before, after, { name = 'a.tsx', flags = [], absolute = false } = {}) {
  const dir = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'nc-')));
  fs.symlinkSync(modules, path.join(dir, 'node_modules'), 'junction');
  fs.mkdirSync(path.join(dir, 'saved'));
  fs.writeFileSync(path.join(dir, 'saved', name), before);
  fs.writeFileSync(path.join(dir, name), after);
  const file = absolute ? path.join(dir, name) : name;
  return spawnSync(process.execPath, [script, '--before', 'saved', ...flags, file], { cwd: dir }).status;
}
const js = { name: 'a.js' };

test('removed comments pass, JSDoc and JSX comments included', () => {
  const before = '/** Adds. */\nexport const add = (a: number) => a + 1; // one\nexport const V = () => (\n  <p>\n    {/* label */}\n    Total {add(1)}\n  </p>\n);\n/** end */\n';
  const after = 'export const add = (a: number) => a + 1;\nexport const V = () => (\n  <p>\n    Total {add(1)}\n  </p>\n);\n';
  assert.equal(run(before, after), 0);
  assert.equal(run(before, after, { absolute: true }), 0);
});

test('JSX whitespace is compared as React renders it', () => {
  assert.equal(run('const v = <p>foo{/* c */}bar</p>;\n', 'const v = <p>foobar</p>;\n'), 0);
  assert.equal(run('const v = (\n  <p>\n    foo\n    {/* c */}\n    bar\n  </p>\n);\n', 'const v = (\n  <p>\n    foo\n\n    bar\n  </p>\n);\n'), 1);
  assert.equal(run('const v = <p><b>a</b> <i>b</i></p>;\n', 'const v = <p><b>a</b><i>b</i></p>;\n'), 1);
});

test('changed code fails', () => {
  assert.equal(run("const u = 'http://x.test/a';\n", "const u = 'http:';\n", js), 1);
  assert.equal(run('function f() {\n  return /*\n  */ 1;\n}\n', 'function f() {\n  return 1;\n}\n', js), 1);
});

test('a removed, shortened or moved directive or TODO fails', () => {
  const directive = '// eslint-disable-next-line no-console\nconsole.log(1);\n';
  assert.equal(run(directive, 'console.log(1);\n', js), 1);
  assert.equal(run(directive, '// eslint-disable-next-line\nconsole.log(1);\n', js), 1);
  assert.equal(run('// TODO: a\n//  more\na();\nb();\n', '// TODO: a\na();\nb();\n', js), 1);
  assert.equal(run('// TODO: a\na();\nb();\n', 'a();\n// TODO: a\nb();\n', js), 1);
  assert.equal(run('/** @jsxImportSource @emotion/react */\nconst a = 1;\n', 'const a = 1;\n'), 1);
});

test('JSDoc types stay in checked JavaScript', () => {
  const typed = '/** @type {number} */\nlet n;\n';
  assert.equal(run(typed, 'let n;\n', js), 0);
  assert.equal(run(`// @ts-check\n${typed}`, '// @ts-check\nlet n;\n', js), 1);
  assert.equal(run(typed, 'let n;\n', { ...js, flags: ['--check-js'] }), 1);
});
