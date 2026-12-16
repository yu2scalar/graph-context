---
name: protocol
description: Graph-based project context management (protocol skill of the `graph` plugin, invoked as /graph:protocol). Keeps dependency_graph.json as a schema-validated index over a project's components, design documents and decision/issue registries, forces 1-hop/2-hop hydration before code changes, and gates every pause so that current_node alone is the handover. Commands are /graph:install, /graph:uninstall, /graph:init, /graph:hydrate <node_id>, /graph:handover, /graph:compact. Also triggers on "dependency graph", "hydrate node", "handover", "WIP handover", "context graph", "graph init", "compact graph".
---

# graph-context

> Status: **v3.4.0-dev.3** (2026-10-21) — the structure model: system → component → group → feature → leaf (one class), contracts in the design documents, test_targets, move / group / dissolve; on top of: the pointer is the handover, entity files, generated views, issues as nodes, completion gate, fold hides. What changed and why: the decision register `references/40-decision-register.md`.
> Long-form material (full data model, public decision register D1–D52) lives in `${CLAUDE_PLUGIN_ROOT}/skills/protocol/references/`.

## Purpose

Two failure modes this skill exists to prevent, both of which become untrackable once a codebase is
large enough that "just read the code" stops working:

1. **Duplicate or similar implementations**, typically because a session did not know an existing
   component or function already covered the need.
2. **Forgotten updates**: code changed, the design document or decision that governs it did not.

It does so by keeping an explicit, machine-checkable **graph** of the project that is the **single source of its
design information** (D48): purpose, premises, requirements, structure, contracts, decisions and issues live in the
graph (status and edges in `dependency_graph.json`, text in entity files). Existing design documents are imported into
it once; documents people read are exported from it on request as snapshots headed by the graph revision. Code is
referenced, never copied.

A third goal follows from the first two: **the pointer is the handover** (D30). Every fact a later session needs
(decisions, issues, plans, working rules, the state of work in progress) is a node with its text in one entity
file, so `current_node` alone is enough to resume: the next session runs `/graph:hydrate <current_node>` and
reaches everything from there. No handover document is written; `/graph:handover` is a completion gate.

## Files

| Path | Role |
|------|------|
| `dependency_graph.json` (project root) | The graph: nodes, edges, status fields, `config`. Must validate against the schema. |
| `docs/entities/<id>.md` | One entity file per node: the node's text (decisions, issues, plans, rules, summaries of structure nodes). Written by `graph_tool.py` only, append-only (see Store). |
| every `config.views[].path` | Generated documents people read (decision register, issue register, current specification, plans, public register). Re-rendered on every accepted write; never edited by hand. |
| `.context/graph_tool.log` | Operations log: one line per accepted write (graph md5 before → after). |
| `${CLAUDE_PLUGIN_ROOT}/skills/protocol/tools/graph_tool.py` | **The executable protocol (D26).** Every write to the store goes through it (R12). Commands by group — footprint: `install`, `uninstall` (both with `--dry-run`); read-only: `validate`, `gate`, `check`, `backlog`, `lint-prose`, `hydrate --dry-run`, `config get`, `render --check`; entities: `add`, `append`, `attach`, `rename`, `add-node`, `set-source-ref`, `import-doc`; output on request: `export`; structure and state: `hydrate <node>` (current_node), `set-current`, `set-status`, `set-next`, `set-issue`, `close`, `add-edge`, `remove-edge`, `add-doc`, `add-code`, `add-test`, `fold`, `split`, `move`, `group`, `dissolve`, `config set`, `render`; migration: `migrate [--plans \| --retire-registry F \| --strip-graph-copies \| --restore-folds \| --drop-handover-path \| --add-system \| --track-log]`. Every number, id, hop, path status and timestamp shown to the user comes from this tool (R9). Full reference: `tools/README.md`. |
| `${CLAUDE_PLUGIN_ROOT}/skills/protocol/schema/graph_schema.json` | JSON Schema, draft 2020-12. Authoritative for shapes. Shipped in the plugin, never copied into the project. |
| `${CLAUDE_PLUGIN_ROOT}/skills/protocol/templates/graph_context.template.json` | Minimal valid seed graph. |
| `${CLAUDE_PLUGIN_ROOT}/skills/protocol/references/` | Full data model, public decision register, sync notes. |
| `${CLAUDE_PLUGIN_ROOT}/skills/{install,uninstall,init,hydrate,handover,compact}/SKILL.md` | Six thin delegating skills → `/graph:<name>` (D16, D21). Each reads this file and executes the matching section. |

## Data model (summary; schema is authoritative)

**Terms (D40)**: a **Node** is the unit that holds information in the graph; an **Edge** is a relation between two
nodes; the **Entity file** `docs/entities/<id>.md` is a node's text. Source code with its doc comments is called code.

**Root** is closed: `current_node`, `nodes`, `config`, `revision` (written by the tool, D48) and an optional `$schema`;
nothing else. Design information never sits in the root: it belongs to the `system` node and below.

**Hierarchy (D38, D39)**: Root → `system` → `component` → `group` → `feature` → `function`, read top-down as a
functional decomposition.
- `system` (at most one) is the apex: the system's purpose, premises (invariants) and values; its `docs` are the
  overview documents. `requirement` nodes sit under it and `affects` the nodes they constrain. hydrate always shows
  both and never expands through the system node. Expected in every graph (D51): the system, its `Purpose` and
  `Premises`, and at least one requirement; `check` reports what is missing as information and blocks nothing.
- `component` = a deployable / buildable unit (its `code_targets` are its root directories), `part_of` the system.
- `group` = a classification node with no code of its own (e.g. common / backend-specific). Its `class` names an entry
  of `config.classes`, which is **read from the project's own design documents** (the document that states the
  criteria), never invented; groups may nest when the project's documents nest (e.g. layers). Optional for small
  components.
- `feature` = one design document (or one top-level section of it); `function` = a part of it. A `feature` /
  `function` without structure children that holds code is a **leaf**: exactly one class (or module / package, per
  `config.leaf_unit`), small types included — DTOs and exceptions are leaves of their own; the parent gives the overview.
  Only leaves hold `code_targets` (a node with children is an index node).
- `decision` and `issue` nodes attach to the structure. A `plan` is attached (`part_of`) to what it plans; its steps
  are `function` nodes `part_of` the plan (R11) — work items, not structure. A `rule` is a working rule set by the
  user. `task` exists for manual use and is never generated.

