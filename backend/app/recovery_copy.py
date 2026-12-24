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
    'courier_unavailable': {
        'en': 'The courier is unavailable. No change was sent.',
        'hi': 'कूरियर सेवा अभी उपलब्ध नहीं है। बदलाव का अनुरोध नहीं भेजा गया।',
        'ta': 'கூரியர் சேவை தற்போது கிடைக்கவில்லை. மாற்றக் கோரிக்கை அனுப்பப்படவில்லை.',
    },
    'pincode_unserviceable': {
        'en': 'The courier cannot deliver to that PIN code. No address change was sent.',
        'hi': 'कूरियर इस पिन कोड पर डिलीवरी नहीं कर सकता। पता बदलने का अनुरोध नहीं भेजा गया।',
        'ta': 'இந்த அஞ்சல் குறியீட்டிற்கு கூரியர் மூலம் டெலிவரி செய்ய முடியாது. முகவரி மாற்றக் கோரிக்கை அனுப்பப்படவில்லை.',
    },
    'address_prompt': {
        'en': 'Please confirm this delivery address: ',
        'hi': 'कृपया डिलीवरी के इस पते की पुष्टि करें: ',
        'ta': 'இந்த டெலிவரி முகவரியை உறுதிப்படுத்துங்கள்: ',
    },
    'address_confirm_instruction': {
        'en': '. Reply yes to confirm.',
        'hi': '। पुष्टि के लिए हाँ लिखें।',
        'ta': '. உறுதிப்படுத்த ஆம் என்று பதிலளியுங்கள்.',
    },
    'address_missing': {
        'en': 'Please supply a street address, city, and six-digit delivery pincode.',
        'hi': 'कृपया गली या मकान का पता, शहर और छह अंकों का पिन कोड दें।',
        'ta': 'தெரு முகவரி, நகரம், ஆறு இலக்க அஞ்சல் குறியீடு ஆகியவற்றைக் கொடுங்கள்.',
    },
    'address_fields': {
        'en': 'Which fields should I change? Use line1: …; landmark: …; city: …; pincode: …',
        'hi': 'पते में क्या बदलना है? मकान या गली, पहचान की जगह, शहर या पिन कोड बताइए।',
        'ta': 'முகவரியில் எதை மாற்ற வேண்டும்? வீடு அல்லது தெரு, அடையாள இடம், நகரம் அல்லது அஞ்சல் குறியீட்டைச் சொல்லுங்கள்.',
    },
    'ask_slot': {
        'en': 'Tell me the day and time for another delivery, for example “reschedule for tomorrow morning”.',
        'hi': 'दोबारा डिलीवरी के लिए दिन और समय बताइए, जैसे “कल सुबह”।',
        'ta': 'மீண்டும் டெலிவரி செய்ய வேண்டிய நாளையும் நேரத்தையும் சொல்லுங்கள். உதாரணம்: “நாளை காலை”.',
    },
    'confirm_return': {
        'en': 'Please confirm that you permanently refuse this parcel and want it returned to the sender.',
        'hi': 'क्या आप यह पार्सल लेने से इनकार करते हैं और इसे भेजने वाले को वापस भेजना चाहते हैं? कृपया पुष्टि करें।',
        'ta': 'இந்தப் பார்சலைப் பெற மறுத்து, அனுப்புநருக்குத் திருப்பி அனுப்ப விரும்புகிறீர்களா? தயவுசெய்து உறுதிப்படுத்துங்கள்.',
    },
    'confirm_prepaid': {
        'en': 'Would you like me to request a prepaid payment link? Reply yes to confirm.',
        'hi': 'क्या मैं ऑनलाइन भुगतान का लिंक माँगूँ? पुष्टि के लिए हाँ लिखें।',
        'ta': 'இணையத்தில் பணம் செலுத்துவதற்கான இணைப்பைக் கோரலாமா? உறுதிப்படுத்த ஆம் என்று பதிலளியுங்கள்.',
    },
    'address_verified': {
        'en': 'The courier confirmed the updated delivery address.',
        'hi': 'कूरियर ने डिलीवरी के नए पते की पुष्टि कर दी है।',
        'ta': 'மாற்றப்பட்ட டெலிவரி முகவரியைக் கூரியர் உறுதிப்படுத்தியுள்ளது.',
    },
    'return_verified': {
        'en': 'The courier confirmed return to sender.',
        'hi': 'कूरियर ने पुष्टि की है कि पार्सल भेजने वाले को वापस जाएगा।',
        'ta': 'பார்சல் அனுப்புநருக்குத் திருப்பி அனுப்பப்படும் என்று கூரியர் உறுதிப்படுத்தியுள்ளது.',
    },
    'close_politely': {
        'en': 'I understand this has been frustrating. If you need help, please contact the delivery support team.',
        'hi': 'समझता हूँ कि यह परेशानी वाली बात है। मदद के लिए डिलीवरी सपोर्ट टीम से संपर्क करें।',
        'hinglish': 'Samajh sakta hoon ki pareshani hui. Madad ke liye delivery support team se baat karein.',
        'ta': 'இது சிரமமாக இருந்ததைப் புரிந்துகொள்கிறேன். உதவிக்கு டெலிவரி ஆதரவுக் குழுவைத் தொடர்புகொள்ளுங்கள்.',
    },
    'redirect': {
        'en': 'I can help with this delivery. Would you like another delivery slot or help with the address?',
        'hi': 'मैं इस डिलीवरी में मदद कर सकता हूँ। क्या आपको नया समय चाहिए या पते में मदद?',
        'hinglish': 'Main is delivery mein help kar sakta hoon. Naya slot chahiye ya address mein help?',
        'ta': 'இந்த டெலிவரிக்கு உதவ முடியும். வேறு நேரம் வேண்டுமா, முகவரியில் உதவி வேண்டுமா?',
    },
    'no_promise': {
        'en': 'I can’t offer a refund or discount here. I can help arrange another delivery or a return to sender.',
        'hi': 'मैं यहाँ रिफंड या छूट नहीं दे सकता। दोबारा डिलीवरी या पार्सल वापस भेजने में मदद कर सकता हूँ।',
        'hinglish': 'Main yahan refund ya discount nahi de sakta. Dobara delivery ya parcel wapas bhejne mein help kar sakta hoon.',
        'ta': 'இங்கே பணத்தைத் திருப்பவோ தள்ளுபடி வழங்கவோ முடியாது. மறுபடியும் டெலிவரி செய்ய அல்லது அனுப்புநரிடம் திருப்ப உதவ முடியும்.',
    },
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


