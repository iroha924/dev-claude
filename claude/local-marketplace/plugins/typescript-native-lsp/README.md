# typescript-native-lsp

Replaces the official `typescript-lsp` plugin, which cannot start on this machine.

That plugin runs `typescript-language-server`, a wrapper around **tsserver**. Homebrew's
`typescript` formula is now **7.0.2** — the native (Corsa) compiler, which ships `tsc` and no
`tsserver.js` — so `typescript-language-server` fails at initialize with
`Could not find a valid TypeScript installation`. Reproduced 2026-07-27 with
typescript-language-server 5.3.0 + typescript 7.0.2, both from Homebrew.

TypeScript 7 carries its own language server instead: `tsc --lsp`. A stdio initialize handshake
returns capabilities covering every operation Claude Code's LSP tool calls — definition,
references, hover, documentSymbol, workspaceSymbol, implementation, and call hierarchy.

`tsc` is used unqualified so it resolves from PATH. On this machine that is Homebrew's
`/opt/homebrew/bin/tsc`, which is independent of the mise-managed Node — installing the server
under `npm -g` would have tied it to `installs/node/<version>/bin` and broken it again at the next
Node bump.
