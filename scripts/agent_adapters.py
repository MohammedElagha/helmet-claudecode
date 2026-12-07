"""Multi-agent detection and format adapters for Helmet (stdlib only, Python 3.8+).

Supported targets (verified against 2026 official specs):
  - claude:      Claude Code (.claude/agents/*.md, .claude/skills/, .claude/settings.json, CLAUDE.md)
  - opencode:    OpenCode (.opencode/agents/*.md, .agents/skills/, .opencode/plugins/helmet-guard.js, AGENTS.md)
  - antigravity: Google Antigravity / agy (.agents/agents/*.md, .agents/skills/, .agents/hooks.json, AGENTS.md)
  - codex:       OpenAI Codex (.codex/agents/*.toml, .agents/skills/, .codex/hooks.json, AGENTS.md)
"""
import json
import os
import re
import shutil

ALL_AGENTS = ("claude", "opencode", "antigravity", "codex")
AGENT_ALIASES = {
    "claude": "claude",
    "claude-code": "claude",
    "claudecode": "claude",
    "opencode": "opencode",
    "oc": "opencode",
    "antigravity": "antigravity",
    "agy": "antigravity",
    "codex": "codex",
}

READONLY_AGENTS = {"helmet-code-reviewer", "helmet-security-reviewer", "helmet-debugger"}
ORCHESTRATOR_AGENT = "helmet-orchestrator"

# Mapping from Claude Code tool names to Antigravity native tool names
AGY_TOOL_MAP = {
    "Read": "read_file",
    "Grep": "read_file",
    "Glob": "read_file",
    "Edit": "edit_file",
    "Write": "write_file",
    "Bash": "run_command",
    "AskUserQuestion": "ask_question",
}


def normalize_agent_name(name):
    return AGENT_ALIASES.get((name or "").strip().lower())


def parse_agents_arg(arg, detected_agents):
    """Resolve --agents flag: auto | all | comma-separated list (aliases supported)."""
    if not arg or arg == "auto":
        return list(detected_agents) if detected_agents else ["claude"]
    if arg == "all":
        return list(ALL_AGENTS)
    out = []
    bad = []
    for raw in arg.split(","):
        raw = raw.strip()
        if not raw:
            continue
        norm = normalize_agent_name(raw)
        if not norm:
            bad.append(raw)
        elif norm not in out:
            out.append(norm)
    if bad:
        raise ValueError("unknown agent(s): %s (valid: %s, agy)" % (", ".join(bad), ", ".join(ALL_AGENTS)))
    return out


def detect_agents(root, home=None, env=None, which=shutil.which):
    """Dynamically detect installed/configured target agents from CLI PATH, project markers, global dirs, and env."""
    home = home or os.path.expanduser("~")
    env = env if env is not None else os.environ
    xdg = env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    codex_home = env.get("CODEX_HOME") or os.path.join(home, ".codex")
    claude_home = env.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude")

    specs = {
        "claude": {
            "bins": ("claude",),
            "project": (".claude", "CLAUDE.md"),
            "global": (claude_home,),
            "env": ("CLAUDECODE", "CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT"),
        },
        "opencode": {
            "bins": ("opencode",),
            "project": (".opencode", "opencode.json", "opencode.jsonc"),
            "global": (os.path.join(xdg, "opencode"),),
            "env": ("OPENCODE", "OPENCODE_CONFIG", "OPENCODE_CONFIG_DIR"),
        },
        "antigravity": {
            "bins": ("agy", "antigravity"),
            "project": (".agents/agents", ".agents/hooks.json", ".agents/rules", ".agent", "GEMINI.md"),
            "global": (
                os.path.join(home, ".gemini", "config"),
                os.path.join(home, ".gemini", "antigravity-cli"),
                os.path.join(home, ".gemini", "antigravity"),
            ),
            "env": ("ANTIGRAVITY_CLI", "ANTIGRAVITY_APP", "AGY_SESSION_ID"),
        },
        "codex": {
            "bins": ("codex",),
            "project": (".codex",),
            "global": (codex_home,),
            "env": ("CODEX_HOME", "CODEX_THREAD_ID", "CODEX_SANDBOX"),
        },
    }

    detected = []
    details = {}
    for agent in ALL_AGENTS:
        sp = specs[agent]
        cli_hits = []
        for b in sp["bins"]:
            p = which(b)
            if p:
                cli_hits.append("%s (%s)" % (b, p))
        proj_hits = [m for m in sp["project"] if os.path.exists(os.path.join(root, m))]
        glob_hits = [g for g in sp["global"] if os.path.exists(g)]
        env_hits = [k for k in sp["env"] if env.get(k)]
        found = bool(cli_hits or proj_hits or glob_hits or env_hits)
        if found:
            detected.append(agent)
        details[agent] = {
            "detected": found,
            "cli": cli_hits,
            "project": proj_hits,
            "global": glob_hits,
            "env": env_hits,
        }
    return {"detected": detected, "details": details}


