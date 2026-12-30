---
name: no-comments
description: Removes comments from code, JSDoc included, and keeps TODOs and the comments tools depend on. Use when the user asks to remove, strip or clean up comments, "no comments", "убери комментарии", "вычисти комментарии". Run with `setup` to add a rule that stops new comments being written. Not for review comments on a pull request.
---

# No comments

The code is read mostly by agents, so comments cost context and can be trusted instead of the code. Remove them; change nothing else.

## Modes

- **Clean** (default): the files or folders the user named. With none named, the files changed in the working tree and on the current branch. The whole repository only when asked for in so many words.
- **Setup** (`setup`): add the rule below to the project's `CLAUDE.md`, or to `~/.claude/CLAUDE.md` if the user wants it everywhere. If it already asks for comments, show that line and replace it only after a yes.

```
- No code comments: no JSDoc, no explanatory or section comments, no commented-out code. Allowed: `TODO`, and comments a tool reads (lint and type directives, license headers, bundler and test pragmas). When code needs explaining, rename or split it, or write a test.
```

A skill runs only when invoked, so only this rule stops new comments.

## Keep

- `TODO` and `FIXME`, with their continuation lines.
- Tool directives: `eslint-*`, `/* global */`, `@jsx*` pragmas, `@flow`, `@ts-*`, `prettier-ignore`, `biome-ignore`, `istanbul` / `c8` / `v8 ignore`, `@vite-ignore`, `webpackChunkName` and the like, `/* #__PURE__ */`, `/// <reference>`, `@jest-environment`, `@vitest-environment`, `sourceMappingURL`, shebang and encoding lines, `# noqa`, `# type:`, `//go:` and their like in other languages.
- License and copyright headers, and "generated, do not edit" notices.
- Comments something reads at run or build time: **JSDoc types in `.js` files that are type-checked** (`checkJs`, `// @ts-check`), docstrings used by `help()`, an API schema or a tool description, doc tags that generate published docs or Storybook pages.
- When unsure whether a tool reads it, keep it and list it in the report.

Skip generated and vendored files.

## Steps

1. Check `git status`. If the files to clean already have uncommitted changes, say so: the comment removal will be mixed into them.
2. For JavaScript and TypeScript, first copy each file, with its relative path, into a new temporary directory outside the repository. Then remove the comments by editing the files. Don't strip them with a regular expression: `//` and `#` also occur inside strings, URLs and patterns. Remove the empty lines and empty `{}` in JSX that a removed comment leaves behind. Don't reformat anything else.
3. Verify that only comments changed. For JavaScript and TypeScript:

   ```bash
   node "${CLAUDE_PLUGIN_ROOT}/skills/no-comments/scripts/check_comments_only.cjs" --before <temporary directory> <files>
   ```

   Run it from the project root, and add `--check-js` when the project type-checks JavaScript (`checkJs`). It needs the project's `typescript` package and fails on any change to code or to a kept comment. If it can't run, and for other languages, read `git diff` and confirm every removed line is a comment.
4. Run the project's lint, typecheck and tests.
5. Report: files and comments removed, what was kept and why, and the check results. Then list up to five removed comments that warned about a real trap (a workaround, an ordering requirement), so the user can turn them into a test or a clearer name. Don't commit unless asked.
