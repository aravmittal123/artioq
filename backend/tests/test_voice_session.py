import asyncio

from app.voice_session import VoiceSessionAdapter


def test_tamil_final_turn_normalizes_digits_and_renders_reply_for_speech():
    class Speech:
        async def transcribe(self, audio, language):
            return 'அஞ்சல் குறியீடு ௬௦௦௦௦௧'

        async def synthesize(self, text, language):
            assert language == 'ta'
            assert '23 டிசம்பர் 2026' in text
            assert '9 மணி 30 நிமிடம்' in text
            assert 'ஆறு பூஜ்ஜியம் பூஜ்ஜியம் பூஜ்ஜியம் பூஜ்ஜியம் ஒன்று' in text
            return b'synthesized'

    async def handle(session_id, text):
        assert session_id == 'test'
        assert text == 'அஞ்சல் குறியீடு 600001'
        return '2026-12-23 அன்று 09:30. அஞ்சல் குறியீடு 600001.'

    adapter = VoiceSessionAdapter(Speech(), Speech(), handle)
    assert asyncio.run(adapter.respond('test', b'audio', 'ta', consent=True, final=True)) == b'synthesized'


def test_voice_stop_returns_tamil_acknowledgment(monkeypatch):
    from contextlib import nullcontext
    from app import recovery

    monkeypatch.setattr(recovery, 'SessionLocal', lambda: nullcontext(None))
    monkeypatch.setattr(recovery, 'authenticated_turn', lambda *args, **kwargs: {
        'decision': 'STOP_CONTACT', 'interpretation': {'language': 'ta'},
    })
    assert 'செய்திகள் இனி அனுப்பப்படாது' in recovery.process_voice_turn(
        'synthetic', 'synthetic', None, 'செய்தி அனுப்ப வேண்டாம்'
    )