**Contract (D41, D48)**: a node's contract is what must be decided before the code **and** cannot be read from it —
responsibility, promises (inputs / outputs / errors), invariants, boundaries (what it must not do), acceptance
criteria, expectations of each `depends_on` target. It lives in the node's entity file: the contract sections
(`Responsibility`, `Promises`, `Invariants`, `Boundaries`, `Acceptance criteria`, `Expectations`) written with
`add-node --section` / `append --section`, or a section imported verbatim from an existing design document with
`import-doc <node> <path[#heading]>` (headed `Imported from <path>#<heading> (lines a-b, graph revision n)`, the
document's own headings demoted two levels). After the import the document is a snapshot of the past: the node no
longer points to it, the skill never changes or deletes it, and the user decides whether to keep it. Until a
document is imported, `docs` may point to it (with a section anchor) as a pointer only. Method lists, algorithms and
fields are never written as contract. The contract is written before the code and independently of it, so the
divergence between contract and code stays visible: it is what the staleness checks find.

**Revision (D48)**: the graph root carries `revision {serial, updated}`, raised by `graph_tool.py` on every accepted
write that changes nodes or config (moving `current_node` alone raises nothing); every node records `rev`, the serial
of its last change. `.context/graph_tool.log` (one line per write) is tracked in git, so every change can be traced.
`export --out <path> [--node <id>] [--since <serial>]` writes a design document snapshot on request: purpose,
structure, contracts, decisions and open issues, headed by the revision, optionally with the nodes changed since a
serial. Exports are never re-rendered automatically and never edited by hand.

**Tests (D42)**: `test_targets` on structure nodes. A unit test named after one class goes on that leaf; a behaviour
or integration test goes on the node of the design document it verifies (from the project's own mapping table when
one exists). The kind comes from `config.test_kinds` naming rules; helpers and fixtures are never `test_targets`.

**Node fields**: required `id`, `type`, `name`, `docs[]`, `code_targets[]`; optional `test_targets[]` (structure
nodes), `class` (group only). Optional edges:
`part_of` (≤1, child → parent), `depends_on`, `affects`, `resolves` (decision → issue only),
`supersedes` (decision → decision it replaces), `refines` (decision → decision it narrows; the target stays in
force and is never a fold candidate), `revises` (decision → decision it partly replaces; the rest of the target stays
in force, it stays visible and is never a fold candidate — D45). Optional `source_ref` (registry id, decision/issue only, single-valued),
`wip_status` (`PLANNED` | `IN_PROGRESS` | `BLOCKED` | `DONE` | `FOLDED`; not on issues), `next` (bool, the item to
take up next; not on component/decision), `file` + `sha256` (the entity file and its hash as last written by the tool).
Issue nodes require `issue_status` (`open` | `resolved` | `transferred`) and may carry `owner` (`user` | `claude`) and
`trigger`; `closed_by` (decision id, commit hash or short action text) is required when not open (D35).
On a decision, `wip_status` is its implementation state: `PLANNED` = decided, not yet implemented; `IN_PROGRESS`;
`DONE` = implemented (or nothing to implement); `FOLDED` = absorbed by the decision that supersedes it (D31, D37).
A group / feature / function removed by `dissolve` is also `FOLDED`: kept as hidden history (D43).

**Edge direction conventions**

| Relation | Edge |
|----------|------|
| component / requirement belongs to the system | child `part_of` system |
| group belongs to component or group; feature belongs to component or group / function belongs to feature | child `part_of` parent |
| requirement constrains a component / group / feature / function | requirement `affects` target |
| plan belongs to what it plans / plan step belongs to its plan | child `part_of` parent |
| plan step comes after another step | later step `depends_on` earlier step |
| feature needs another feature | `depends_on` |
| feature/function expects something from another component | `depends_on` → that component's function/feature node |
| issue impacts a feature/function/component | issue `affects` target |
| decision constrains a feature/function/component | decision `affects` target |
| decision resolves an issue | decision `resolves` issue |
| decision replaces an earlier decision | decision `supersedes` earlier decision |
| decision narrows or details an earlier decision that stays in force | decision `refines` earlier decision |
| decision replaces part of an earlier decision, the rest stays in force | decision `revises` earlier decision |
| issue was raised by a decision | issue `depends_on` decision |

**`config` keys**

| Key | Default | Meaning |
|-----|---------|---------|
| `interaction_language` | inferred | language for every question, recommendation, approval, checklist shown to the user |
| `design_root` | detected | directory whose document structure the feature/function layer mirrors |
| `docs_scope` | `<design_root>/**/*.md` | globs `/graph:init` reads |
| `registries[]` | `[]` | `{type, id_pattern, file}`: how decision/issue ids are recognised in existing registers (the source `migrate` copies from) |
| `views[]` | absent | `{kind, path}` per generated document; kinds `decisions`, `issues`, `current`, `plans`, `public-decisions` |
| `growth_threshold` | 5 | attached decision+issue count at which `check` proposes a split (feature / function) or moving attachments down (system / component / group, D52) |
| `classes[]` | absent | `{id, label, rank, source}` per class of the structure, read from the project's own criteria document (D38); a `depends_on` from a lower rank to a higher rank is warned |
| `leaf_unit` | from the languages | `class` (Java / Kotlin / C#) \| `module` (Python / TypeScript / Rust) \| `package` (Go) — what one leaf stands for (D39) |
| `source_extensions` | from the languages | e.g. `[".java"]`; files under component roots with these extensions and no leaf are listed by name (never read) |
| `child_threshold` | 7 | structure children above which regrouping is proposed (D39, D43) |
| `test_roots`, `test_kinds` | from the test file names | where tests live; `{unit, integration, helper}` fnmatch rules on the file name (D42) |
| `backlog_filter` | absent | default filter for the open issues the Backlog lists (`owner`, `next_only`, `component`); hidden ones are counted (D33) |
| `install` | set by install | sha256 snapshots for uninstall verification |

Not in config, by decision: `code_roots` (derived: union of component nodes' `code_targets`),
`project_name`, `version` (git / CLAUDE.md own them).

## Store (D36)

- **One place per fact (P1).** A node's text lives only in its entity file `docs/entities/<id>.md`; its status and
  edges live only in `dependency_graph.json`; the node `name` is a copy of the file's heading. Required sections:
  decision — Statement, Public summary, User's words, Reason, Date; issue — Text, Source; plan — Goal, Approval;
  rule — Statement, Source; system — Purpose, Premises, Values; requirement — Statement, Source; group — Summary,
  Criterion; other structure nodes — Summary (plus the optional contract sections of D41). `Log` is always last.
- **One writer (P2).** Only `graph_tool.py` writes the graph, entity files and views; every write is validated before
  it is saved and a refused write changes nothing. The graph keeps each entity file's sha256, so an edit made outside
  the tool is reported by `validate` and blocks further writes until restored.
- **Append-only.** Corrections and later notes → `append <id> "<text>"` (a dated line under `## Log`); a newer
  version of a section → `append <id> "<text>" --section <Heading>`; when a heading appears more than once, the
  **last** section with that heading is the current one. Name change → `rename`.
- **Generated documents (P3).** `current` follows the structure (D50): the system's purpose, premises and values, its
  requirements, then component / group / feature / function with their active decisions; contracts are read in the
  entity files or with `export`. `issues` lists every issue with its name. Registers, the current specification, plan views and the public register are
  rendered from the graph (`config.views`) on every accepted write; `validate` reports drift.
- **Search before add (P4).** `add <id> <type> "<name>" --section 'Heading=text' …` first lists every existing
  entity of that type; read the list, then state `--new-not-duplicate "<why>"` or `--duplicate-of <id>` (then
  `append` to the existing one). Duplicates written in other words are only caught by that reading.
- **Existing records.** Nodes created from registries get their entity files with `migrate` (reproducible: the
  registry row copied verbatim, the first matching registry is primary); `migrate --plans` turns plan documents into
  plan entities; `migrate --retire-registry <file>` moves a hand-written register into entity logs and removes it.
- **Claude memory** holds preferences and pointers only, never project facts (P5).

## Command recognition

Plugin skills are always namespaced (Claude Code rule); the plugin is named `graph` so the commands read
`/graph:install`, `/graph:uninstall`, `/graph:init [--reconfigure] [--reset-structure]`,
`/graph:hydrate <node_id>`, `/graph:handover`, `/graph:compact` (D16, D21, D23).
Invoking this protocol skill directly with a sub-command word (`/graph:protocol hydrate x`) is equivalent.
In prose below, `/graph:<name>` is abbreviated to `/<name>` where unambiguous. Natural-language
equivalents ("rebuild the dependency graph", "hydrate the commit-protocol node", "pause here" / "end the session" /
"hand over", "compact the decisions") map to the same commands.

---

## `/graph:install`

Purpose: put the skill into a host project with a bounded, reversible footprint (rule R6).

The plugin must be installed for this project first (README: `/plugin install graph@graph-context`, project scope, in
the project's folder); `${CLAUDE_PLUGIN_ROOT}` is expanded only when the command runs as a skill of the loaded plugin.
All paths in this file are written `${CLAUDE_PLUGIN_ROOT}/skills/protocol/…`: every `/graph:<cmd>` runs as its own
delegate skill (whose `${CLAUDE_SKILL_DIR}` is the delegate's folder, not this one), and this file is opened with Read,
where no variable is expanded. Replace `${CLAUDE_PLUGIN_ROOT}/skills/protocol` by the protocol folder the delegate named
in its step 0 (this file's own folder). Nothing is copied into the project except the footprint below.

1. Run `python3 ${CLAUDE_PLUGIN_ROOT}/skills/protocol/tools/graph_tool.py install --dry-run` from the project root. It prints the
   footprint: `dependency_graph.json` (created from the template if absent), the marked block appended to `CLAUDE.md`
   and to `.gitignore` (each file created if absent), `.context/graph_tool.log`. Nothing is written. **The project must
   be a git repository** (the gate and the staleness checks use git): outside one, `install` refuses and says so — ask
   the user whether to run `git init` first (D48).
2. Show that table and ask the user, in the interaction language, before anything is written.
3. On approval run `graph_tool.py install`. It records sha256 of `CLAUDE.md` and `.gitignore` as they were
   (`config.install`, with `installed_at` and `skill_version` from `plugin.json`), seeds the graph, and appends each
   block with no blank line before it (only a newline when the file lacks a final one) so that uninstall restores the
   files byte-identical. It is idempotent: a block already present is not appended again. The `CLAUDE.md` block is:
   ```markdown
   <!-- graph-context:begin -->
   ## CRITICAL PROTOCOL (graph-context)
   - You must strictly follow the protocol of the `graph` plugin (skill `graph:protocol`, installed via `/plugin`).
   - Before modifying any feature or fixing bugs, verify if `dependency_graph.json` exists. If so, run `/graph:hydrate <node_id>` to load 1-hop/2-hop dependencies first.
   - When ending a session or pausing work, run `/graph:handover`: record the state on the graph through `graph_tool.py` and finish only when `graph_tool.py gate` prints `RESULT: OK`. No handover document is written; the next session starts with `/graph:hydrate <current_node>`.
   - Registry mapping (decision / issue ids → files) = `dependency_graph.json` → `config.registries`.
   <!-- graph-context:end -->
   ```
   and the `.gitignore` block is `# graph-context:begin` / `.context/*` / `!.context/graph_tool.log` /
   `# graph-context:end`: the operations log is tracked in git, the rest of `.context/` (e.g. a commands file for
   `apply`) is not (D48). An install made before D48 ignores all of `.context/`; `graph_tool.py migrate --track-log`
   rewrites its block.
4. A project-scope plugin install leaves `.claude/settings.json` (the enabled plugin); it belongs to the project, not to
   the footprint — commit it together with the footprint so the gate's clean-tree check passes.
5. Next step: `/graph:init`. The template's `interaction_language` (`en`) and `design_root` (`docs/`) are placeholders
   that init replaces.

## `/graph:uninstall`

1. Run `graph_tool.py uninstall --dry-run`. It lists the footprint with the action per path (delete file / strip
   marked block) and whether git tracks it: `dependency_graph.json`, every node's entity file, every view,
   `.context/graph_tool.log`, a leftover `.context/WIP_HANDOVER.md` from a version before D30, and the blocks in
   `CLAUDE.md` and `.gitignore`. Nothing is removed.
2. Show the list and ask for approval.
3. On approval run `graph_tool.py uninstall`. It strips exactly the marked blocks (and the newline install added),
   deletes the listed files and the directories they leave empty, and compares `CLAUDE.md` and `.gitignore` with the
   `config.install` snapshots: "restored byte-identical", or "differs" (only edits made outside the markers, which are
   kept). A file that did not exist before install is removed.
4. If any removed path was tracked by git, tell the user to `git rm` / commit them together.
5. Finally tell the user: the plugin itself is removed with `/plugin uninstall graph@graph-context`
   (and `/plugin marketplace remove graph-context` if desired); a skill cannot uninstall itself.

Nothing outside the footprint is ever touched. Anything Claude stored in its own memory cannot be
uninstalled, so the skill never writes memory (R6).

---

## `/graph:init [--reconfigure] [--reset-structure]`

Purpose: create or refresh `dependency_graph.json` and its entity files. Idempotent (F8).
Every change is made with `graph_tool.py` commands (R12): nothing is typed into the JSON or into `docs/entities/`.
Because each command writes at once, **the approval comes before the commands**: collect the proposal (config values,
nodes, edges, issue states), show it in the interaction language, and run the commands only after the user approves.

### Two paths (D48)
- **New project** — no design document in scope (and usually no code yet): run Step 0 for the configuration only
  (language, design_root as the place where exports and imported documents are expected, docs_scope, views, the
  planned language for `leaf_unit` / `source_extensions`, test naming when known), then **interview the user** and
  write the answers into the graph: the system (`add-node <id> system "<name>" --section 'Purpose=…' --section
  'Premises=…' --section 'Values=…'`, the user's words quoted), each binding requirement (`add <id> requirement …`),
  the classes when the user already knows how the structure will be divided (`config set classes …`, groups), the
  components the user names — with `--code <dir>/` when the directory exists, otherwise **without roots** (D49: paths
  that do not exist are never stored; add them with `add-code <component> <dir>/` once the directory is created; `check`
  lists components without roots as information) — and features / functions for the functions the user names (with
  contract sections when stated). No overview document is required; nothing is invented the user did not say. Then
  Step 5. The first design work afterwards is to fill the contracts of the planned functions before their code.
- **Existing documents** — Steps 0–5 below derive the structure from the design documents; Step 2 also **imports**
  each function document into the graph (`import-doc`), so that the graph becomes the source and the discrepancies
  are sorted out and fixed there (Step 5 and the review plan, D44).

### Step 0 — project analysis and configuration Q&A
Run when `config` is incomplete or `--reconfigure` is given.

1. Detect and tabulate, then **recommend and ask** (interaction language):
   - `design_root`: candidates `docs/design/`, `design/`, `docs/`, `doc/`; prefer the one with a README or
     index, else the one with the most cross-references.
   - `docs_scope`: default `<design_root>/**/*.md`; offer to add plan / handover docs if found.
   - `registries`: files matching `decision-log*`, `adr*`, `decisions*` → type decision; `tbd*`, `issues*`,
     `open-questions*` → type issue. Derive `id_pattern` from ids actually present (e.g. `^D-\d{3}$`,
     `^TBD-\d{2}$`) and show up to three sample ids per registry as evidence.
   - `interaction_language`: the language the user writes in (their messages, then `CLAUDE.md`); when that is unclear,
     ask; confirm (it replaces the template's `en`).
   - `growth_threshold`: default 5; state that it can be changed later and the graph rebuilt.
   - `views`: recommend `docs/views/decisions.md`, `docs/views/issues.md`, `docs/views/current.md`,
     `docs/views/plans.md` (kinds `decisions`, `issues`, `current`, `plans`); add `public-decisions` only when a
     decision register is shipped to readers outside the project.
   - **components**: top-level directories that contain build files or sources, excluding `build/`,
     `.gradle/`, `.idea/`, `node_modules/`, `target/`, `dist/`, `.git/`, docs folders. Propose one
     `component` node each with `code_targets` = that directory; the primary source tree (e.g. `src/`)
     becomes `core` unless the user names it otherwise. The user confirms names, paths, and may add or
     remove components. Proposing a component is always a user decision (R8).
     Scope note (D17): component detection is a *listing of top-level directory names* only. It never
     reads source files. The "no blind source walk" rule (S3) governs how `code_targets` are derived in
     Step 2 (from paths referenced by design documents), not this listing.
   - **document roles (D38 P5)**: sort every document in scope into one of four roles and show the table —
     *overview* (what the system is, its premises: e.g. `00-overview`, a design README), *classification criteria*
     (the document that says how the structure is divided and which dependencies are allowed, e.g. a section
     "common / individual" or "layers" in an architecture document), *function document* (describes one function
     area; becomes a feature), *reference* (configuration references, generated catalogs, comparisons, test
     strategies, deprecated material, registries — never a feature; attached as `docs` of the system, a component or
     a group). Ask when a document's role is unclear.
   - **system (D38 P1, P2)**: one `system` node named after the product; `docs` = the overview documents; `Purpose`,
     `Premises` and `Values` are quoted or summarised from those documents with the section they come from (the
     user confirms). Each invariant or requirement the overview states as binding (e.g. "guarantees are never cut")
     becomes a `requirement` node `part_of` the system, its `Statement` quoting the document, `affects` the
     components / groups it constrains.
   - **classes (D38 P3, P4)**: read the classification-criteria document; propose `config.classes` with one entry per
     class it defines (`id`, `label`, `rank` = 0 for the class others may depend on, higher for the classes that
     depend on it, `source` = document and section). **Do not invent classes**: when no document states criteria,
     say so and propose none (groups are then optional). Quote the document's dependency rule and show how the ranks
     express it.
   - **languages and tests (D39, D42)**: from the file-name extensions under the component roots (a listing, not a
     read) propose `leaf_unit` (`class` for Java / Kotlin / C#, `module` for Python / TypeScript / Rust, `package`
     for Go) and `source_extensions`; from the test file names propose `test_roots` and `test_kinds`
     (`unit` e.g. `*Test.java`, `integration` e.g. `*IT.java`, `helper` e.g. `*Support.java`, fixtures) with counts
     per pattern as evidence; `child_threshold` default 7.
2. Persist the answers with `config set <key> <json>` (one call per key, e.g.
   `config set views '[{"kind": "decisions", "path": "docs/views/decisions.md"}]'`), create the system with
   `add-node <id> system "<name>" --doc <overview> … --section 'Purpose=…' --section 'Premises=…' --section 'Values=…'`,
   each requirement with `add <id> requirement "<name>" --part-of <system> --section 'Statement=…' --section 'Source=<doc>#<section>' --new-not-duplicate "<why>"`
   then `add-edge <id> affects <node>` once the nodes exist, and each component with
   `add-node <id> component "<name>" --part-of <system> --code <dir>/ --summary "<one line>"`.

### Step 1 — load and preserve
If the graph exists, validate it (R1). Preserve `current_node`, `wip_status`, `part_of`, `config`
unless `--reset-structure` (which discards `part_of` and re-proposes splits/folds under the
current `growth_threshold`). Never drop a node because a scan did not rediscover it; report it instead.

### Step 2 — derive structure from design docs (R5, D38, D39, D41, D42)
The tree is built top-down: system → component → group → feature → leaf. Show the whole proposed tree (ids, names,
parents, documents, leaf files) as one table and run the commands after approval.
- **Evidence from the tool (R9, u62)**: `graph_tool.py refs` lists, per document in scope and per section, the code and
  test names and paths it mentions, and how many code files no document names (`--json` for a machine-readable list,
  `--doc <path>` for one document). Build the proposal from that output; never count by hand or with an own script.
- **Bulk writes (R12, u62)**: write the approved commands to `.context/init-commands.jsonl` (one JSON array of
  arguments per line, e.g. `["add-node", "router", "function", "Router", "--part-of", "routing", "--code", "src/…/Router.java"]`)
  and run `graph_tool.py apply .context/init-commands.jsonl`: every command is validated, and when one fails nothing is
  kept, so fix the line and run the file again. `.context/` is ignored by git; the file is not a project document.
- **Ids (D46)**: kebab-case of the ASCII words of the name; when a heading has no ASCII words, the file name stem
  (`common/retry-guide.md` → `retry-guide`); a leaf's id is its class name in kebab-case (`PgWriter` → `pg-writer`).
- **Groups**: one `group` per class a component's documents use, `add-node <id> group "<name>" --part-of <component>
  --class <class id> --section 'Summary=…' --section 'Criterion=<the criterion quoted from the classification
  document>'`. Nest groups only where the project's documents nest (e.g. the layers the architecture document lists
  inside a class). A small component without classified documents has no groups.
- **Features**: one `feature` per *function document* (Step 0 roles) —
  `add-node <id> feature "<name>" --part-of <group or component> --doc <path> --summary "<one line>"`; the name is the
  document's first heading, the id its kebab-case form. Overview, classification-criteria and reference documents,
  registry files and plan documents are never features. Parent = the group whose class the document belongs to (its
  folder or the criteria document says which; ask when ambiguous), else the component whose roots its referenced code
  falls under. A document with clearly separate top-level sections may yield `function` children only when the
  structure is explicit; otherwise splitting is a growth proposal at handover.
- **Leaves (D39)**: one `function` per class (per `leaf_unit`) that the document references — by path, by class name
  in a code span or table, or in a mapping table such as an "Implementation Reference" that maps document sections to
  code and tests. `add-node <id> function "<ClassName>" --part-of <feature> --code <one file> --doc <doc>#<section> …
  --test <test file> …`: exactly one code file per leaf, small types included; `--doc` once per document section that
  specifies it (D41 K4; several leaves may point to the same section); `--test` for a unit test named after the class
  (D42). A behaviour / integration test the mapping table lists for a section goes on the feature of that document
  with `add-test <feature> <test file>`. Never read a source file to decide anything: names and paths only (S3).
- A class referenced by several documents is still one leaf: parent = the document that specifies it most (ask when
  even); the other documents are further `--doc` anchors.
- **A leaf lives in the component of its file (D46)**: when a document of one component names a class whose file is
  under another component (e.g. a core document naming a settler class), the leaf goes under that other component —
  under its feature or group when one fits, else directly under the component — and the naming document is a `--doc`
  anchor of the leaf. `check` warns about a leaf placed outside the component of its file.
- Every code path must fall under some component's roots, otherwise report it as unplaced.
- **Import (D48)**: once the tree is approved and written, import each function document into the graph —
  `import-doc <feature> <document>` for the whole document, or `import-doc <leaf> <document>#<heading>` for a section
  that specifies one leaf — through the same `apply` file. Overview and criteria documents are imported into the
  system and the groups the same way. The documents themselves stay unchanged; tell the user they are now snapshots
  that may be kept or removed.
- Never generate `task` nodes.

### Step 3 — decisions and issues (R5, OP1 = C, D28, D35)
Scan the documents in scope and the registry files for ids matching `config.registries[].id_pattern`.
Create a `decision` / `issue` node **only** when the id is referenced from a document in scope other than the
registry files themselves, or from the registry text of another referenced id. The node id is the registry id in lower case (`D-001` → `d-001`,
`TBD-01` → `tbd-01`); commands accept either form, and `closed_by` stores the registry id. Create each with
`add-node <id> decision|issue "<name>" --part-of <node> --source-ref <ID> --doc <registry file>` (name = the registry's
decision / question text, shortened to one line): the entity file
gets the registry entry verbatim (Statement / Text, Primary source / Source, Copies, quoted 「…」 words, and the date of
a heading entry), the same way `migrate` fills it; a ref without a registry entry is refused. A registry entry is a
table row (`| D-001 | … |`), a list item (`- D-001 …`) or a whole heading section (`### D-001: …` up to the next heading
of the same level, u61). `part_of` = the feature/function whose document referenced it; when several features
reference it, their **lowest common ancestor** (e.g. the group `common`) with `affects` to each of them; the component
only when they lie in different groups or components (D46). A registry that is only a draft list, or a fact that has no
registry row, goes in with `add <id> <type> "<name>" --section 'Heading=text' …` (search before add, P4).
Then record the state the registry text states, proposed in one table and confirmed by the user. The registry text is
recorded as written; when git history plainly disagrees with it (e.g. the entry says "not implemented" and a commit
implemented it), keep the registry's state and raise the disagreement as a Step-5 discrepancy (D46):
- decision `wip_status` (`set-status`): `DONE` when implemented or nothing to implement, `PLANNED` when decided but
  not yet implemented, `IN_PROGRESS` when partly done;
- issue state: closed ones with `close <id> resolved|transferred --by <decision id | commit | text>` (when `--by` names a
  decision, `close` also adds the `resolves` edge — do not add it again in Step 4); every open one
  with `set-issue <id> --owner user|claude --trigger "<when it is taken up>"` (the gate requires both, D30); when the
  registry names no trigger, use `when <attached node> is next worked on` (D46);
- `resolves` only points to a resolved issue (R1): a decision that settles part of a still-open issue gets `affects` to
  it and a line in the issue's log instead (D46).

### Step 4 — edges
Each edge with `add-edge <src> <kind> <dst>` (an edge that already exists is reported as unchanged and not logged).
- `affects`: decision/issue → the nodes whose documents reference it **other than its `part_of` node** (`part_of`
  already says where it is attached; `affects` names the further nodes it constrains or impacts).
- `resolves`: from registry text such as "resolves TBD-24", "closes", "決定により解消", or a TBD entry that
  names the D-id that closed it — already added by `close --by <decision>` in Step 3.
- `supersedes`: only for a **full** replacement — registry text such as "supersedes D-010", "replaces", "上書き",
  "置き換え", "廃止" naming the whole decision.
- `revises` (D45): a **partial** replacement — "revises / amends part of D-010", "D-010 の改定", "決定 N の改定",
  "〜を改めた": the earlier decision stays in force except for the part named. When unsure between the two, use
  `revises` (it hides nothing) and record the doubt as an issue.
- `refines`: from registry text such as "refines D-010", "narrows", "details", "補足", "詳細化" (nothing is replaced).
- `depends_on`: from explicit "depends on / requires / after / blocked by / 前提" phrasing; for
  cross-component expectations, target the providing component's function/feature; create a stub node under
  the **providing** component if it does not exist (never under the requesting one).
- Every edge target must exist; create stubs rather than dangling edges.

### Step 5 — validate, render, report
Run `graph_tool.py validate` (R1 + schema; every write already validated itself) and `render` (the views). Report
what was created (nodes by type, edges, entity files, views), nodes not rediscovered, code paths not placed under any
component, and the `check` output: the content layer (registry ids without a node) and the **Structure model**
section. Present its findings to the user as **discrepancies between the documents and the code**, grouped, each with
its evidence and an open question rather than a verdict:
- *code without a leaf* — files no design document references (listed by name; the tool never reads them): a class
  may be specified by behaviour without its name, so ask whether the specification is missing or only the pointer
  (e.g. an Implementation Reference row); never call it "unspecified" without having read the documents for it;
- *specifications outside the design root* — when the files of a component are described only in documents outside
  `docs_scope` (plans, results), name those documents and ask whether they are design documents (`docs_scope`) or the
  design documents lack them;
- *non-product code* (samples, examples, generated code) — ask whether leaves are expected there;
- *tests without a node*, *contract missing*, *depends_on without expectations*, *against the rank order*.
Record each open question as an issue node (`add <id> issue … --owner user --trigger …`, R10) attached to the node it
concerns. Also report the registry entries whose state disagrees with git (Step 3) and the `revises` / `supersedes`
choices you were unsure about.
**The next work is the review of these findings (D44)**: create a plan for it —
`add <id> plan "Review of the init findings" --part-of <system or component> --section 'Goal=…' --section 'Approval=…'`
— with one `function` step per group of findings (`add-node … --part-of <plan> --status PLANNED`, ordered by
`depends_on`, the issues of a group named in the step's summary), and make the first step `current_node` and `next`
(`set-current`, `set-next`). The gate then passes without choosing an implementation item; implementation order is
decided when the review is done. On a refresh, the proposal shown before the commands is the diff (nodes added / updated / not rediscovered;
edges added). Finally commit the footprint (message naming the nodes created, e.g. `graph: init (core, order-flow,
d-001, tbd-01)`).

---

## `/graph:hydrate <node_id>`

Purpose: load the full 1-hop / 2-hop neighbourhood and produce the Impact Assessment Checklist
**before any code modification** (R2).

0. **Run the tool first**: `python3 ${CLAUDE_PLUGIN_ROOT}/skills/protocol/tools/graph_tool.py hydrate <node_id>` from the project root
   (`--dry-run` for a review that must not move `current_node`).
   It prints the whole checklist below (components, subgraph, files, constraints, re-examine set, existing
   capabilities, staleness in both layers, blast radius, unticked checks) and writes `current_node`. Present its
   output verbatim (the tool's tables stay English; your judgement, questions and proposals follow R4; a
   `WARNING: no item carries next` is acted on at `/graph:handover` step 1, not here); then do the human part: read every `exists` file it listed (the tool reports `exists` /
   `MISSING`; "read" is your act, not the tool's), judge the re-examine rows, decide whether any "existing
   capabilities" candidate (name / path overlap, computed by the tool) actually covers the task, and tick the boxes.
   Files loaded lists each node's **entity file first** (`entity (the node's text)`): read those before anything
   else — they hold the decisions, issues, plans and the state of work in progress (D36). A row marked
   `CHANGED OUTSIDE graph_tool` means the file was edited by hand; stop and report it. Steps 1–6 describe what the tool
   computes; do not recompute them (R9).
1. Resolve `<node_id>`; if absent, list the closest ids and stop. Do not guess.
2. Subgraph: hop 0 = the node; hop 1 = every target and every source of any edge kind
   (`part_of` both directions, `depends_on`, `affects`, `resolves`, `supersedes`, `refines`, `revises`); hop 2 = same expansion
   from hop 1. Record hop distance and the edge path.
3. Read every entity file, then every `docs` and `code_targets` path of every node in hops 0–2 in full (ranges for
   large files). A `decision` / `issue` node without an entity file (a graph not yet migrated) is read from its
   `source_ref` row in the registry file. Note missing paths.
4. Set `current_node` = `<node_id>`.
5. Staleness (F10 + D24). Two layers:
   - **Timestamp layer**: for each node in the subgraph, compare the newest git commit touching any
     `code_targets` with the newest touching any `docs` (registry file for decision/issue). Fall back to mtime
     without git. Flag code-newer-than-docs and missing paths.
   - **Content layer (D24)** — (a) and (c) compare registry *content* with the graph; (b) is a second timestamp
     comparison against related code (reported as "parent-code layer"), not a content check:
     (a) *Registry ↔ graph*: for every `config.registries[]` entry, scan its file for ids matching `id_pattern`.
         Ids present in the file and referenced from a document in `docs_scope` but with no node → "unindexed";
         nodes whose `source_ref` is absent from the file → "orphan source_ref".
     (b) *Docs-only structural nodes* (feature / function with empty `code_targets`): compared against the newest
         change in the `code_targets` of its non-component `part_of` parent and of every node it `affects`; if that
         code is newer than the node's `docs`, flag "docs-only node behind related code" naming the source node.
         Component parents are excluded (their roots change on every commit). Decisions / issues are excluded
         (drift is tracked by the re-examine set).
     (c) *Shipped registers*: when a registry file lives inside `code_targets` of some node (e.g. a
         `references/` register shipped with code), treat it as both code and registry — (a) applies and a
         mismatch is reported against that node.
6. Output the checklist in exactly this shape:

```markdown
## Impact Assessment Checklist — <node_id>

### System and requirements (always shown — D38; only when a system node exists)
| id | type | name | docs | affects | entity (read it) |
|----|------|------|------|---------|------------------|

### Components (always shown — R7)
| id | name | roots | overview doc | wip |
|----|------|-------|--------------|-----|

### Backlog (graph-wide, always shown — D33)
| kind | id | name | component | state | owner | trigger / parent | next |
|------|----|------|-----------|-------|-------|------------------|------|
Filter line + excluded counts per component; WARNING when nothing carries `next`.

### Subgraph
| hop | id | type | wip_status | path from origin |
|-----|----|------|------------|------------------|

### Files loaded
| node | kind (entity / docs / code_targets / test_targets) | path (docs may carry `#section`: read that section) | status (exists / MISSING / CHANGED OUTSIDE graph_tool) |
|------|----------------------------------------------------|------|--------------------------------------------------------|

### Constraints inherited from decisions
- <one bullet per visible decision in hops 0–2: source_ref and its Statement; folded decisions and resolved issues are hidden and
  counted ("History hidden …"); `hydrate --history` shows them>

### Decisions to re-examine
For each decision D in hops 0–1: affects(D) ∪ resolves(D) ∪ decisions that supersede / are superseded by D
∪ decisions that refine / are refined by D ∪ decisions attached (part_of) to the same feature/function.
| decision | why it may drift | related |
|----------|------------------|---------|

### Existing capabilities (R8)
Nodes across ALL components whose name / docs / code_targets overlap the task at hand.
| id | component | what it already provides |
|----|-----------|--------------------------|

### Stale docs (F10)
| node | code last changed | docs last changed | finding |
|------|-------------------|-------------------|---------|

### Blast radius
- Shared code_targets with other nodes: ...
- IN_PROGRESS / BLOCKED nodes in the subgraph: ...

### Pre-modification checks
- [ ] All hop-1 and hop-2 files read (or each MISSING row acknowledged)
- [ ] Existing capabilities reviewed; no duplicate implementation planned
- [ ] Decisions to re-examine acknowledged
- [ ] Stale docs acknowledged (will be updated in this change or logged as unresolved)
- [ ] No conflicting IN_PROGRESS work on shared code_targets
- [ ] current_node set
```

Only after every box can be ticked may code modification begin.

---

## `/graph:handover`

Purpose: the **completion gate** (D30). No handover document is written: `current_node` is the handover and the
successor's `/graph:hydrate <current_node>` output is the view. A pause is complete when `graph_tool.py gate` prints
`RESULT: OK`; until then it is not.

1. **Update the graph through the tool** (no hand edit of the JSON): `wip_status` of touched nodes (`set-status`); new
   nodes, edges, `docs`, `code_targets` found this session (`add` / `add-node`, `add-edge`, `add-doc`, `add-code`);
   `current_node` = the node the next session starts on — the next item to work on, not the one just finished
   (`set-current`; null only when nothing is PLANNED / IN_PROGRESS / BLOCKED); the `next` flag on that item
   (`set-next`). `next` cannot be set on a decision: when the pending item is a PLANNED decision, flag the node the
   decision is `part_of` (the feature or function that implements it) and make that node `current_node`. A feature or
   function gets a `wip_status` only once work on it is planned (`PLANNED`), started or done; leave it unset otherwise —
   a PLANNED decision `part_of` a feature does not make the feature PLANNED. Work-in-progress state goes onto nodes, never into prose
   elsewhere: what is done and the exact next edit into the node's entity (`append <node>`), anything unresolved as an
   issue attached where it belongs, with owner and trigger (`add <id> issue "<name>" --part-of <node> --owner … --trigger … --section 'Text=…' --section 'Source=…' --new-not-duplicate "<why>"`, or `set-issue` on an existing one).
2. **Growth check (F2')**: for each feature/function in the subgraph, propose a split when
   (a) attached decision+issue nodes ≥ `config.growth_threshold` — computed by `check`; or (b) a decision's scope covers
   only part of the node's `code_targets`, or (c) its design document gained ≥ 2 top-level sections describing separate
   behaviours — (b) and (c) are judged by hand and, when proposed, marked `(manual)`. On approval: create `function` children with `part_of` the node, move the relevant `docs`,
   `code_targets` and decision/issue attachments to them, leave the parent with overview docs only.
   **System, component, group (D52)** are measured by `check` too, but never split: at the threshold propose attaching
   each decision / issue to the lower node it concerns (`remove-edge <id> part_of <node>`, then `add-edge <id> part_of
   <lower node>`), or ask the user which component or group is missing (R8).
   **Regrouping (D39, D43)**: `check` proposes regrouping a node with more structure children than
   `config.child_threshold`. Restructuring is done only with `move <node> <new-parent> --reason …`,
   `group <id> <type> "<name>" --under <parent> <child> … --reason …` (insert a layer) and
   `dissolve <node> --map <referrer>=<target> … --reason …` (children to the parent, the node kept as hidden history;
   the command refuses while a reference is unmapped). Each is a proposal applied on approval; the reason is written to
   the entity logs. The `Structure model` findings of `check` (code without a leaf, contract missing, tests without a
   node, missing expectations, rank order, contracts newer than their tests) touching this session's nodes are
   acknowledged: fixed now, or recorded as issues with owner and trigger.
3. **Fold check (D31, D37)**: a candidate is a decision that is a `supersedes` target, has no other live in-edges (a `refines` or `revises` in-edge is live, u46, D45) and
   is not IN_PROGRESS / BLOCKED / FOLDED. On approval, `graph_tool.py fold <victim> <survivor>` **hides** it: the victim
   keeps its node and entity file, gets `wip_status: FOLDED`, the survivor `supersedes` it and inherits its `affects`.
   Folded decisions are hidden from hydrate by default (history count; `--history` shows them). Resolved issues need no
   fold — they are hidden by `issue_status: resolved`; transferred issues stay visible. Nothing is deleted.
4. **Staleness (F10 + D24)** as in hydrate step 5 (both layers), over the touched nodes.
5. **Fidelity (R3)** in the entity files: every explicit technical decision and its reason, every identifier chosen
   or renamed (variable, function, class, file, config key, schema field, enum value, CLI flag), the option chosen and
   the options rejected, the user's words quoted verbatim (`append`). Never "refactored X" or "various fixes".
6. **Commit** every change (the user pushes). Code commits made during the work may or may not include graph changes;
   this commit carries whatever is left. Each commit message names the node or registry ids it concerns (the gate
   warns about commits that name none).
7. **Run `graph_tool.py gate`.** On `RESULT: FAIL` fix each FAIL row and run it again; never report the pause as
   complete while it fails. Report the gate table, every WARN row, and the resume command
   `/graph:hydrate <current_node>` to the user.

Growth and fold are proposals in the interaction language; they are never applied silently.

## `/graph:compact`

`graph_tool.py check` → present fold candidates in the interaction language → on approval
`graph_tool.py fold <victim> <survivor>` per candidate (each run re-validates). Useful after a batch of registry updates.

---

## Enforced rules

| Rule | Content |
|------|---------|
| **R1 Cross-reference validation** | Executed by `graph_tool.py validate`; the checks are: `nodes[k].id == k` (fix the key, never the id). Every target of `part_of` / `depends_on` / `affects` / `resolves` / `supersedes` / `refines` / `revises` and `current_node` exists. No self-edges. `part_of` ≤ 1 and acyclic. `resolves` only decision → issue, and its target has `issue_status: resolved`; `supersedes`, `refines` and `revises` only decision → decision. `source_ref` matches some `config.registries[].id_pattern` when registries are defined. Non-component `code_targets` and `test_targets` fall under the union of component `code_targets`. At most one `system`; when it exists every component is `part_of` it; a `requirement` is `part_of` the system; a `group` is `part_of` a component or group and its `class` is a `config.classes` id (D38). Schema-valid (run `python3 -c "import json,jsonschema;jsonschema.Draft202012Validator(json.load(open('${CLAUDE_PLUGIN_ROOT}/skills/protocol/schema/graph_schema.json'))).validate(json.load(open('dependency_graph.json')));print('OK')"` when available; otherwise check manually and say so). Schema self-test: `python3 ${CLAUDE_PLUGIN_ROOT}/skills/protocol/schema/fixtures/run_fixtures.py` (positive + negative fixtures; must print all PASS). |
| **R2 Hydration** | If `dependency_graph.json` exists, never modify code before `/graph:hydrate <node_id>` of the relevant node with every pre-modification check ticked. If the node does not exist, create it first (init refresh or manual addition passing R1). If the user explicitly asks to skip, state the risk in one sentence, record the skip as an issue node (`add <id> issue …` with owner and trigger), proceed. |
| **R3 Handover fidelity** | Nothing a successor needs lives outside the graph and its entity files (D30): verbatim decisions and reasons, identifiers chosen or renamed, options rejected and the user's words go into the entity of the node they concern; anything unresolved is an issue node with owner and trigger. |
| **R4 Interaction language** | Every question, recommendation table, approval request, proposal (split / fold / component) and checklist shown to the user is written in `config.interaction_language` (inferred from CLAUDE.md and the user's messages when unset). Graph contents, entity files, generated views and SKILL text stay English. |
| **R5 The graph is the source; structure is never invented** | `/graph:init` never generates `task`. The classification (`config.classes`, groups) and the system's premises come from the project's own documents or from the user's answers and are never invented (D38, D48); existing design documents are imported, after which the graph is their source. A leaf is one class, created only for code a document references (D39). Decision / issue nodes exist only when referenced from a document in scope or from registry text of a referenced id. Every decision / issue is attached (`part_of`) to ≥ 1 structure node. |
| **R6 Footprint** | The skill writes only to: `dependency_graph.json`, the entity files under `docs/entities/`, the generated views (`config.views[].path`), `.context/graph_tool.log` (tracked in git) and a commands file under `.context/` for `apply`, the marked block in `CLAUDE.md`, the marked block in `.gitignore`, and the path the user names for `export`. Never design docs (`import-doc` only reads them), registries, source code, handover documents, `.claude/settings*.json`, or Claude memory. A write outside the footprint is refused and reported. |
| **R7 Always-visible top layer** | Hydrate output begins with the system and its requirements (when a system exists) and the table of all `component` nodes, regardless of hop distance. |
| **R8 No reinvention** | Before proposing any new feature or function, search `nodes` (name, docs, code_targets) across all components and present matches. Never propose a new component autonomously; that is a user decision. Violations are recorded as issue nodes (owner and trigger). |
| **R9 Numbers come from the tool** | Any id, hop, count, path status, timestamp or candidate list shown in a checklist or proposal must be copied from `graph_tool.py` output, never retyped or recomputed by hand. A pause is complete only when `graph_tool.py gate` prints `RESULT: OK` (D30). If the tool cannot run (no python3), say so and mark every such value `(manual)`. |
| **R10 Record, then ask** (D34 R-a) | Once a graph exists, a question to the user is asked only after the node it concerns is written (the question itself `append`ed to that node, or a new issue node; a question that concerns no node goes on the component the work is in, or becomes a new issue), and the question cites the node id. The answer is written to the same node before any work continues, with the user's words verbatim (the entity text is English; the question as asked and the user's words stay in the language they were written in). Before the graph exists (`/graph:install`, the first `/graph:init`) the proposal table is the question and the commands run on approval are its record (config, entity files, operations log). |
| **R11 Plans are nodes** (D34 R-b) | A plan is a `plan` entity (`add <id> plan … --section 'Goal=…' --section 'Approval=…'`) attached to what it plans; each not-yet-started step is a `function` node `part_of` the plan with `wip_status: PLANNED`, ordered by `depends_on`; the step in progress carries `next` and is `current_node`. A step is closed with `append` (what was done, commit ids) then `set-status DONE`. Work starts only after the Approval section records the user's approval. A project rule that plans must be written under `docs/` is met by the plan entity in `docs/entities/`; no separate plan file is written. Before a graph exists (`/graph:install`, the first `/graph:init`) such a project rule is followed as it stands; once init has run, plans are plan entities. |
| **R12 Everything through a command** | Every change to the store (graph, entity files, views, config) is made by a `graph_tool.py` command documented here, so that another session or project gets the same result from the same input. No hand edits, no ad-hoc scripts; when an operation has no command, the command is added first (with a test), then used. |
