# Embody Agent Skill (`SKILL.md`)

Give any coding agent (**Claude Code**, **OpenCode**, **Antigravity (`agy`)**, **Codex**) the full `self` + `embody` paradigm in one file: install, pull live lessons from `https://embody.beets.cloud/lessons/`, run a 5-second reference dual-stack embodied agent, and build embodied agents for your own worlds.

## Install

### Claude Code / OpenCode / Codex
```sh
mkdir -p ~/.claude/skills/embody
curl -fsSL https://embody.beets.cloud/SKILL.md -o ~/.claude/skills/embody/SKILL.md
```

### Antigravity (`agy`)
```sh
mkdir -p ~/.gemini/skills/embody
curl -fsSL https://embody.beets.cloud/SKILL.md -o ~/.gemini/skills/embody/SKILL.md
```

### Run the 5-second reference demo directly
```sh
python3 skills/embody/scripts/quickstart_demo.py
```
