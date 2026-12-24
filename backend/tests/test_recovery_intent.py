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


@pytest.mark.parametrize('message,slot', [
    ('फ़ोन बंद था। कल शाम को भेज दीजिए।', 'evening'),
    ('Main ghar pe nahi tha, kal dopahar theek hai', 'afternoon'),
])
def test_future_context_resolves_kal_without_using_past_clause(message, slot):
    result = interpret(message)
    assert (result.primary, result.day_offset, result.slot) == (Intent.REATTEMPT, 1, slot)
    assert not result.needs_clarification


def test_request_to_send_upi_link_is_not_a_reschedule():
    result = interpret('UPI link bhej do, abhi pay karta hoon')
    assert result.primary == Intent.PREPAID
    assert not result.secondary
    assert not result.needs_clarification


@pytest.mark.parametrize('explicit,temporary', [
    ('Please send this parcel back', 'I cannot take this parcel today'),
    ('mujhe yeh parcel nahi chahiye', 'Mujhe aaj parcel nahi chahiye'),
    ('इस पार्सल वापस भेज दीजिए', 'मुझे यह पार्सल आज नहीं चाहिए'),
    ('இந்த ஆர்டர் எனக்கு வேண்டாம்', 'இந்த ஆர்டர் இன்று எனக்கு வேண்டாம்'),
])
def test_explicit_refusal_distinguished_from_temporary_unavailability(explicit, temporary):
    from app.recovery_intent import is_explicit_refusal

    assert is_explicit_refusal(explicit)
    assert interpret(explicit).primary == Intent.REFUSAL
    assert not is_explicit_refusal(temporary)
