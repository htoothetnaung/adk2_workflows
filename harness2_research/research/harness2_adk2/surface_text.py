"""ADK runtime file documentation plugged into upstream's pinned prompt registry.

Only the substrate description changes. All INV/DOM, composition, selection and
reflection instructions remain the official prompt generators/templates.
"""
from dataclasses import replace
from harness2.core import prompts

ADK_FILES = '''# ADK EDITABLE FILE SURFACE

Edit existing files under context/harness/ only. Untouched files are inherited.
- system_prompt.md: ADK executor instructions, included in the main context.
- guardrails.py: procedural tool callbacks. Host business policy is immutable.
- memory.md: rollout-local working guidance, reset for every execution.
- skills/procedure/SKILL.md: an on-demand ADK skill. Keep name: procedure and a description.
- tool_guidance.md: main-context tool instructions; name the procedure skill so it is discoverable.
- scripts/helper.py: Python helper, executed only in the isolated rollout container.
- subagents.json: a list of at most two named delegate roles with name, description and instruction.
  The host fixes their model and permissions. They run in their own ADK context.
- middleware.py: ADK BasePlugin hooks, activated inside the tool loop in the container.

The eight paths and their interfaces must remain intact. Additional files are unsupported
by this bounded research adapter. Prefer on-demand skills or helpers over long standing
instructions when they fit. Do not change the task's output contract or the fixed policy.
Never execute candidate code in this improvement session; inspect it as evidence.
Reply with the official mission's notes; leave files unchanged for KEEP_BASE.
'''


def register():
    oc = prompts._SURFACE_TEXTS['opencode']
    inv = oc.inv.replace('`plugin/<name>.ts` hook', '`middleware.py` ADK plugin hook')
    prompts._SURFACE_TEXTS['adk'] = replace(oc, surface_md=ADK_FILES, tts_surface=ADK_FILES, inv=inv)
    teaching = ('# TEACHING SURFACE\ncontext/harness/workflow is the base instruction; '
        'draft and sources are optional instruction components. Edit those three files only. '
        'All outcomes are authored teaching examples. Reply using the mission format.')
    prompts._SURFACE_TEXTS['adk_teaching'] = replace(oc, surface_md=teaching, tts_surface=teaching)
