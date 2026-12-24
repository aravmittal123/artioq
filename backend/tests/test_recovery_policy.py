import pytest

from app.recovery_policy import TurnDecision, decide_turn


@pytest.mark.parametrize('message', [' STOP! ', 'mujhe message mat karo', 'STOP bhejna band karo',
                                    'संदेश मत भेजो।', 'செய்தி அனுப்ப வேண்டாம்',
                                    "Don't message me again.", 'Message mat karna.',
                                    'मुझे आगे मैसेज मत करना।', 'இனிமேல் எனக்கு மெசேஜ் அனுப்ப வேண்டாம்.'])
def test_opt_out_is_independent_of_confirmation_state(message):
    assert decide_turn(message, state='AWAITING_CONFIRMATION', current_revision=2,
                       presented_revision=1) == TurnDecision.STOP_CONTACT


@pytest.mark.parametrize('message', ['Yes!', 'haan', 'हाँ।', 'ஆம்'])
def test_explicit_confirmation_requires_current_proposal(message):
    assert decide_turn(message, state='AWAITING_CONFIRMATION', current_revision=2,
                       presented_revision=2) == TurnDecision.CONFIRMED
    assert decide_turn(message, state='AWAITING_CONFIRMATION', current_revision=2,
                       presented_revision=1) == TurnDecision.CONTINUE


@pytest.mark.parametrize('message', ['ok', 'yes, but tomorrow', 'yes if it is free', 'yes, change the address'])
def test_ambiguous_or_conditional_reply_cannot_confirm(message):
    assert decide_turn(message, state='AWAITING_CONFIRMATION', current_revision=2,
                       presented_revision=2) == TurnDecision.CONTINUE


@pytest.mark.parametrize('message', ['Stop the delivery.', "Don't stop the delivery.", 'Cancel this parcel.'])
def test_shipment_control_is_not_contact_opt_out(message):
    assert decide_turn(message, state='AWAITING_CONFIRMATION', current_revision=2,
                       presented_revision=2) == TurnDecision.CONTINUE
