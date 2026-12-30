#!/usr/bin/env node
// Exits 0 when the named files differ from their saved copies in comments and layout only.
// 1: code or a kept comment changed. 2: something could not be checked.
const fs = require('node:fs');
const path = require('node:path');
const { createRequire } = require('node:module');

const TODO = /\b(?:TODO|FIXME)\b/;
const TOOL = /SPDX-|Copyright|DO NOT EDIT|sourceMappingURL|eslint[- ]|^\/\*\s*globals?\s|@ts-\w|prettier-ignore|biome-ignore|(?:istanbul|c8|v8) ignore|@vite-ignore|webpack[A-Z]\w+|[#@]__PURE__|^\/\/\/\s*<|@license|@preserve|@flow\b|@jsx|@(?:jest|vitest)-environment/;
const TYPES = /@(?:type|typedef|callback|template|satisfies|import)\b|@(?:param|returns?|property)\s*\{/;

/** The text React renders for a piece of JSX text: line breaks and the indentation around them go. */
function jsxWords(raw) {
  const lines = raw.split(/\r\n|\n|\r/);
  return lines
    .map((line, i) => {
      let out = line;
      if (i > 0) out = out.replace(/^[ \t]+/, '');
      if (i < lines.length - 1) out = out.replace(/[ \t]+$/, '');
      return out;
    })
    .filter(Boolean)
    .join(' ');
}

function read(ts, file, text, checkJs) {
  const source = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true);
  if (source.parseDiagnostics?.length) throw new Error('does not parse');
  const isJsDoc = (node) => node.kind >= ts.SyntaxKind.FirstJSDocNode && node.kind <= ts.SyntaxKind.LastJSDocNode;
  const code = [];
  const tokens = []; // [start, end] of every leaf, to say where a comment sits
  const comments = new Map();
  let jsx = '';
  const flush = () => {
    if (jsx) code.push(`text ${jsx}`);
    jsx = '';
  };
  const collect = (node) => {
    if (node.kind === ts.SyntaxKind.JsxText) return;
    for (const range of [
      ...(ts.getLeadingCommentRanges(text, node.pos) ?? []),
      ...(ts.getTrailingCommentRanges(text, node.end) ?? []),
    ]) comments.set(range.pos, range.end);
  };
  const visit = (node, silent) => {
    if (isJsDoc(node)) return;
    collect(node);
    if (node.kind === ts.SyntaxKind.JsxText) {
      jsx += jsxWords(text.slice(node.pos, node.end));
      return;
    }
    // `{/* comment */}` renders nothing, but its comments still count.
    const empty = node.kind === ts.SyntaxKind.JsxExpression && !node.expression;
    const children = node.getChildren(source).filter((child) => !isJsDoc(child));
    const skip = silent || empty;
    if (!skip && node.kind !== ts.SyntaxKind.SyntaxList) {
      flush();
      code.push(children.length ? `${node.kind}` : `${node.kind} ${node.getText(source)}`);
    }
    if (!skip && !children.length) tokens.push([node.getStart(source), node.end]);
    children.forEach((child) => visit(child, skip));
  };
  visit(source, false);
  flush();

  const typed = /\.[cm]?jsx?$/.test(file) && (checkJs || text.includes('@ts-check'));
  const kept = [];
  let todoEnd = -1;
  for (const [pos, end] of [...comments].sort((a, b) => a[0] - b[0])) {
    const comment = text.slice(pos, end);
    const continued =
      todoEnd >= 0 && comment.startsWith('//') && /^[ \t]*\r?\n[ \t]*$/.test(text.slice(todoEnd, pos));
    const isTodo = TODO.test(comment) || continued;
    todoEnd = isTodo && comment.startsWith('//') ? end : -1;
    if (!isTodo && !TOOL.test(comment) && !(typed && comment.startsWith('/**') && TYPES.test(comment))) continue;
    const before = tokens.filter(([, tokenEnd]) => tokenEnd <= pos);
    const sameLine = before.length > 0 && !text.slice(before.at(-1)[1], pos).includes('\n');
    kept.push(`${before.length} ${sameLine} ${comment.replace(/\r?\n\s*/g, '\n')}`);
  }
  return { code: code.join('\n'), kept: kept.join('\n') };
}

function main(args) {
  const checkJs = args.includes('--check-js');
  const rest = args.filter((arg) => arg !== '--check-js');
  const snapshot = rest[0] === '--before' ? rest.splice(0, 2)[1] : null;
  if (!snapshot || !rest.length) {
    console.error('usage: check_comments_only.cjs --before <dir with the saved copies> [--check-js] <file>...');
    return 2;
  }
  let ts;
  try {
    ts = createRequire(path.resolve('package.json'))('typescript');
  } catch {
    ts = null;
  }
  if (typeof ts?.createSourceFile !== 'function') {
    console.error('cannot verify: no usable typescript package in this project');
    return 2;
  }
  let changed = false;
  let unchecked = false;
  for (const arg of rest) {
    const file = path.relative(process.cwd(), path.resolve(arg));
    if (!/\.[cm]?[jt]sx?$/.test(file)) {
      console.log(`not checked (not JavaScript or TypeScript): ${file}`);
      unchecked = true;
      continue;
    }
    try {
      const before = read(ts, file, fs.readFileSync(path.join(snapshot, file), 'utf8'), checkJs);
      const after = read(ts, file, fs.readFileSync(file, 'utf8'), checkJs);
      if (before.code !== after.code) console.log(`CODE CHANGED: ${file}`);
      else if (before.kept !== after.kept) console.log(`KEPT COMMENT CHANGED: ${file}`);
      else continue;
      changed = true;
    } catch (error) {
      console.log(`not checked (${error.message.split('\n')[0]}): ${file}`);
      unchecked = true;
    }
  }
  if (!changed && !unchecked) console.log(`only comments and layout changed in ${rest.length} file(s)`);
  return changed ? 1 : unchecked ? 2 : 0;
}

process.exitCode = main(process.argv.slice(2));
