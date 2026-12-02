# Wysna Agent Skills

Portable [Agent Skills](https://agentskills.io/) for **Antigravity**, **Codex / Cursor**, and **Claude Code** so AI coding agents write idiomatic Wysna 1.1 code, build and install reusable packages, and run checked edits with minimal tokens.

## Included Skills

| Skill | Purpose | Entrypoint |
| :--- | :--- | :--- |
| `wysna-language` | Complete syntax, type system, ARC+CoW value semantics, error channels (`T ! E`), OOP, workers, and all 26 `std/*` modules | [SKILL.md](wysna-language/SKILL.md) |
| `wysna-packages` | npm-style package manager (`wysna init`, `wysna add`, `wysna install`, `wysna remove`, `wysna packages`), creating libraries, publishing tarballs & JSON registries, and `import "pkg/<alias>/<module>"` | [SKILL.md](wysna-packages/SKILL.md) |
| `wysna-agent-workflow` | Autonomous token-efficient coding loop (`graph` -> `inspect` -> `patch` -> `fix` -> `check` -> `project test`), MCP server, architecture rules, quotas, and WASM targets | [SKILL.md](wysna-agent-workflow/SKILL.md) |

## Installation

### Project-Local (Recommended for Teams)

Copy or symlink the three skill directories into your project's agent skills folder:

```sh
# Antigravity / generic .agents convention
mkdir -p .agents/skills
cp -R path/to/Wysna/skills/wysna-* .agents/skills/

# Codex / Cursor
mkdir -p .cursor/skills
cp -R path/to/Wysna/skills/wysna-* .cursor/skills/

# Claude Code
mkdir -p .claude/skills
cp -R path/to/Wysna/skills/wysna-* .claude/skills/
```

### Global (All Projects on This Machine)

```sh
# Antigravity global
cp -R path/to/Wysna/skills/wysna-* ~/.gemini/antigravity/skills/

# Codex / Cursor global
cp -R path/to/Wysna/skills/wysna-* ~/.cursor/skills/

# Claude Code global
cp -R path/to/Wysna/skills/wysna-* ~/.claude/skills/
```

## Embedded CLI Skills

The `wysna` compiler also bundles version-matched quick references inside the binary:

```sh
wysna skills overview --output-format=json-v1
wysna skills syntax --output-format=json-v1
wysna skills packages --output-format=json-v1
```
