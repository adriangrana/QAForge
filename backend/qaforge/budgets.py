"""M1 operator limits may reduce, never increase, the reference fixture limits."""
DEFAULTS = {"max_actions": 60, "max_states": 10, "max_requests": 100, "seconds": 45}


def normalize(budget=None):
    if budget is None:
        return DEFAULTS.copy()
    if not isinstance(budget, dict) or set(budget) != set(DEFAULTS):
        raise ValueError("Invalid execution budget")
    if any(type(budget[k]) is not int or not 1 <= budget[k] <= limit
           for k, limit in DEFAULTS.items()):
        raise ValueError("Execution budget outside fixture limits")
    return budget.copy()
