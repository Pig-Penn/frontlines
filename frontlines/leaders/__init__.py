"""Leaders: whatever decides a nation's orders each turn (contracts section 6.8).

``base`` holds the shared interface and ``make_leader``; ``scripted`` holds
deterministic rule-based leaders used to test the engine for free. The
Claude-backed leader lives in ``claude`` and is imported only when asked for.
"""