# ---------------------------------------------------------------- markdown frontmatter helpers
def split_frontmatter(text):
    """Split YAML frontmatter and markdown body."""
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        return {}, text
    raw_fm, body = m.group(1), m.group(2)
    fm, key = {}, None
    for line in raw_fm.split("\n"):
        if re.match(r"^\s+-\s", line) and key:
            fm.setdefault(key, []).append(line.split("-", 1)[1].strip())
        elif ":" in line and not line.startswith(" "):
            key, _, val = line.partition(":")
            key = key.strip()
            fm[key] = val.strip() if val.strip() else []
    return fm, body


def yaml_quote(s):
    s = str(s).replace("\\", "\\\\").replace('"', '\\"')
    return '"%s"' % s


def toml_escape_basic(s):
    s = str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return '"%s"' % s


def toml_multiline(s):
    # Escape triple quotes inside multiline TOML string
    safe = str(s).replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    return '"""\n%s\n"""' % safe.strip()


def adapt_body(body, target, config_rel):
    """Adapt agent/skill markdown body references for non-Claude targets."""
    text = body
    if config_rel != ".claude/helmet.json":
        text = text.replace(".claude/helmet.json", config_rel)
        text = text.replace(".claude/helmet/", os.path.dirname(config_rel) + "/helmet/" if "/" in config_rel else ".helmet/")
    if target == "opencode":
        text = text.replace("CLAUDE.md", "AGENTS.md (or CLAUDE.md)")
        text = text.replace("the Skill tool", "the `skill` tool")
        text = text.replace("Agent tool", "`subagent` tool")
        text = text.replace("TodoWrite", "your task checklist")
    elif target == "antigravity":
        text = text.replace("CLAUDE.md", "AGENTS.md (or GEMINI.md)")
        text = text.replace("Agent tool", "`invoke_subagent` tool")
        text = text.replace("AskUserQuestion", "`ask_question`")
        text = text.replace("TodoWrite", "your task checklist")
    elif target == "codex":
        text = text.replace("CLAUDE.md", "AGENTS.md")
        text = text.replace("Agent tool", "Codex subagent delegation")
        text = text.replace("TodoWrite", "your task checklist")
    return text


# ---------------------------------------------------------------- agent compilers
def compile_agent_opencode(raw_md, config_rel=".claude/helmet.json"):
    """Compile a canonical Helmet agent markdown file to OpenCode .opencode/agents/<name>.md format."""
    fm, body = split_frontmatter(raw_md)
    name = fm.get("name", "")
    desc = fm.get("description", "")
    mode = "primary" if name == ORCHESTRATOR_AGENT else "subagent"
    lines = [
        "---",
        "name: %s" % name,
        "description: %s" % yaml_quote(desc),
        "mode: %s" % mode,
    ]
    if name in READONLY_AGENTS:
        lines += [
            "permission:",
            "  edit: deny",
            "  bash: ask",
        ]
    lines.append("---")
    skills = fm.get("skills") or []
    skill_note = ""
    if skills:
        skill_note = "\n> Load these Helmet skills via the `skill` tool before starting: %s.\n" % ", ".join("`%s`" % s for s in skills)
    adapted = adapt_body(body, "opencode", config_rel)
    return "\n".join(lines) + "\n" + skill_note + adapted


