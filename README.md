# TRIP Explorer Workflow

![Version](https://img.shields.io/badge/version-0.19.0-blue)

![Agent Skills](https://img.shields.io/badge/Agent_Skills-SKILL.md-6f42c1)
![Python required](https://img.shields.io/badge/Python_required-no-success)
![Providers](https://img.shields.io/badge/providers-configurable-10A37F)

## What is TRIP Explorer?

TRIP Explorer is a structured, manager-gated engineering workflow for AI coding
agents. It keeps one active host agent responsible for the user conversation,
decisions, integration, and completion while configurable specialist agents
explore the repository, challenge plans, implement bounded changes, review the
code, and verify the final candidate.

The workflow is distributed using the [`SKILL.md`](https://agentskills.io/home)
format. A skill is simply a folder of instructions that a compatible coding
agent can discover and follow. You copy the skill folders into your project,
then start setup from your normal agent chat. Normal installation and upgrading
require Git and an installed coding agent with repository access—not Python.

For a machine with a trusted, qualified workflow, [global setup](trip-explorer-install/SKILL.md#optional-global-use)
lets you invoke the skill in a Git checkout without adding project skills,
configuration or an `AGENTS.md`. TRIP discovers the project's checks from
its files and keeps task reports in the active worktree. Project-local
installation remains the default.

This project is inspired by and adapted from
[PiLastDigit/TRIP-workflow](https://github.com/PiLastDigit/TRIP-workflow). It
retains TRIP's core idea—think before coding and put implementation through
review and verification—but adds a configurable multi-agent harness, stronger
manager gates, provider-neutral role selection, explicit preflight, and
customization-aware upgrades.

If this is your first installation, follow these sections in order:

1. [Requirements](#requirements)
2. [Step-by-step installation](#step-by-step-installation)
3. [Verify the installation](#verify-the-installation)
4. [Troubleshooting installation](#troubleshooting-installation), if needed
5. [Run your first task](#run-your-first-task)

Everything after that is reference material explaining the workflow, role
harness, provider configuration, and upgrade process in more depth.

CLI compatibility is capability-based: there is no built-in version allowlist.
Use a built-in, native-agent, or custom CLI adapter that passes the selected
profiles' live preflight. Dated [tested CLI snapshots](#installed-cli-compatibility)
record evidence, not a fixed list of permitted releases. See
[release notes](RELEASE_NOTES.md) and the
[optional maintenance tools](#optional-maintenance-tools) for commands.

## Why this variation?

The original TRIP workflow is intentionally simple and uses `ARCHI.md` as its
durable architecture memory. This variation keeps the workflow small while
making a few different choices:

- The repository's root `AGENTS.md` is the durable, agent-readable guidance
  file. No `ARCHI.md`, `ARCHI-rules.md`, or workflow-owned documentation tree is
  created.
- The agent running the workflow remains the manager. Manager authority is
  never delegated or selected during installation.
- Explorer, planning, implementation, review, and final verification can use
  different providers or models selected by the user. Explorer launches only
  under deterministic scope or evidence conditions rather than between every
  workflow phase.
- Every selected profile must prove that it is actually invokable before any
  installation state is written.
- Existing project guidance and workflow customizations are preserved across
  upgrades instead of being overwritten.

The user-facing surface remains deliberately small:

| Skill | Purpose |
| --- | --- |
| `$trip-explorer-init` | Inspect the repository, propose guidance, select and verify role agents, then initialize the workflow. |
| `$trip-explorer-workflow` | Plan, obtain approval, implement, review, verify, and report through one manager-owned flow. |
| `$trip-explorer-upgrade` | Compare, approve, and apply a newer package without overwriting project-owned state. |

## Requirements

Before installing, you need:

- a project that is already a Git repository;
- a local checkout or downloaded copy of this repository;
- at least one coding agent that can read project files and follow `SKILL.md`
  skills; and
- any provider login or subscription needed by the models you want to assign.

One agent and one model are enough to start. You do not need five separately
installed agents, Claude plus Codex, cmux, or Python. You can assign the same
working agent/model to every delegated role and introduce more model diversity
later.

## Step-by-step installation

The easiest installation method is to open the target project in your coding
agent, point it at this package, and ask it to perform the installer skill. The
agent handles skill-directory discovery and copying; you remain responsible for
the project-policy, model-selection, live-call, and installation approvals.

The manual copy method remains available when the agent cannot read both
repositories.

### Recommended: ask your agent to import the workflow

#### 1. Get this package

Clone or download this repository and note its absolute path. The examples
below assume it is at `/path/to/trip-explorer-workflow` and your target project
is at `/path/to/your-project`; replace both with real paths.

The installer entry point is:

```text
/path/to/trip-explorer-workflow/trip-explorer-install/SKILL.md
```

#### 2. Open the target project and check access

Open `/path/to/your-project` as the active workspace in your coding agent. The
agent needs:

- read access to the TRIP Explorer checkout; and
- write access to the target Git repository.

If the agent is sandboxed, add the TRIP Explorer checkout as another readable
workspace folder or approve read access when the agent requests it. Keeping the
target project as the active workspace makes it less likely that installation
files will be written into this source repository by mistake.

#### 3. Give the agent the import request

For an agent that reliably follows local skills, this short request is usually
enough after replacing the source path:

```text
Install the TRIP Explorer workflow into the current Git repository from:

/path/to/trip-explorer-workflow/trip-explorer-install

Read that directory's SKILL.md completely and perform its Fresh installation
process. Preserve existing files, keep this agent as manager, do not require
Python, do not create ARCHI.md, and pause for every approval required by the
installer and init skills.
```

If the agent tends to improvise instead of following local instructions, use
this explicit request:

```text
Import the TRIP Explorer workflow into the current Git repository from:

/path/to/trip-explorer-workflow/trip-explorer-install

Read the source SKILL.md completely and follow its Fresh installation process.

Treat the current Git repository as the target. Determine the project-local
skill directory supported by this host and copy trip-explorer-init,
trip-explorer-workflow, and trip-explorer-upgrade without overwriting existing
skills or installation state. Then read the copied trip-explorer-init/SKILL.md
completely and perform it.

Do not use scripts/install.py as the interactive installer. Do not require
Python. Do not create ARCHI.md, ARCHI-rules.md, or a workflow-owned
documentation tree. Preserve an existing AGENTS.md and show me an exact patch
for missing guidance; if AGENTS.md is absent, show me the complete proposed
file. Do not change AGENTS.md without my explicit approval.

Keep this active host agent as manager. Ask me to choose the adapter, provider,
exact model, effort, and supported options for Explorer, Plan reviewer,
Implementer/fixer, Code reviewer, and Final verifier. Never silently choose or
substitute a provider or model.

Show me the planned live preflight calls and warn me about provider quota
before running them. Do not write installation state unless every required
profile passes. Before applying the installation, show me the complete
AGENTS.md proposal, role matrix, project configuration, adapters, preflight
summary, and exact paths. Wait for my explicit installation approval and
validate the installed state before reporting completion.

Do not commit, push, tag, publish, release, run a device, or make unrelated
project changes.
```

The source `SKILL.md` is authoritative once the agent reads it. The detailed
prompt prevents a generic “copy these files” interpretation and makes the
required approval boundaries visible from the beginning.

#### 4. Check the agent's proposed bootstrap

Before interactive setup begins, the agent should:

1. confirm the exact source and target Git repository;
2. inspect the target's current status and existing guidance;
3. identify the project skill directory supported by the active host;
4. check for an existing or partial TRIP Explorer installation;
5. copy only the three bootstrap skills without overwriting existing paths; and
6. read and begin the copied `trip-explorer-init/SKILL.md`.

After that, continue with [Complete interactive setup](#complete-interactive-setup).

### Manual bootstrap fallback

Use this method when your agent cannot read the TRIP Explorer checkout and the
target repository in the same session.

#### 1. Choose the skill directory your agent reads

The skill directory belongs inside the project you want to configure. Common
layouts include:

| Host setup | Typical project skill directory |
| --- | --- |
| Agents using the shared project convention | `.agents/skills/` |
| Claude Code | `.claude/skills/` |
| Another `SKILL.md`-compatible agent | The project skill directory documented by that agent |

Choose one directory that your active host agent actually discovers. If you do
not know which one it uses, ask it before copying anything:

> Where do you discover project-local `SKILL.md` skills in this repository?
> Give me the exact directory path, but do not create or modify anything yet.

This question matters because setup itself is a skill: it cannot run until the
host can find `trip-explorer-init/SKILL.md`.

#### 2. Copy the three skill folders

For a project using `.agents/skills/`:

```bash
mkdir -p /path/to/your-project/.agents/skills
cp -R /path/to/trip-explorer-workflow/trip-explorer-install/assets/templates/trip-explorer-init \
      /path/to/trip-explorer-workflow/trip-explorer-install/assets/templates/trip-explorer-upgrade \
      /path/to/trip-explorer-workflow/trip-explorer-install/assets/templates/trip-explorer-workflow \
      /path/to/your-project/.agents/skills/
```

For Claude Code using `.claude/skills/`:

```bash
mkdir -p /path/to/your-project/.claude/skills
cp -R /path/to/trip-explorer-workflow/trip-explorer-install/assets/templates/trip-explorer-init \
      /path/to/trip-explorer-workflow/trip-explorer-install/assets/templates/trip-explorer-upgrade \
      /path/to/trip-explorer-workflow/trip-explorer-install/assets/templates/trip-explorer-workflow \
      /path/to/your-project/.claude/skills/
```

Use one destination, not both, unless your host documentation explicitly
requires both. The destination should now contain:

```text
<your-agent-skill-directory>/
├── trip-explorer-init/SKILL.md
├── trip-explorer-upgrade/SKILL.md
└── trip-explorer-workflow/SKILL.md
```

#### 3. Start setup from your agent chat

Open `/path/to/your-project` in your coding agent and invoke the init skill using
the syntax supported by that host. For example:

```text
$trip-explorer-init MyProject
```

Some hosts expose skills as slash commands instead:

```text
/trip-explorer-init MyProject
```

The `$` or `/` is host syntax; do not type both. If the skill is visible but
your agent does not support either form, use this plain-language fallback:

> Read the project-local `trip-explorer-init/SKILL.md` completely and perform
> it for this repository using the project name MyProject.

If your agent cannot locate that file, stop and correct the copy destination
before proceeding.

## Complete interactive setup

The following steps are the same whether the agent imported the workflow or you
copied the bootstrap skills manually.

### Answer the setup questions

Init pauses for real user decisions; it does not silently invent project policy
or choose models. You will be asked about:

- missing project guidance to propose for `AGENTS.md`;
- the project's normal verification commands;
- test-coverage expectations;
- Markdown (`md`) or HTML (`html`) task plans and reports;
- whether optional cmux role consoles should be used; and
- the installed agent/provider/model to use for each delegated role.

The report choice is stored in `reports.format`. HTML reports are self-contained,
readable offline, and presented as clickable absolute file links; cmux users can
open them in the embedded browser. Installation asks for a format, and upgrade
offers to keep or change it. Existing task records retain their format on resume.
The [report contract](trip-explorer-install/assets/templates/trip-explorer-workflow/references/reports.md)
owns artifact layout and presentation; instructions and machine receipts keep
their existing formats. No browser settings or preview server are required.

The coverage choice controls what the workflow expects on future tasks:

| Choice | What it means |
| --- | --- |
| `minimal` | Default to no new tests; allow at most one cheap causal test when it is clearly justified. |
| `moderate` | Expect focused causal coverage for meaningful changed behavior using existing test seams. |
| `extensive` | Expect comprehensive relevant success, failure, boundary, regression, and interaction coverage where existing deterministic seams permit. |

No choice authorizes the workflow to create a new test framework, add a
dependency, or run a simulator, emulator, or physical device without separate
approval.

Coverage does not mean one new test per bug. Reuse or repair sufficient tests;
add a bug-fix test only for a genuine behavior-coverage gap. The
[behavior-testing guidance](trip-explorer-install/assets/templates/trip-explorer-workflow/references/behavior-testing.md)
covers meaningful TDD, valid exact-contract assertions, and existing-test changes.

The workflow’s [explanation and correction guidance](trip-explorer-install/assets/templates/trip-explorer-workflow/references/guidance-quality.md#explanations-the-user-can-assess)
uses a softened STE readability target, evidence-grounded explanations, and
explicit repair-versus-replanning decisions. Review preserves the accepted
completion criteria and finding dispositions.

For cmux, choose `auto` if you are unsure. cmux is an optional terminal tool
that can show delegated CLI agents in separate panes. If it is not installed or
does not work, the workflow continues directly without it.

#### Only one agent or model installed?

That is a supported starting point. Select the same detected adapter and exact
model for Explorer, Plan reviewer, Implementer/fixer, Code reviewer, and Final
verifier. Init may warn that review diversity is weaker; that is a warning, not
a failed installation. Each role still receives a separate logical session and
the required authority. You can select different providers or models in a later
approved reconfiguration.

The role authority and session rules are fixed for safety; you are choosing who
fills each role, not weakening the role:

| Role | Required authority | Required session |
| --- | --- | --- |
| Explorer | Read-only | Retained |
| Plan reviewer | Read-only | Retained |
| Implementer/fixer | Workspace write | Retained |
| Code reviewer | Read-only | Retained |
| Final verifier | Read-only | Always fresh |

### Allow the live preflight

Before writing installation state, init shows the unique model profiles it
needs to test and warns that the calls may use network access or provider quota.
The tests use small nonce prompts and disposable repositories to confirm that
the exact models are authenticated, invokable, and able to honor their assigned
authority and session behavior.

Useful terms you will see during setup:

| Term | Meaning |
| --- | --- |
| Host or manager | The coding agent currently talking to you and controlling the workflow. |
| Adapter | The safe invocation method for a provider or installed agent, such as the Codex CLI, Claude CLI, AGY, a native agent mechanism, or a structured custom CLI. |
| Profile | One exact adapter, provider, model, effort, authority, and session combination selected for a role. |
| Preflight | A real but minimal invocation proving that the selected profile works before installation. |
| Receipt | A normalized evidence record. `preflight.json` carries installation evidence. New machine qualification results live outside the package and checkout. |
| Retained session | The role keeps or can be rehydrated with its prior role context for follow-up work. |
| Fresh session | A new role invocation with no inherited reviewer thread; required for final verification. |
| Read-only / workspace-write | Whether the role may only inspect the repository or may modify its assigned files. |

If a profile fails, installation stops before writing workflow state. Fix the
provider login, model name, executable, or capability and retry; init never
silently substitutes another model.

### Review and approve the complete proposal

After every profile passes, init shows:

- the exact `AGENTS.md` patch or complete proposed new file;
- the project configuration and test policy;
- the role-to-profile matrix;
- the adapter definitions;
- a summary of successful preflight receipts; and
- every path it will create or update.

Read this as you would an installation summary from any other tool. Existing
`AGENTS.md` content must remain intact. Approving setup does not authorize a Git
commit, push, release, device run, or unrelated project change.

## Verify the installation

Init should explicitly report that installed-state validation passed and that
the workflow is ready. You can also confirm these human-visible signals:

- the three `SKILL.md` files remain under the skill directory used by your
  host;
- `.agents/trip-explorer/manifest.json` exists;
- `.agents/trip-explorer/config.json`, `adapters.json`, and `preflight.json`
  exist;
- `AGENTS.md` is unchanged unless you approved the exact patch; and
- `.local/trip-explorer/` is ignored by Git.

From the project root, this command should print the ignored runtime directory:

```bash
git check-ignore .local/trip-explorer/
```

If setup installed the optional runtime helpers and Python happens to be
available, you may run the deterministic validator too. It is not required for
an agent-native installation:

```bash
python3 .agents/trip-explorer/bin/validate_installed.py --project .
```

Do not treat a partial file tree or an unfinished question as a successful
install. Init is complete only after the final validation passes.

### First use in a checkout

Before writing a task report, prompt or preflight record, the manager prepares
`.local/trip-explorer/<context_id>/` in the active Git checkout. This also works
after a fresh clone or when the workflow and its profiles are installed globally.
The global workflow reads existing project guidance and build commands without
creating a project installation. Read-only audits skip setup.

If Git does not already ignore the runtime area, setup appends
`/.local/trip-explorer/` to the exclude file found by
`git rev-parse --git-path info/exclude`. Linked worktrees share that file and
keep separate task directories. Setup preserves `.gitignore` and existing
reports. It stops on tracked runtime files, unsafe paths, conflicting ignore
rules or insufficient permissions.

For a read-only check, run the [storage helper](trip-explorer-install/scripts/runtime_storage.py)
with `--project .` from the Git root. The manager uses `--prepare` and
`--context-id` for authorized writes. See the [storage procedure](trip-explorer-install/assets/templates/trip-explorer-workflow/references/reports.md#first-use-storage)
for hosts without Python.

## Troubleshooting installation

### The agent cannot read the source checkout

Keep the target repository as the active workspace, then add the TRIP Explorer
checkout as a second readable workspace folder or approve the agent's request
for read access. If the host cannot expose both locations, use the
[manual bootstrap fallback](#manual-bootstrap-fallback). Do not grant write
access to unrelated directories merely to complete the import.

### The agent starts installing into the TRIP Explorer source repository

Stop before approving writes. Reopen the project that should receive the
workflow as the active workspace and repeat the import request, naming the
current Git repository as the target. The TRIP Explorer checkout is the source,
not the installation target.

### The init skill is not recognized

The skill folders are probably in a directory your host does not scan. Confirm
that the selected project skill directory contains
`trip-explorer-init/SKILL.md`, restart or refresh the host if its documentation
requires that, and use the plain-language invocation shown above.

### A provider executable exists, but preflight says it is unauthenticated

Log in using that provider's normal CLI or application flow, then retry the
failed profile. The presence of an executable alone does not prove that it can
invoke the requested model.

### The requested model is rejected or falls back to another model

Use the exact model name exposed by the selected provider and retry. A fallback
is intentionally treated as failure because installation must not claim that a
different model was verified.

### A read-only or retained-session capability fails

Choose an adapter that can enforce the fixed role contract. Do not weaken a
review role to workspace-write or make the Final verifier resume an existing
thread merely to get through setup.

### cmux is missing or unavailable

Run `python3 .agents/trip-explorer/bin/cmux_observer.py --mode auto probe`.
It reports connectivity evidence without creating workspaces or launching roles.
An installed cmux can be inaccessible because of the tool sandbox or cmux's
process-ancestry access policy. `auto` and `on` use the same probe; `on` does not
bypass access controls. Follow the [workflow recovery contract](trip-explorer-install/assets/templates/trip-explorer-workflow/SKILL.md#optional-cmux-role-consoles)
for an approved host-side probe, explicit originating workspace, and safe fallback.
Recovery never changes cmux settings automatically. Use `off` to skip probes.

### Setup reports a partial installation

Do not delete project files blindly. Ask the active agent to inventory the
three skill directories and `.agents/trip-explorer/`, identify which paths
predated the current attempt, and propose a safe reconciliation before retrying.

### The target already has TRIP Explorer installed

Do not overwrite it or repeat Fresh installation. Obtain the newer package in
an ignored staging directory and follow
[Upgrade without losing project customization](#upgrade-without-losing-project-customization).

## Run your first task

Start from the project root in the same host-agent chat. For example:

```text
$trip-explorer-workflow Add validation and a clear error message when an empty
project name is submitted.
```

Use your host's slash-command form or the same plain-language skill fallback if
needed. The default first run follows this sequence:

1. The manager performs a bounded repository scope census and launches Explorer
   only when the deterministic activation gate is met.
2. The manager presents a concrete plan after independent Plan review.
3. The manager asks “Approve and implement revision N within this scope?” A yes
   approves that revision and authorizes the scoped work. You can also request
   changes, accept the plan for later, or decline.
4. The configured Implementer/fixer makes the bounded changes.
5. Independent Code review, applicable checks, and a fresh Final verifier
   inspect the candidate.
6. The manager compares the delivered behavior with your actual request and
   reports what is verified, unverified, or still incomplete.

The manager can resume using the original grant and matching plan. A material
change outside its scope returns for one decision on the revised plan.
Git integration, publication, device runs and destructive operations each
require authority for that action.

## The heart of the workflow: `AGENTS.md`

Installed agents need durable project facts: where authoritative documentation
lives, which conventions matter, which commands provide useful evidence, which
platform checks are manual, and what authority the workflow does or does not
have. This project uses the established `AGENTS.md` convention for that context.

### When `AGENTS.md` already exists

Init reads it completely and preserves it. If essential guidance is missing,
init presents one exact proposed patch and waits for explicit approval. It does
not replace, silently rewrite, or expand the file into an architecture
encyclopedia.

### When `AGENTS.md` does not exist

Init derives a concise proposal from repository evidence, shows the complete
file, and waits for approval before creating it. Agent-specific files may point
to `AGENTS.md` when their host requires that, but init does not duplicate or
overwrite existing instructions.

Upgrade never edits `AGENTS.md`.

## How setup works behind the scenes

You do not need to perform the following mechanics yourself. They explain what
the setup conversation is checking before it reports success.

1. **Validates the target** — resolves the exact Git root, inventories existing
   instructions and changes, and rejects escaping or symlinked destinations.
2. **Understands the project** — discovers relevant guidance, verification
   commands, documentation ownership, manual boundaries, and optional cmux
   preference from repository evidence and user input.
3. **Proposes guidance** — preserves an existing `AGENTS.md` or presents the
   exact new file when one is needed.
4. **Collects project policy** — asks for `minimal`, `moderate`, or `extensive`
   automated-test expectations. No level silently authorizes new test
   infrastructure, simulator/emulator runs, or device checks.
5. **Configures delegated roles** — pauses for the user to choose the provider,
   adapter, exact model, effort, and supported options for every specialist
   role.
6. **Runs live preflight** — proves that every unique selected profile can be
   invoked with its required authority and session behavior.
7. **Shows one final proposal** — displays the guidance patch, role matrix,
   adapters, normalized probe evidence, configuration, and exact paths before
   requesting installation approval.
8. **Installs coherently** — writes the complete package and versioned base as
   one staged unit, validates it, and rolls back only artifacts created by the
   failed attempt if anything goes wrong.

Nothing silently chooses a provider or model. A failed or ambiguous probe
blocks installation and lets the user correct the profile, retry, select a
different profile, or abort.

## The multi-agent harness

The host agent stays active as manager throughout the workflow. Installation
configures these five delegated roles:

| Role | Authority | Session | Responsibility |
| --- | --- | --- | --- |
| Explorer | Read-only | Retained | Resolve a bounded repository-evidence question when the deterministic gate activates. |
| Plan reviewer | Read-only | Retained | Independently challenge the proposed plan. |
| Implementer/fixer | Workspace write | Retained | Implement approved, bounded ownership and accepted repairs. |
| Code reviewer | Read-only | Retained | Review the integrated candidate independently. |
| Final verifier | Read-only | Fresh | Verify the frozen final candidate without inheriting another role's thread. |

The same model may serve more than one role, but each role gets a separate
logical session. Init warns when the writer and every reviewer use the same
model because model diversity is weaker, but it does not prohibit that choice.

```mermaid
flowchart TD
    U["User"] --> M["Active host agent<br/><b>Manager</b>"]
    M --> G{"Explorer activation<br/>condition met?"}
    G -->|"yes"| E["Explorer<br/>read-only · retained while needed"]
    G -->|"no"| P["Manager drafts plan"]
    E --> P
    P --> PR{"Plan reviewer<br/>read-only · retained"}
    PR -->|"changes requested"| P
    PR -->|"approved"| A{"Approve and implement<br/>this revision?"}
    A --> I["Implementer/fixer<br/>workspace-write · retained"]
    I --> M
    M --> CR{"Code reviewer<br/>read-only · retained"}
    CR -->|"accepted findings"| I
    CR -->|"approved"| V{"Final verifier<br/>read-only · fresh"}
    V -->|"eligible repair"| R["Writer repairs and build owner refreshes checks"]
    R --> D{"Dedicated retained recheck"}
    D -->|"approved"| V
    D -->|"unresolved"| U
    V -->|"no allowance or unavailable"| U
    V -->|"verified"| F["Manager checks request<br/>and reports completion"]
```

The diagram shows the default path. You can override recommendations at any
stage. Ordinary production work uses one manual decision after independent plan
review. An existing scoped program grant can cover that decision. A plan-only
reply holds edits until the user authorizes implementation.

## Provider and model selection

### Change roles for one conversation

Tell the manager which role and model to use. For example, “For this
conversation, use Astra High for plan review and final verification. Leave
everything else as configured.” To undo one choice, say “Restore the default
plan reviewer.” To undo all of them, say “Clear my session role overrides.”

The manager applies each choice across tasks in this conversation. New
conversations start with the saved assignments. Project and global defaults
stay unchanged. A change starts a new provider session for the affected role
and preserves findings and review counts.

The chosen profile must be qualified for the role's permissions and session
mode. A final verifier always starts fresh. The launcher's session selector
supports built-in CLIs. Native agents use the host and custom adapters need a
manual procedure. A missing or stale profile prompts a specific qualification
decision. See [session role overrides](trip-explorer-install/assets/templates/trip-explorer-workflow/SKILL.md#session-role-overrides)
for how the manager checks and launches the selected profile.

### Configure default profiles

TRIP includes CLI adapters for Codex, Claude and Google Antigravity (AGY).
Other installed agents and models can be configured through either:

- a host-native agent mechanism; or
- a structured custom CLI adapter consisting of an executable and argument
  array.

Custom adapters are data, not shell scripts. They cannot contain evaluated
shell commands, command substitutions, unknown placeholders, or stored
credentials. Profiles and adapters declare whether they can enforce read-only
or workspace-write authority and whether they support fresh or retained
sessions.

Before installation writes, init shows the unique live calls it intends to
make and warns that they may use network access or provider quota. For each
unique profile it verifies:

- the adapter and real executable or native mechanism;
- authentication when a non-mutating status check is available;
- acceptance of the exact requested model and supported effort/tier;
- an exact random-nonce response with no reported fallback;
- enforced read-only or workspace-write authority as required;
- resume support for retained roles; and
- a genuinely fresh invocation for the final verifier.

Successful receipts contain normalized evidence, not credentials, raw logs,
environment dumps, or hidden reasoning. Runtime role resolution fails closed if
the installed provider, model, authority, session, or preflight evidence no
longer matches.

### Google Antigravity CLI

Choose AGY for any delegated role after its exact profile passes
[headless preflight](trip-explorer-install/assets/templates/trip-explorer-init/SKILL.md#google-antigravity).
The active host remains manager. A project can mix providers without changing
existing assignments. For example, an entry under `adapters` can look like this.

```json
{
  "agy-cli": {
    "kind": "builtin-cli", "builtin": "agy", "provider": "google", "executable": "agy",
    "capabilities": {
      "read_only": true, "workspace_write": true, "resume": true, "fresh_session": true
    }
  }
}
```

Set the profile's `adapter` to `agy-cli`, its `provider` to `google` and choose
the exact model and effort from `agy models`. Omit service tier. Confirm
capabilities in a disposable repository before recording them. Use
`agy usage --json` to check capacity where available.

The [headless CLI](https://antigravity.google/docs/cli/headless/) receives
session-only [permission rules](https://antigravity.google/docs/cli-permissions/)
on each turn. The adapter requests workspace reads and denies writes for
read-only roles. It allows writers to edit workspace files while denying edits
to `.git`, `.agents`, `.gemini` and `.local/trip-explorer`. It denies shell
commands, MCP and URL tools for every role. The manager runs
checks and verifies the actual edits because a denied tool can still yield a
successful response. These are CLI tool restrictions, without a separate OS
sandbox guarantee.

### Installed CLI compatibility

The workflow admits **capabilities proven by exact-profile preflight**, not
version numbers. Neither the role resolver nor the built-in runner has a CLI
version allowlist, minimum, or maximum. An unlisted release can use the existing
adapter without a workflow release when it preserves the required interface and
passes the same preflight. A version change makes saved runtime evidence stale;
it does not by itself mean that the new version is unsupported.

| Available interface | How to follow the workflow |
| --- | --- |
| Codex, Claude or AGY accepts the built-in invocation and result contract | Use the built-in adapter and qualify the exact selected profiles. |
| Another CLI, or a version with different arguments/output | Configure a structured custom CLI adapter and prove the same role capabilities and clean-result contract. |
| The host supplies suitable native agents | Use a native-agent adapter and prove authority, exact model selection, retained continuity, and fresh verification through the host. |
| No available adapter can enforce a required role capability | Stop that role and report the missing capability; select a capable setup with the user before proceeding. |

Every participating setup must preserve enforced read-only review,
workspace-write implementation, exact retained-session resume, fresh final
verification, the selected model/options, and trustworthy completion and final
results. Help output and a successful nonce response alone cannot prove all of
these. Do not accommodate a CLI by dropping authority flags, treating a prompt
as a permission boundary, silently substituting models, or retrying an ambiguous
invocation. Custom adapters can translate a different interface; they cannot
create missing provider capabilities.

Structured argument arrays alone do not parse arbitrary output or discover a
custom CLI's first session ID. The generic runner's first custom completion
receipt leaves `native_session_id` unset. A custom adapter/wrapper must deliver
a clean result and a separately verifiable exact-session handoff through a
documented manager procedure. Without that evidence it cannot qualify for a
retained role; a model's claim that it remembers a session is insufficient.

Before reusing saved CLI preflight at task start, compare the current executable,
CLI version, and adapter fingerprint with its recorded identity. Use the
[workflow doctor](#diagnose-an-installation) or equivalent host checks.
The AGY runner also compares all three values before dispatch. Repeat affected
profiles' live preflight when identity or profile settings change. This keeps
the evidence current without a package update for each CLI release.
Native agents use available
host-reported identity and adapter fingerprints; disclose unavailable stable
identity and requalify when runtime continuity cannot be established.

There is no guarantee for **all past and future versions**. Providers can change
flags, session semantics, permission enforcement, result schemas, or remove a
required feature. Optional usage reporting has its own contract: the built-in
Claude collector assumes session-cumulative `modelUsage` and cost (documented
for Claude Code 2.1.277 onward). An older or different interface needs separately
established accounting semantics; otherwise treat those metrics as unknown,
rather than trusting totals inferred from the current collector.

#### Latest tested snapshot

On 2026-12-23, five profiles passed live macOS checks. Both readers recalled
a hidden value on an exact retained resume and returned `ABSENT` in a distinct
fresh session. The Codex writer also copied the value and resumed by UUID.

| CLI | Model reported by CLI | Read-only effort (retained and fresh) | Writer effort (retained) |
| --- | --- | --- | --- |
| Codex 0.180.0 | `gpt-6.3-astra` | High | Medium |
| Claude Code 2.1.357 | `claude-opus-5-6` | High | Untested |

Codex reported the selected sandbox and effort. Claude advertised only Read,
Grep and Glob. Two initial Claude probes stopped on tool errors. Supplying the
exact file path to Read resolved the issue with the same restrictions.

#### Earlier tested snapshots

On 2026-12-12, the Codex and Claude launchers passed all ten argument checks and
ten live macOS calls across six profiles.

| CLI | Model reported by CLI | Read-only effort (retained and fresh) | Writer effort (retained) |
| --- | --- | --- | --- |
| Codex 0.177.1 | `gpt-6.3-astra` | High | Medium |
| Claude Code 2.1.346 | `claude-opus-5-5` via `opus` | High | High |

Both CLIs resumed the exact read-only and writer sessions by UUID and recalled
their tokens. Fresh sessions returned `UNKNOWN` for the previous token. Both
writers created files with the exact expected contents. The production
collectors captured all ten final answers.

Codex rejected an attempted write on read-only resume. Claude exposed only
Read, Grep, and Glob under `dontAsk` on the initial, resumed, and fresh
read-only calls. The Claude check establishes tool-level restrictions.
The probes do not independently exercise every built-in tool or deprecated
tool alias, project trust/MCP activation, or network confinement.

On 2026-12-12, AGY 1.5.30 on macOS accepted `gemini-4-neon-high` with high
effort. Its headless JSON response did not expose the effective model.
Both retained profiles resumed by conversation UUID and recalled their
tokens. The reader returned a file marker and left the file unchanged.
The writer saved the exact token and left a protected TRIP file unchanged.
A fresh reader returned a new UUID and `UNKNOWN` for the previous token.
A separate fresh read-only check confirmed the marker file stayed unchanged
after an attempted edit. These checks cover the tested file operations.

These are dated tested snapshots, not an exclusive support list or a claim that
they remain the newest releases. Model names are still selected in each
project and proven by its live preflight; upgrading the workflow does not
change those selections or upgrade any CLI.
Repeat affected profiles' live preflight after changing a CLI executable,
version, or adapter; the workflow doctor reports drift in recorded runtime
identity instead of treating older preflight evidence as current.

For a built-in retained role, start the runner without a resume argument and keep its
completion receipt. On the next invocation, pass that same role's
`native_session_id` as `--resume-session <UUID>` to either
`cmux_role_runner.py` or `cmux_observer.py launch`. Always use new result and
completion paths for each invocation. The manager must match the receipt's
project context, role, profile, and lane before resuming, and wait until the
previous process has exited. The runner never selects the latest session.
For a session override, include the selected `--session-profile <profile>`,
`--session-effort <level>` or both on every affected launch.
After a role has used an override, pass `--resume-from <prior-completion.json>`
with the UUID for every retained resume of that role in the same task. Start
a new provider session after changing or clearing a role.

- **Codex:** first calls use `exec`; follow-ups use `exec resume` with the exact
  UUID. Both preserve model, effort, service tier, sandbox authority, and
  noninteractive approval policy. The ordinary console stays visible and
  `--output-last-message` supplies the final result. The runner reads the
  session UUID from the console header, without storing the console in the
  receipt. A retained call with no recognizable header or a mismatched resume
  ID fails closed; it must not be retried automatically.
- **Claude:** each first call gets a generated UUID, and retained calls keep
  session persistence. Follow-ups use `--resume` with that UUID. Fresh final
  verifiers disable persistence and cannot resume. Read-only roles combine
  `--safe-mode`, `--restricted`, `--strict-mcp-config`, and an explicit
  `Read,Grep,Glob` tool set with `dontAsk` and no permission prompts. They
  cannot run shell-based checks; the manager supplies verification evidence.
  Writer permissions retain the configured write-capable tool path and still
  require the project's authority preflight. Claude service tiers are rejected
  rather than silently ignored.
- **AGY** runs one `--print` turn with JSON output. A successful process must
  report `SUCCESS`, a conversation UUID and a nonempty `response`. Only the
  answer is displayed and saved. Retained turns pass `--conversation` with
  the exact UUID. A mismatch fails the call. Fresh verification starts a new
  conversation without a resume argument.
- **Output and completion:** Claude uses `--output-format stream-json --verbose`
  to display real activity as public events arrive: assistant text, tool names,
  paths/commands, completion/failure, and bounded command/search output. Private
  reasoning and raw event metadata are not displayed or saved. The final answer
  comes only from a successful `result` event with the expected session ID.
  Custom-adapter stdout is forwarded with stderr kept separate. Custom
  adapters that mix progress into stdout must write their final answer to
  `{result_file}` themselves. Atomic completion receipts include requested
  settings, session ID and its source, resume status, observed provider exit,
  runner status and the requested result path. After a failed publication,
  verify the recorded `result_artifact` against its `result_sha256` before
  using partial output.
  A file left at the requested path may belong to another invocation. Zero provider exit without a nonempty
  result is a failure; a receipt is evidence, never an approval verdict.

Claude's role tab looks like this (illustrative paths and messages):

```text
[Claude session] <UUID> | model: <selected model>
I'll check the implementation first.
[Tool start] Read | file_path: src/example.py
[Tool done] Read
[Tool start] Bash | command: python3 -m unittest
[Tool done] Bash
...
<final answer>
```

The activity display formats provider events; it does not generate summaries
or recreate Claude's interactive terminal UI. Messages appear when Claude
finishes each content block, and tool calls appear before their result. Long
tool-output excerpts are bounded and labeled when truncated. Silent model
computation still has no invented progress indicator. Codex retains its
ordinary console output. No extra agent process is launched to provide a view.

The compatibility checks combine CLI argument parsing, live adapter probes,
and fixture execution,
including early tool visibility, final-result isolation, failure handling, and
fresh/retained sessions. They do not replace each project's authenticated
model/authority preflight. A live Claude 2.1.286 read-only trial confirmed that
`--verbose --output-format text` remained final-only; the event-stream path is
used specifically to make activity visible during execution. A live read-only
event-stream trial showed two Read calls at 3.03 and 4.87 seconds, both before
the final answer at 6.20 seconds, with an exact clean result and matching session.
See the [Codex CLI reference](https://developers.openai.com/codex/cli/reference)
and [Claude CLI reference](https://code.claude.com/docs/en/cli-reference) for the
provider interfaces.

## How the engineering workflow runs

You control the workflow at every stage. Ask to extend or skip exploration,
planning, reviews, checks, final repair or manager handoff, even if a role
is unavailable. Inspect the evidence, replan, pause, cancel or accept the
exact saved candidate with disclosed exceptions. Failed and missing results
stay visible. Skipping review grants no file or execution permissions.

“Add two code reviews” adds capacity. “Fix this finding” authorizes the
correction, affected checks, one retained review and a necessary fresh
verifier within existing limits. You can also request review until approval
with a task cap. Every delivered or ambiguous review counts, including final
reviews and dedicated rechecks. The cap excludes writer calls and measures
no dollar amount. Only you can change it. Replans and resumes preserve spend.

`$trip-explorer-workflow` follows this default sequence:

1. The manager completes a bounded scope census. Explorer is launched only for
   a qualifying multi-module/platform/contract/repository-wide/large-structural
   scope, an unresolved census, or a later deterministic rescue condition.
   For size alone, a documented list of affected consumers and checks suffices.
2. The manager drafts a concrete plan and the configured Plan reviewer
   checks the acceptance path through the real consumer and identifies any
   evidence that requires a later artifact, device or operator. The manager
   can revise the plan and request rechecks without asking permission between
   rounds. Stop on approval. After the initial five plan-review calls,
   choose how to proceed if findings remain.
3. The user approves and authorizes the reviewed revision in one decision.
4. One retained Implementer/fixer owns tightly coupled work. Multiple writers
   are allowed only for genuinely independent, exact-file lanes with frozen
   shared seams.
5. The manager integrates once and runs focused invalidated checks.
6. The independent Code reviewer reviews the complete candidate. Accepted
   findings return to the Implementer/fixer for consolidated repair and a
   focused recheck. Each task can use up to five code-review calls without
   another permission prompt. Stop on approval. At exhaustion choose an
   extension of any positive size or another disposition.
7. The manager freezes the candidate and runs the applicable post-review
   verification matrix.
8. A fresh Final verifier checks the frozen production candidate. A disputed
   finding may receive one focused reconsideration with decisive evidence
   against unchanged inputs. For a defect the automatic follow-up instead
   covers one repair, a separate retained recheck and fresh verification.
   You may authorize further cycles under the [review rules](trip-explorer-install/assets/templates/trip-explorer-workflow/references/review-budgets.md).
9. The manager re-reads the user's actual request, reconciles every requested
   behavior with evidence, and owns the final completion decision.

For an expressly reversible diagnostic, agree on the hypothesis, target artifact,
measurement control, stop condition and restoration path. Use focused checks
and independent review of consequential measurement logic. Production promotion
goes through the ordinary production gates.

The installed test-coverage policy controls the expected automated evidence for
every task. Existing deterministic test seams are preferred; new harnesses,
dependencies, permanent fixtures, device runs, and material scope expansions
remain separate approval decisions.

## Upgrade without losing project customization

First, clone, download, or pull a newer copy of this repository somewhere
outside the target project. Do not overwrite the installed skills directly.

From the target project root, copy that newer package into a new version-specific
directory under the already ignored `.local/trip-explorer/` area. For example:

```bash
mkdir -p .local/trip-explorer/upgrade-source/0.19.0
cp -R /path/to/new-trip-explorer-workflow/trip-explorer-install \
      .local/trip-explorer/upgrade-source/0.19.0/
```

Replace `0.19.0` with the version you actually downloaded. Then invoke the
installed upgrade skill from your host-agent chat:

```text
$trip-explorer-upgrade .local/trip-explorer/upgrade-source/0.19.0/trip-explorer-install
```

Slash-command and plain-language invocation fallbacks work the same way as they
do for init. The path is relative to the target project root.

Upgrade compares three states:

1. the recorded old generic base;
2. the active, possibly customized installation; and
3. the staged new generic base.

Uncustomized package files can be proposed as a coherent replacement.
Customized files receive an exact three-way proposal; conflicts are shown, not
guessed. `AGENTS.md`, project configuration, role mappings, selected providers
and models, custom adapters, and preflight evidence remain project-owned.
Schema migrations are proposed explicitly, and only affected profiles are
re-probed after approval.

Upgrade remains read-only until the user approves the exact actions. It does
not authorize a commit, push, tag, release, or deletion of staging.

The newer package can generate a saved preview even when the installed older
version has no preview helper. Run it from the target repository:

```sh
python3 .local/trip-explorer/upgrade-source/0.19.0/trip-explorer-install/scripts/upgrade_preview.py \
  --project . \
  --candidate .local/trip-explorer/upgrade-source/0.19.0/trip-explorer-install \
  --output .local/trip-explorer/upgrade-preview/0.19.0
```

The preview uses installed `reports.format`. Supply `--report-format md` or
`--report-format html` for a newly chosen preference or an older installation
without one; this does not change the installed configuration.
Review `review.md` or `review.html`, `changes.diff`, `final.diff`, and
`proposal.json`. The input
diff retains old-to-active and old-to-incoming comparisons; the final diff adds
active-to-proposed changes and incoming-to-proposed preserved customization.
Unresolved conflicts suppress final comparisons rather than suggesting that
omitted files should be deleted. The preview saves actual
active customization for rollback and preserves project-owned configuration
and guidance. Its `proposed/` tree contains unambiguous changes only; conflicting
files need manager reconciliation. Before activating an unchanged,
conflict-free proposal after approval, run:

```sh
python3 .local/trip-explorer/upgrade-source/0.19.0/trip-explorer-install/scripts/upgrade_preview.py \
  --check .local/trip-explorer/upgrade-preview/0.19.0/proposal.json
```

Source, configuration, candidate, or preview edits invalidate the saved
proposal. The helper does not apply upgrades or approve conflict resolutions.
For a manually reconciled candidate, create a fresh preview with
`--resolved-candidate` and `--resolutions`, as described by the
[upgrade skill](trip-explorer-install/assets/templates/trip-explorer-upgrade/SKILL.md).
Each conflict needs a recorded disposition; non-conflicting decisions remain
unchanged. Candidate bytes, resolution reasons, and both final comparisons are
bound to the new preview and rechecked before activation. Stop active role work before an
approved activation; existing projects do not update automatically.

### Offline versioned bundles

Maintainers can create one complete portable ZIP from this repository:

```sh
python3 trip-explorer-install/scripts/export_bundle.py \
  --output .local/dist/trip-explorer-workflow-0.19.0.zip
python3 trip-explorer-install/scripts/export_bundle.py \
  --verify .local/dist/trip-explorer-workflow-0.19.0.zip
```

The output path must be unused. The bundle includes the installer, all runtime
helpers and tests, templates, references, README, both version files, and release
notes. It excludes Git metadata, local state, caches, and unrelated files. A
manifest records each file's SHA-256 and the source commit/dirty state; the
adjacent `.zip.sha256` identifies the archive. An export of uncommitted changes
is explicitly marked dirty and is a candidate snapshot, not a published release.
Checksums establish integrity, not publisher authenticity.

Extract into a fresh staging directory. In an existing target project, use
`.local/trip-explorer/upgrade-source/0.19.0/`, then give the extracted
`trip-explorer-workflow-0.19.0/trip-explorer-install` directory to the installed
upgrade skill. A fresh project follows the normal install skill. Preserve the
entire extracted root when running package validation, since it checks both
version files. Exporting never downloads, publishes, installs, or upgrades it.

## Optional maintenance tools

For an explicitly requested documentation check, use
`$trip-explorer-workflow audit guidance`. The manager inspects configured
guidance against source and reports evidence, discrepancies, coverage gaps,
and proposed corrections. It does not run the engineering workflow, launch
providers, execute tests, or edit guidance. Runtime-dependent claims remain
unverified unless suitable evidence already exists. See the
[guidance audit contract](trip-explorer-install/assets/templates/trip-explorer-workflow/references/guidance-quality.md#guidance-drift-audit).

The manager stays active while roles run. It continues independent work,
then uses native agent waits or blocks on the process or its exact receipt.
It checks each result once without sending completion messages into the
conversation. Missing evidence never triggers an automatic retry. See the
[completion-driven waiting contract](trip-explorer-install/assets/templates/trip-explorer-workflow/references/maintenance.md#completion-driven-waits).

These installed commands require Python 3.9 or later. They also work directly
from a newer package's `scripts/` directory when diagnosing an older project.
They are optional evidence tools; the host manager still owns decisions.

### Diagnose an installation

```sh
python3 .agents/trip-explorer/bin/workflow_doctor.py --project .
python3 .agents/trip-explorer/bin/workflow_doctor.py --project . --json
```

The doctor reports missing files, corrupt bases/runtime files, exact role
configuration errors, and changed CLI/preflight identity with concrete next
actions. Expected skill customization is informational. It honors manifest
`skills_root`, defaulting to `.agents/skills` for older installations.
Configured guidance may contain project-relative files or directories; links
and special files within those paths are rejected consistently. Upgrade
previews preserve and hash directory guidance recursively.

Built-in CLI checks resolve the executable and run a bounded `--version`; they
do not invoke a model. Preflight receipts can bind `cli_executable`,
`cli_version`, and `adapter_sha256`. Record the executable's absolute realpath
after excluding cmux shims/wrappers, rather than its PATH symlink. Hash the
adapter object value, without its ID wrapper, as UTF-8 sorted compact JSON with
ASCII escaping and no trailing newline. The init skill provides a
[runnable identity recipe](trip-explorer-install/assets/templates/trip-explorer-init/SKILL.md)
using the same helpers as the doctor; equivalent local tools can produce these
canonical forms without requiring Python. Older missing or alias-only evidence is
**unverified**, not a successful new preflight. Native-agent identity remains
host-managed, and custom CLIs are not executed for an assumed version flag.
Exit codes are `0` healthy, `1` errors, and `2` unverified evidence. The doctor
does not repair or rewrite project state.

### Change effort without repeating qualification

Ask “Use Opus 5.6 Medium for plan review this session” or “Use High for
the implementer until I reset it.” The manager applies the change across
tasks in this conversation. Clearing it or changing the selection starts
a new provider session. Saved defaults and review counts stay intact.

Medium and High on the built-in Astra 6.3 and Opus 5.6 profiles can reuse
a matching capability. TRIP keeps the original tested effort, records the
request separately and checks provider metadata when available. An absent
reported effort remains unknown. A successful probe establishes tool access
and session behavior for that configuration. It cannot predict review quality.
An unknown effort needs an option check. Never substitute a weaker setting.

For example, run the doctor with `--session-effort plan_reviewer=medium`.
An explicit profile can be selected alongside it. The corresponding launch
uses `--role plan_reviewer --session-effort medium`. A role override grants
no additional permissions or data sharing.

### Budget a qualification refresh

[Preview the required capabilities](trip-explorer-install/assets/templates/trip-explorer-workflow/references/maintenance.md#optional-provider-qualification)
before approving a live batch. The preview checks the local CLI version.
Existing records that lack comparable launcher and collector evidence may
need one refresh. Two synthetic turns test each missing capability. Retained
readers must recall a value after its file is removed. Fresh readers must
start a second session without recalling it. A reported sandbox and an
unchanged directory do not establish that a write was attempted and denied.

With one retained Astra reader shared across roles, one Astra writer and
retained and fresh Opus readers, a full refresh costs up to eight turns.
An optional fresh Astra fallback costs two more only when needed. Matching
evidence costs zero turns. A failure does not authorize a retry. Reuse
matching evidence across projects only with separate sharing permission
for each project.

### Reuse host approval for CLI roles

Every managed launch and retained resume must follow the installed
[direct launch contract](trip-explorer-install/assets/templates/trip-explorer-workflow/references/cmux-recovery.md#direct-launch-and-approval-reuse).
Prepare expectations first. Submit just the installed launcher with literal
arguments. Check digests, wait, verify receipts and handle logs separately.
Shell wrappers containing per-call IDs or filenames defeat prefix reuse.

For a trusted global installation the narrow reusable prefixes are

```text
python3 {bin}/cmux_observer.py launch --project {project} --global-state {state} --workspace {workspace} --role {role}
python3 {bin}/cmux_role_runner.py --project {project} --global-state {state} --role {role}
```

Resolve placeholders before submission. Project installations omit the state
pair. Immediately after the role include any `--session-profile <profile>`
then `--session-effort <level>` in the approved prefix. Keep the invocation UUID, file arguments, resume ID and optional surface
after the prefix. Only offer the prefix for the active route and role.
Host permission never replaces native trust, role restrictions, plan consent
or review gates. Verify reuse against host approval evidence and account for
remaining prompts by cause.

### Inspect saved runs and usage

```sh
python3 .agents/trip-explorer/bin/run_report.py --project .
python3 .agents/trip-explorer/bin/run_report.py --project . --format json
```

The CLI runner writes `<completion-file>.status.json` atomically at launch and
as public activity arrives. It records invocation identity, first/last activity,
duration, and tool counts where exposed. It does not archive prompts, raw
events, tool arguments, tool output, or private reasoning. The clean final
answer remains in the result file. A matching final receipt determines success
or failure; missing or mismatched completion evidence is **unknown**, never
permission to retry.

Managed roles leave their panes and scrollback visible without sending TRIP
completion notifications. The manager waits for results and receipts, keeps
routine progress in the sidebar, and uses the host's existing alert for a
decision, unresolved blocker or final outcome. Host and provider alerts
depend on the local integration. Verify them before rollout.

Standalone runner calls may explicitly request one notification after the
receipt is saved with `--notify-workspace workspace:7` (replace the example
with the exact workspace reference or UUID). The `.notice.json` companion
records the attempt. A notice cannot wake a manager or change the outcome.
Ambiguous delivery is never automatically retried.

Observer launches require an exact `workspace:N` reference or canonical UUID
before delivering any role command, using the same validation as the runner.

Usage reports group runs by role, profile, and provider and show measured time,
failures, activity, and numeric provider metrics with coverage. Claude session
cost/per-model totals are cumulative on resume; the report counts one compatible
latest snapshot per native session. Invocation main-loop tokens are shown
separately. Missing metrics remain unknown, and cross-role sessions or regressing
totals are excluded from cumulative attribution. Cost is a provider estimate,
not a billing record. See [Claude's usage accounting documentation](https://code.claude.com/docs/en/agent-sdk/cost-tracking).

Reports distinguish sessions with unavailable cumulative usage from sessions
excluded for ambiguous attribution, ordering, or regressing values. JSON exposes
`unavailable_usage_sessions` and `ambiguous_usage_sessions`; the legacy
`unattributable_or_uncertain_sessions` field remains their sum. Invocation
main-loop usage stays separate even when cumulative usage is unavailable.

Codex/custom usage is currently unknown. Parallel role durations overlap and do
not represent total workflow wall time. Explorer value and avoided work remain
manager-recorded evidence in the existing ledger; the helper does not infer
them from tokens or tool counts.

### Check acceptance evidence

```sh
python3 .agents/trip-explorer/bin/check_evidence.py \
  --project . --ledger .local/trip-explorer/task/evidence.json --json
```

Export the current task's acceptance matrix and verification receipts using the
[documented evidence format](trip-explorer-install/assets/templates/trip-explorer-workflow/references/evidence-format.md).
The checker reports requested outcomes lacking current outcome evidence,
stale scoped hashes, missing artifacts, unresolved findings, and unaccepted
manual/device gaps. Generic build/test success cannot satisfy an outcome row.
Repeated broad checks on unchanged inputs need an invalidation explanation or
produce a warning. Accepted deferrals remain visible.

Exit `0` means the recorded structure and evidence are consistent; exit `1`
means errors or unaccepted gaps. It never executes recorded commands, proves
semantic correctness, accepts a deferral, or declares completion.

## Optional Python helpers and cmux visibility

Python is not part of the normal installation or upgrade requirement. The
package retains optional helpers for maintainers and hosts that want:

- deterministic package and installed-state validation;
- structured custom/built-in CLI role projection; or
- optional cmux tabs showing AGY's final response, Codex's ordinary console and Claude's public
  activity events.

The cmux mode defaults to `auto`. Diagnose blocked access using the
[recovery contract](trip-explorer-install/assets/templates/trip-explorer-workflow/references/cmux-recovery.md)
before selecting direct invocation. Visibility never decides workflow completion.
The manager stays on the left. TRIP creates one split on the right and opens
each role in a separate terminal tab there without taking focus. A retained
role can reuse its own idle tab. If the layout is ambiguous, TRIP leaves it
alone. The manager continues to own workflow state.

The optional `scripts/install.py` helper is deliberately non-interactive. It
accepts only already-approved project configuration, adapters, and successful
preflight receipts. It never chooses agents or models and is not the primary
installation path.

## Installed project state

A completed installation contains the three skills in the host-specific skill
directory you selected, plus canonical workflow state under
`.agents/trip-explorer/`:

```text
<host-project-skill-directory>/
├── trip-explorer-init/
├── trip-explorer-upgrade/
└── trip-explorer-workflow/

.agents/trip-explorer/
├── adapters.json
├── base/<version>/
├── bin/
├── config.json
├── manifest.json
└── preflight.json

.local/trip-explorer/       # ignored runtime ledgers and upgrade staging
AGENTS.md                   # project-owned; never overwritten
```

The versioned base covers all package-owned skills and runtime helpers so an
upgrade can distinguish upstream changes from project customization.

## Package validation for maintainers

Keep repository-internal plans, research, audits, reviews, and verification
artifacts under the Git-ignored `.local/` directory. Use `.local/planning/`,
`.local/research/`, `.local/audits/`, and `.local/reviews/` as appropriate.
These files are not part of the distributed package. Shipped workflow skills,
reference guidance, public compatibility information, and release notes remain
tracked source.

Python is used for this source package's maintainer tests, even though target
installation itself does not require Python:

```bash
python3 -m unittest discover -s trip-explorer-install/tests -v
python3 trip-explorer-install/scripts/validate_package.py \
  --root trip-explorer-install
git diff --check
```

The package validator checks the skill set, provider-neutral workflow contract,
init and upgrade ownership boundaries, runtime references, and version parity.
The focused tests cover failed-preflight no-write behavior, `AGENTS.md`
preservation, adapter safety, exact model/effort/tier command construction,
fresh and retained sessions, read-only tool restrictions, live output forwarding,
clean result capture, completion failures, cmux resume delivery, installed state
validation, partial-install rejection, and non-destructive upgrade staging.
Maintenance coverage includes CLI identity drift, alternate skill roots,
three-way preview preservation/conflicts/drift, quiet role launches, standalone notices, durable
activity, cumulative usage accounting, evidence freshness/coverage, and offline
bundle extraction followed by a complete installation.

## Project status

This repository is an independent adaptation of
[TRIP Workflow](https://github.com/PiLastDigit/TRIP-workflow), not an official
release of the upstream project. Consult the upstream repository for its
original three-stage Plan → Implement → Release workflow and `ARCHI.md`
convention; consult this README and the installed skills for this variation's
manager-harness and `AGENTS.md` contracts.

## Engineering baseline and upgrade adoption

Version 0.14.0 adds a [shared engineering baseline](trip-explorer-install/assets/templates/trip-explorer-workflow/references/engineering-baseline.md).
It establishes critical prerequisites and obtainable acceptance evidence before
substantial dependent implementation, then connects early verification,
reassessment, and final request verification. It applies proportionately and
adds no routine approval or separate planning ceremony.

The full TRIP workflow remains opt-in. Init proposes a short project instruction
link so the baseline can also govern ordinary engineering tasks. Other agent
entry points must receive that project guidance; installing files alone cannot
prove that every agent loads them.

For an existing repository, stage this complete version and follow the installed
upgrade procedure together with the incoming package's init/upgrade instructions
and release notes. Package-owned baseline and workflow updates travel through the
normal three-way candidate, manifest, and rollback process, including nonstandard
skill directories. Preserve customizations and resolve conflicts explicitly.
Upgrade never edits AGENTS.md. Missing project-wide routing is an exact separate
guidance proposal, applied only under existing or newly supplied authorization.
Report package installation and project-wide adoption separately. A repository
must actually run its upgrade; this release does not silently update projects,
publish itself, or change global instructions.
