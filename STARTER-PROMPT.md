# Starter prompt for the lead session

1. Install dependencies: `pip install -r requirements.txt`. The guard hook fails closed without `jsonschema`, and agents cannot install packages.
2. Hooks and deny rules are already active in `.claude/settings.json`. Nothing to rename.
3. Start Claude Code in this folder and paste:

```
Load the orchestrate skill; read audit/STATE.md.
```

If `audit/` does not exist yet, the SessionStart hook says so and the orchestrate skill sends you to `phase0`.
