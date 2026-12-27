TRANSITIONS = {
    'NEW': {'CONTACTED', 'OPTED_OUT', 'NEEDS_REVIEW'},
    'CONTACTED': {'COLLECTING', 'AWAITING_CONFIRMATION', 'OPTED_OUT', 'CLOSED_REFUSED', 'HUMAN_OWNED', 'NEEDS_REVIEW'},
    'COLLECTING': {'AWAITING_CONFIRMATION', 'OPTED_OUT', 'CLOSED_REFUSED', 'HUMAN_OWNED', 'NEEDS_REVIEW'},
    'AWAITING_CONFIRMATION': {'COLLECTING', 'EXECUTING', 'OPTED_OUT', 'CLOSED_REFUSED', 'HUMAN_OWNED', 'NEEDS_REVIEW'},
    'EXECUTING': {'VERIFYING', 'NEEDS_REVIEW'},
    'VERIFYING': {'RESOLVED', 'NEEDS_REVIEW'},
    'NEEDS_REVIEW': {'COLLECTING', 'HUMAN_OWNED', 'OPTED_OUT'},  # The customer came back with a clear request.
    'HUMAN_OWNED': {'COLLECTING', 'AWAITING_CONFIRMATION', 'NEEDS_REVIEW'},
}


def transition(current: str, target: str) -> str:
    if target not in TRANSITIONS.get(current, set()):
        raise ValueError(f'Invalid transition: {current} -> {target}')
    return target
