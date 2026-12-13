# Contributing skills

Each directory in `skills/` should be useful on its own. Write the core procedure in SKILL.md so someone can try it with plain input. Keep provider commands, credentials, integrations and local application paths out of the core. Put optional connectors in the individual skill's scripts and references. Use relative paths inside a skill.

Describe when to invoke the skill and when to skip it. Preserve human approvals and distinguish example content from live instructions. Keep synthetic examples and offline tests beside the skill. Verify the copied directory in isolation with no repository dependencies or connected accounts. Test optional adapters separately and explain what remains unavailable without each one.

Never commit exports, private conversations, credentials, machine state or personal preferences. Keep this collection focused on original, independently usable skills. Keep personal setup, third-party installations and machine maintenance outside this repository. Give each skill its own example in the README and list it in the optional installer.
