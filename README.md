# Fab Skills

A collection of skills I use to learn from examples. Each one works on its own. You can try either with a short description, without an account or API key.

## [Study Design](skills/study-design/SKILL.md)

Figure out why a design works and what to borrow for a different use. Bring a screenshot, a recording, a poster or a description.

> A museum label puts the artist’s name in huge type and the room number in the corner. I like how calm it feels. How could I use that hierarchy on a ferry ticket when passengers have 90 seconds to find their gate?

The skill separates what’s visible from what it might achieve. Here, it might put the gate number first, keep the destination nearby and suggest a way to test whether passengers find the gate faster.

## [Extract Workflow](skills/extract-workflow/SKILL.md)

Turn examples, articles, transcripts or notes into a process someone else can repeat. The skill looks for the trigger, key decisions, exceptions and a clear stopping point.

> Turn these notes into a returns procedure for a tool library. “Check every piece before shelving a kit. If anything is missing, keep the kit at the desk and mark it pending.” Show how it works with a scanner or a paper log.

You get a procedure that keeps the inspection rule and shows where a return has to pause. For larger collections, see the [optional file and Readwise Reader tools](skills/extract-workflow/references/sources.md).

## Use a skill

Copy the [Study Design folder](skills/study-design) or [Extract Workflow folder](skills/extract-workflow) into your agent’s skills directory. You can also paste the contents of its `SKILL.md` into a chat with your example.

If you use Claude Code or Codex on macOS or Linux, you can link skills from a local checkout with Python 3.9 or later. Run one of these commands from the repository root.

```sh
./setup --skill study-design
./setup --skill extract-workflow
./setup --skill all
```

Setup detects installed agents. Add `--target claude`, `--target codex` or `--target both` to choose. Add `--dry-run` to preview the links. Existing copies stay untouched. Keep the checkout in place and start a fresh session after installing.

## Test and contribute

Each skill includes sample prompts. Use the [evaluation tools](evaluations/README.md) to compare answers across revisions. See [contributing guidelines](AGENTS.md) for adding a skill.

[MIT license](LICENSE)
