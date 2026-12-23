import pytest

from app.recovery_intent import Intent, interpret


@pytest.mark.parametrize('message,language,expected', [
    ('Please reschedule for evening', 'en', Intent.REATTEMPT),
    ('मेरा पता बदलना है', 'hi', Intent.ADDRESS),
    ('Parso bhejna', 'hinglish', Intent.REATTEMPT),
    ('நாளை காலை', 'ta', Intent.REATTEMPT),
    ('செய்தி அனுப்ப வேண்டாம்', 'ta', Intent.OPT_OUT),
])
def test_multilingual_intent(message, language, expected):
    result = interpret(message)
    assert result.language == language
    assert result.primary == expected


def test_negated_action_does_not_hide_second_intent():
    result = interpret('Address change mat karo, parso evening mein bhejna')
    assert result.primary == Intent.REATTEMPT
    assert result.negated == [Intent.ADDRESS]
    assert result.slot == 'evening'
    assert result.needs_clarification


def test_multiple_intents_and_ambiguous_pincode():
    result = interpret('Change my address from 110001 to 110002, and send a payment link')
    assert set([result.primary, *result.secondary]) == {Intent.ADDRESS, Intent.PREPAID}
    assert result.pincode is None
    assert result.needs_clarification