def compile_agent_antigravity(raw_md, config_rel=".claude/helmet.json"):
    """Compile a canonical Helmet agent markdown file to Antigravity .agents/agents/<name>.md format."""
    fm, body = split_frontmatter(raw_md)
    name = fm.get("name", "")
    desc = fm.get("description", "")
    raw_tools = str(fm.get("tools", ""))
    agy_tools = []
    if "Agent(" in raw_tools:
        agy_tools.append("invoke_subagent")
    for claude_tool, agy_tool in AGY_TOOL_MAP.items():
        if re.search(r"\b" + re.escape(claude_tool) + r"\b", raw_tools):
            if agy_tool not in agy_tools:
                agy_tools.append(agy_tool)
    is_main = name == ORCHESTRATOR_AGENT
    lines = [
        "---",
        "name: %s" % name,
        "description: %s" % yaml_quote(desc),
        "mainAgent: %s" % ("true" if is_main else "false"),
        "subagent: %s" % ("false" if is_main else "true"),
        "tools:",
    ]
    for t in agy_tools:
        lines.append("  - %s" % t)
    lines.append("---")
    skills = fm.get("skills") or []
    skill_note = ""
    if skills:
        skill_note = "\n> Apply these Helmet skills from `.agents/skills/`: %s.\n" % ", ".join("`%s`" % s for s in skills)
    adapted = adapt_body(body, "antigravity", config_rel)
    return "\n".join(lines) + "\n" + skill_note + adapted


def compile_agent_codex(raw_md, config_rel=".claude/helmet.json"):
    """Compile a canonical Helmet agent markdown file to OpenAI Codex .codex/agents/<name>.toml format."""
    fm, body = split_frontmatter(raw_md)
    name = fm.get("name", "")
    desc = fm.get("description", "")
    skills = fm.get("skills") or []
    prefix = ""
    if skills:
        prefix = "Follow these Helmet skills from .agents/skills/: %s.\n\n" % ", ".join(skills)
    if name in READONLY_AGENTS:
        prefix += "STRICT READ-ONLY: Do not edit or create files. Only inspect code and run read-only commands.\n\n"
    instructions = prefix + adapt_body(body, "codex", config_rel).strip()
    lines = [
        "name = %s" % toml_escape_basic(name),
        "description = %s" % toml_escape_basic(desc),
        "developer_instructions = %s" % toml_multiline(instructions),
        "",
    ]
    return "\n".join(lines)


def compile_skill_shared(raw_md, config_rel=".claude/helmet.json"):
    """Compile a canonical SKILL.md into the cross-agent .agents/skills/ standard format."""
    fm, body = split_frontmatter(raw_md)
    name = fm.get("name", "")
    desc = fm.get("description", "")
    lines = [
        "---",
        "name: %s" % name,
        "description: %s" % yaml_quote(desc),
        "---",
    ]
    text = body
    if config_rel != ".claude/helmet.json":
        text = text.replace(".claude/helmet.json", config_rel)
        text = text.replace(".claude/helmet/", os.path.dirname(config_rel) + "/helmet/" if "/" in config_rel else ".helmet/")
    return "\n".join(lines) + "\n" + text