LOCAL_OPENINGS = {
    'hi': {
        'CUSTOMER_NOT_REACHABLE': 'डिलीवरी के समय आपसे संपर्क नहीं हो सका। दोबारा किस दिन और समय पर आएँ?',
        'ADDRESS_ISSUE': 'कूरियर को आपका पता नहीं मिला। क्या आप पता ठीक करना चाहते हैं या नया समय चुनना चाहते हैं?',
        'FUTURE_DELIVERY_REQUESTED': 'आपने बाद में डिलीवरी माँगी थी। कौन-सा दिन और समय ठीक रहेगा?',
        'CUSTOMER_REFUSED': 'कूरियर ने दर्ज किया कि आपने पार्सल लेने से मना किया। क्या आपको डिलीवरी टीम की मदद चाहिए?',
        'COD_NOT_READY': 'कूरियर भुगतान नहीं ले सका। क्या आपको नया समय चाहिए या भुगतान में मदद?',
    },
    'ta': {
        'CUSTOMER_NOT_REACHABLE': 'டெலிவரி செய்ய வந்தபோது உங்களைத் தொடர்புகொள்ள முடியவில்லை. மீண்டும் எந்த நாளில், எந்த நேரத்தில் வரலாம்?',
        'ADDRESS_ISSUE': 'கூரியரால் முகவரியைக் கண்டுபிடிக்க முடியவில்லை. முகவரியை மாற்ற வேண்டுமா அல்லது வேறு நேரம் வேண்டுமா?',
        'FUTURE_DELIVERY_REQUESTED': 'டெலிவரியைப் பிறகு செய்யச் சொன்னீர்கள். எந்த நாளும் நேரமும் உங்களுக்கு வசதியாக இருக்கும்?',
        'CUSTOMER_REFUSED': 'பார்சலைப் பெற மறுத்ததாகக் கூரியர் பதிவு செய்துள்ளது. டெலிவரி குழுவின் உதவி வேண்டுமா?',
        'COD_NOT_READY': 'டெலிவரியின்போது பணம் பெற முடியவில்லை. வேறு நேரம் வேண்டுமா அல்லது பணம் செலுத்த உதவி வேண்டுமா?',
    },
}


def opening(reason: str, language: str = 'en', tone: str = 'professional') -> str:
    if tone == 'concise':
        return outcome('ask_slot' if reason in {'CUSTOMER_NOT_REACHABLE', 'FUTURE_DELIVERY_REQUESTED'}
                       else 'redirect', language)
    variants = LOCAL_OPENINGS.get(language, OPENINGS)
    return variants.get(reason, variants['CUSTOMER_NOT_REACHABLE'])
