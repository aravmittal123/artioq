"""Customer-facing recovery messages shared by chat and simulated outreach."""

OPENINGS = {
    'CUSTOMER_NOT_REACHABLE': 'We couldn’t reach you during delivery. What day and time would work for another attempt?',
    'ADDRESS_ISSUE': 'The courier couldn’t locate the delivery address. Would you like help with the address or another attempt?',
    'FUTURE_DELIVERY_REQUESTED': 'You requested a later delivery. What day and time would work for you?',
    'CUSTOMER_REFUSED': 'The courier marked the parcel as refused. Would you like help from the delivery team?',
    'COD_NOT_READY': 'The courier couldn’t collect payment. Would you like another slot or help with payment options?',
}

REMINDERS = {
    'en': 'Do you still need help with this delivery? Reply STOP to opt out.',
    'hi': 'क्या आपको इस डिलीवरी में अब भी मदद चाहिए? संदेश बंद करने के लिए STOP लिखें।',
    'hinglish': 'Delivery mein abhi bhi help chahiye? Messages band karne ke liye STOP likhein.',
    'ta': 'இந்த டெலிவரிக்கு இன்னும் உதவி வேண்டுமா? செய்திகளை நிறுத்த STOP என்று பதிலளிக்கவும்.',
}

OUTCOMES = {
    'stop': {
        'en': 'You have opted out of messages for this delivery.',
        'hi': 'इस डिलीवरी के लिए अब आपको संदेश नहीं भेजे जाएँगे।',
        'hinglish': 'Is delivery ke liye ab aapko messages nahi bheje jayenge.',
        'ta': 'இந்த டெலிவரிக்கான செய்திகள் இனி அனுப்பப்படாது.',
    },
    'uncertain': {
        'en': 'I couldn’t verify the courier update yet. The delivery team can check it.',
        'hi': 'कूरियर का अपडेट अभी पक्का नहीं हुआ है। डिलीवरी टीम इसकी जाँच कर सकती है।',
        'hinglish': 'Courier ka update abhi confirm nahi hua. Delivery team check kar sakti hai.',
        'ta': 'கூரியர் மாற்றம் இன்னும் உறுதியாகவில்லை. டெலிவரி குழு அதைச் சரிபார்க்கலாம்.',
    },
    'clarify': {
        'en': 'Please clarify one request at a time. If you permanently refuse the parcel, say “I refuse this parcel”.',
        'hi': 'कृपया एक बार में एक बात बताइए। अगर पार्सल वापस भेजना है, तो साफ़ बताइए।',
        'hinglish': 'Ek baar mein ek request bataiye. Parcel pakka wapas bhejna hai toh saaf bataiye.',
        'ta': 'தயவுசெய்து ஒரு கோரிக்கையை மட்டும் சொல்லுங்கள். பார்சலைத் திருப்ப வேண்டுமெனில் அதைத் தெளிவாகச் சொல்லுங்கள்.',
    },
}


def outcome(kind: str, language: str) -> str:
    variants = OUTCOMES[kind]
    return variants.get(language, variants['en'])


def opening(reason: str) -> str:
    return OPENINGS.get(reason, OPENINGS['CUSTOMER_NOT_REACHABLE'])