# ---------------------------------------------------------------- hook/plugin builders
def build_opencode_plugin_js(python_bin, guard_script_rel):
    """Generate a zero-dependency OpenCode V2 (2.x) plugin (.opencode/plugins/helmet-guard.js)."""
    return (
        '// Helmet guard plugin for OpenCode 2.x (managed by Helmet)\n'
        '// Enforces Helmet subagent write/bash scopes via scripts/guard.py\n'
        'import { spawnSync } from "node:child_process";\n'
        'import path from "node:path";\n\n'
        'function runGuard(projectDir, agentType, toolName, toolInput, sessionId) {\n'
        '  const guardScript = path.resolve(projectDir, %s);\n'
        '  const payload = JSON.stringify({\n'
        '    host: "opencode",\n'
        '    agent_type: agentType || process.env.HELMET_AGENT || null,\n'
        '    tool_name: toolName || "",\n'
        '    tool_input: toolInput || {},\n'
        '    cwd: projectDir,\n'
        '    session_id: sessionId || "",\n'
        '  });\n'
        '  const res = spawnSync(%s, [guardScript, "--host", "opencode"], {\n'
        '    input: payload,\n'
        '    encoding: "utf-8",\n'
        '    timeout: 5000,\n'
        '  });\n'
        '  if (res.status === 2) {\n'
        '    throw new Error((res.stderr || "Blocked by Helmet guard").trim());\n'
        '  }\n'
        '}\n\n'
        'export default {\n'
        '  id: "helmet-guard",\n'
        '  async setup(ctx) {\n'
        '    const projectDir = ctx?.location?.directory || ctx?.directory || process.cwd();\n'
        '    if (ctx?.tool?.hook) {\n'
        '      await ctx.tool.hook("execute.before", async (event) => {\n'
        '        runGuard(projectDir, event?.agent, event?.tool, event?.input, event?.sessionID);\n'
        '      });\n'
        '    }\n'
        '    if (ctx?.shell?.hook) {\n'
        '      await ctx.shell.hook("create.before", async (event) => {\n'
        '        runGuard(projectDir, event?.agent, "bash", { command: event?.command || "" }, event?.sessionID);\n'
        '      });\n'
        '    }\n'
        '  },\n'
        '};\n'
    ) % (json.dumps(guard_script_rel), json.dumps(python_bin))

def build_antigravity_hooks(python_bin, scripts_base):
    """Build Antigravity .agents/hooks.json named hook groups (official 2026 schema)."""
    cmd = lambda s, a="": '%s "%s/%s" --host antigravity%s' % (python_bin, scripts_base, s, (" " + a) if a else "")
    return {
        "helmet-guard": {
            "enabled": True,
            "PreToolUse": [
                {
                    "matcher": "run_command|edit_file|write_file",
                    "hooks": [{"type": "command", "command": cmd("guard.py"), "timeout": 5}],
                }
            ],
        },
        "helmet-context": {
            "enabled": True,
            "SessionStart": [
                {"type": "command", "command": cmd("context_monitor.py", "session-start"), "timeout": 5}
            ],
            "PostToolUse": [
                {
                    "matcher": "*",
                    "hooks": [{"type": "command", "command": cmd("context_monitor.py", "tool"), "timeout": 5}],
                }
            ],
            "Stop": [
                {"type": "command", "command": cmd("context_monitor.py", "stop"), "timeout": 5}
            ],
        },
    }


def build_codex_hooks(python_bin, scripts_base):
    """Build OpenAI Codex .codex/hooks.json hooks object (official 2026 schema)."""
    cmd = lambda s, a="": '%s "%s/%s" --host codex%s' % (python_bin, scripts_base, s, (" " + a) if a else "")
    mon = lambda a: {"hooks": [{"type": "command", "command": cmd("context_monitor.py", a), "timeout": 5}]}
    return {
        "SessionStart": [mon("session-start")],
        "UserPromptSubmit": [mon("prompt")],
        "PreToolUse": [
            {
                "matcher": "Bash|Edit|Write|MultiEdit|NotebookEdit",
                "hooks": [{"type": "command", "command": cmd("guard.py"), "timeout": 5}],
            }
        ],
        "PostToolUse": [
            {
                "matcher": "*",
                "hooks": [{"type": "command", "command": cmd("context_monitor.py", "tool"), "timeout": 5}],
            }
        ],
        "Stop": [mon("stop")],
    }
