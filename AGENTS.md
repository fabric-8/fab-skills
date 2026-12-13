# Contributing skills

Each directory in `skills/` should be useful on its own. Write the core procedure in SKILL.md so someone can try it with plain input. Keep provider commands, credentials, integrations and local application paths out of the core. Put optional connectors in the individual skill's scripts and references. Use relative paths inside a skill.

Describe when to invoke the skill and when to skip it. Preserve human approvals and distinguish example content from live instructions. Keep synthetic examples and offline tests beside the skill. Verify the copied directory in isolation with no repository dependencies or connected accounts. Test optional adapters separately and explain what remains unavailable without each one.

Never commit exports, private conversations, credentials, machine state or personal preferences. Prefer verified, pinned upstream sources for external skills. Keep explicit invocation settings intact. Do not silently include new skills or integrations in an existing install profile.
