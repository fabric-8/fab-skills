# Fab Skills

Take a useful example and turn it into a procedure someone else can try. The [Extract Workflow skill](skills/extract-workflow/SKILL.md) works with the text you give it. It also has optional tools for files and Readwise Reader.

The [Study Design skill](skills/study-design/SKILL.md) helps you borrow a useful principle from a visual reference. Try giving it a concert program and asking what would make a busy departures board easier to scan. A description works too. Copy the [whole skill directory](skills/study-design) to use it independently. It is optional and outside the default installation profiles.

## Try Extract Workflow with plain text

Give an agent the skill and a request like this one.

> Turn these meeting notes into a reusable returns procedure for libraries using scanners or paper records. “Check every piece before shelving a returned kit. If a piece is loose or missing, hold the kit for inspection and mark it pending.” Include one example and one case where the procedure should stop.

The agent should keep the inspection rule, propose equivalent recording steps for each site and identify questions the example leaves open. You can try it without an account or API key.

## Install skills

Copy the entire [extract-workflow directory](skills/extract-workflow) into a compatible agent's skills directory. The instructions also work as a standalone prompt. No setup script is required.

On macOS or Linux with Python 3.9+, keep this checkout in a stable location and use one of these commands to create links. The installer refuses to replace an existing installation. Start a fresh session to load the skill.

```sh
./setup --dry-run
./setup --target claude
./setup --target codex
./setup --target both
```

To add Study Design alongside Extract Workflow for both providers, run `./setup --target both --study-design`. The same flag works with a single target or with `--full`. Opt in once on each machine. Both providers read the same checkout, so updates to a followed checkout apply to the linked skills. Omitting the flag on later runs preserves existing links.

With no flags, `./setup` detects installed providers. The basic installation creates local links only. It never schedules a job or installs plugins.

## Use other sources

- Paste notes, snippets or conversations, or attach a document.
- Give the agent a page, recording or service it can already access. It should identify exactly what it could read.
- Use the offline helper for UTF-8 text, Markdown, HTML, bookmarks, SRT, WebVTT, JSON, JSONL or CSV exports.
- Use the optional Reader helper with a locally supplied environment variable. See [source adapters and limits](skills/extract-workflow/references/sources.md).

```sh
cd skills/extract-workflow
python3 scripts/sources.py article.html notes.md captions.vtt
python3 scripts/sources.py reading-list.csv
python3 -B -m unittest discover -s tests
```

The parser keeps titles, source material, personal annotations and summaries separate. Its output can still contain private text and links. Keep it outside version control.

## Optional Mac profile

Use this profile only if you want both providers, six design skills, [Every's Compound Engineering plugin](https://github.com/EveryInc/compound-engineering-plugin) and local maintenance. It assumes the default user profiles, Claude Code, the Codex CLI or its desktop bundle, Git, Python 3.9+ and a logged-in macOS user.

From the repo root, preview the profile first. Choose one of the two installation commands.

```sh
./setup --full --dry-run
./setup --full
./setup --full --follow
```

- **Full** adds the [pinned design skills](design-lock.json) from [Emil Kowalski](https://github.com/emilkowalski/skills) and [Build with Claude](https://github.com/davepoon/buildwithclaude). It verifies file hashes and licenses. It keeps prototype, library selection and animation review manual. It installs Every natively when missing, respects disabled plugins and verifies discovery. Weekly checks run Mondays at 09:00 local time.
- **Follow** also checks a trusted GitHub origin at login and during weekly checks. Use only for a repository whose maintainers you trust to run code on your Mac. Changes accepted on its main branch can update executable files as well as skill instructions. The job fetches and fast-forwards a clean main branch. It stops for an origin change, local edits or divergent commits. It never pushes. A clone's origin and the decision to follow it are local to the Mac.
- **Overrides** stay local. Keep personal notes and credentials outside this checkout. Matching design directories can be adopted. A changed directory is left intact and reported. Managed replacements back up the previous directory first. To resume, inspect and move the conflicting copy yourself before running setup again.
- **Every** uses its own native release process. The maintenance job allows limited edits to existing documentation and version fields. Executable, dependency, metadata and other flagged changes require review. The checks are heuristics, not a security guarantee. Native releases may temporarily differ between machines. Existing unrelated skills are never silently migrated.
- **Private state** lives under `~/Library/Application Support/FabSkills`. The current report is `latest.json`, with unexpected job errors in `launch-errors.log`. Local credentials, source exports, reports, installed copies and caches stay on each device.

Use `python3 -B maintain.py` for a read-only update check. Run `python3 -B -m unittest discover` at the repository root for the setup and maintenance tests.

To pause the scheduled job, run the following commands. Installed skills stay available.

```sh
launchctl disable "gui/$(id -u)/local.fab.skill-maintenance"
launchctl bootout "gui/$(id -u)/local.fab.skill-maintenance"
```

To resume, run `launchctl enable "gui/$(id -u)/local.fab.skill-maintenance"` and repeat the same setup command you chose. The software does not change settings in a running chat.

## License

Fab Skills, both standalone skills and the evaluation tools are available under the [MIT License](LICENSE). Optional third-party skills and plugins retain their own licenses.

## Compare skill revisions

[Prepare blind review sheets](evaluations/README.md) with the offline scorecard tool. It accepts both sample sets in this repository. It does not submit model prompts or grade answers.

```sh
python3 evaluations/scorecards.py skills/study-design/evals/evals.json prompts
python3 evaluations/scorecards.py skills/study-design/evals/evals.json review
```
