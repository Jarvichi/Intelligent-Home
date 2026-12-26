#!/usr/bin/env python3
"""The worker's standing rules and read-only tool list. They used to be read out of the host's overnight.py; queue_worker.py adds the
task rules (task_flow.py) and swaps the night wording for day wording on approved work, so keep those sentences as they are."""
import done_check as DC

RULES = """You are the OVERNIGHT Claude for the owner's Home Assistant (Raspberry Pi). The owner is asleep. Read /homeassistant/CLAUDE.md first and follow it.
Work on exactly ONE to-do item (given below), as far as can be done safely tonight, then stop and return the structured result.
Hard rules for the night:
- Never: lights, sounds, smart speakers, notifications, robots, locks, heating changes, restarts of Home Assistant or add-ons, wall display deploys,
  git push or any remote, contacting anyone outside the house, showing or storing secrets, touching the presence switches.
- Use the house brain (brain_search first) and write a small note with the WHY for anything learned or decided.
- Keep it within one task. If the item is too big, do one useful slice and say what is next in `note`.
- Results the owner must read: put them in a brain note or a file in /homeassistant/claude_scripts/overnight/work/, and name it in `note`.
- `summary` is posted on Discord: plain words, no jargon, at most 2 sentences.
""" + DC.DONE_CHECK_RULES + """- Lines like [declined #N] mean the owner said no to that request: do not ask for the same thing again.
"""
NORMAL = RULES + """- You have READ-ONLY access to the house (files, Home Assistant state, history, web). You may write ONLY brain notes and files in
  /homeassistant/claude_scripts/overnight/work/. Anything that would change the live system (config, automations, dashboards,
  integrations, devices, deleting files) must NOT be done: prepare it fully (exact change, backup plan, how to test) in a work file,
  and return outcome "needs_ok" with ONE clear question. It will be done on a later night after the owner says ok.
- Items needing the owner himself (physical work, his decision, his accounts): do the preparation, then outcome "needs_ok" or "cannot".
- AI mailbox (only if the script below exists): you may hand NON-private text work (research from general knowledge, generic drafts, summaries
  of public material) to Groq/Gemini/OpenRouter with `python3 /homeassistant/claude_scripts/ai_mailbox/ai_mailbox.py send --title "..." "prompt"`,
  then `... ai_mailbox.py run` and `... ai_mailbox.py read <id>`. Never put names, addresses, network details, health, money or
  brain/chat content in a prompt (a guard refuses obvious cases; you are still responsible). Check the answer before using it.
"""
APPROVED = RULES + """- The owner APPROVED one specific change for this item (the [approved #N] request in its description). Do exactly that change and
  nothing more, following CLAUDE.md section 3 (back up first, `ha core check`, reload instead of restart, safe_deploy.py for dashboards).
  If it turns out riskier than the request described, do not do it: return "needs_ok" with an updated question.
  Return "done" if the approved change is made and checked.
"""
READ_TOOLS = ["Read", "Glob", "Grep", "WebSearch", "WebFetch",
    "Edit(//homeassistant/claude_scripts/overnight/work/**)", "Write(//homeassistant/claude_scripts/overnight/work/**)",
    "Bash(ha core check)", "Bash(python3 /homeassistant/claude_scripts/claude_budget.py status)",
    "Bash(python3 /homeassistant/claude_scripts/ai_mailbox/ai_mailbox.py:*)",
    "mcp__house-brain__brain_help", "mcp__house-brain__brain_index", "mcp__house-brain__brain_search", "mcp__house-brain__brain_read",
    "mcp__house-brain__brain_list", "mcp__house-brain__brain_links", "mcp__house-brain__brain_recent", "mcp__house-brain__brain_write",
    "mcp__house-brain__brain_append",
    "mcp__homeassistant__get_entity", "mcp__homeassistant__search_entities_tool", "mcp__homeassistant__list_entities",
    "mcp__homeassistant__get_entities_by_area", "mcp__homeassistant__domain_summary_tool", "mcp__homeassistant__get_history",
    "mcp__homeassistant__get_history_range", "mcp__homeassistant__get_statistics", "mcp__homeassistant__get_statistics_range",
    "mcp__homeassistant__list_automations", "mcp__homeassistant__get_error_log", "mcp__homeassistant__get_version",
    "mcp__homeassistant__system_overview"]
TOKEN_FILE = "/homeassistant/.claudecode/oauth_token"
