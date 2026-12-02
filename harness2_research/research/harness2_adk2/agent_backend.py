"""The unbudgeted research adapter is retired; use the ledger-backed live CLI."""
class AdkAgentBackend:
    def __init__(self,*args,**kwargs):
        raise RuntimeError('Use research.harness2_adk2.live: pinned official Harness2, gpt-6-luna and shared budget. Historical adapter is legacy_agent_backend.py.')
