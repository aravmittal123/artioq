"""Customer-facing recovery messages shared by chat and simulated outreach."""
from datetime import datetime
from zoneinfo import ZoneInfo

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
        'ta': 'தெரு முகவரி, நகரம் மற்றும் ஆறு இலக்க அஞ்சல் குறியீட்டைத் தெரிவியுங்கள்.',
    },
    'address_fields': {
        'en': 'What should I change in the address? Please send the house and street, a landmark, the city or the PIN code.',
        'hi': 'पते में क्या बदलना है? मकान या गली, पास की कोई पहचान वाली जगह, शहर या पिन कोड बताइए।',
        'ta': 'முகவரியில் எதை மாற்ற வேண்டும்? வீடு அல்லது தெரு, அடையாள இடம், நகரம் அல்லது அஞ்சல் குறியீட்டைச் சொல்லுங்கள்.',
    },
    'ask_slot': {
        'en': 'Tell me the day and time for another delivery, for example “{example}”.',
        'hi': 'दोबारा डिलीवरी के लिए दिन और समय बताइए, जैसे “{example}”।',
        'ta': 'மீண்டும் டெலிவரி செய்ய வேண்டிய நாளையும் நேரத்தையும் சொல்லுங்கள். உதாரணம்: “{example}”.',
    },
    'confirm_return': {
        'en': 'Please confirm that you permanently refuse this parcel and want it returned to the sender.',
        'hi': 'क्या आप पार्सल लेने से मना करके उसे भेजने वाले के पास वापस भेजना चाहते हैं? पुष्टि के लिए हाँ लिखें।',
        'ta': 'இந்தப் பார்சலைப் பெறாமல், அனுப்பியவருக்கே திருப்பி அனுப்ப விரும்புகிறீர்களா? உறுதிப்படுத்த ஆம் என்று பதிலளியுங்கள்.',
    },
    'confirm_prepaid': {
        'en': 'Would you like me to request a prepaid payment link? Reply yes to confirm.',
        'hi': 'क्या आप ऑनलाइन भुगतान का लिंक चाहते हैं? लिंक मँगाने की पुष्टि के लिए हाँ लिखें।',
        'ta': 'ஆன்லைனில் பணம் செலுத்தும் இணைப்பு வேண்டுமா? இணைப்பைக் கோர ஆம் என்று பதிலளியுங்கள்.',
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
    'declined': {
        'en': 'No problem, nothing has been changed. Would you like a different day or time, a corrected address, or something else?',
        'hi': 'कोई बात नहीं, कुछ भी बदला नहीं गया है। क्या आपको दूसरा दिन या समय चाहिए, पता ठीक करना है, या कुछ और?',
        'hinglish': 'Koi baat nahi, kuch bhi change nahi hua. Doosra din ya time chahiye, address theek karna hai, ya kuch aur?',
        'ta': 'பரவாயில்லை, எதுவும் மாற்றப்படவில்லை. வேறு நாள் அல்லது நேரம் வேண்டுமா, முகவரியைத் திருத்த வேண்டுமா, வேறு ஏதாவது வேண்டுமா?',
    },
    'outside_window': {
        'en': 'We can deliver from today up to three days ahead, except Sunday. Which day and time suits you: morning, afternoon or evening?',
        'hi': 'डिलीवरी आज से अगले तीन दिन तक हो सकती है, रविवार को नहीं। कौन-सा दिन और समय ठीक रहेगा: सुबह, दोपहर या शाम?',
        'hinglish': 'Delivery aaj se agle teen din tak ho sakti hai, Sunday ko nahi. Kaunsa din aur time theek rahega: subah, dopahar ya shaam?',
        'ta': 'இன்று முதல் அடுத்த மூன்று நாட்கள் வரை டெலிவரி செய்யலாம், ஞாயிற்றுக்கிழமை தவிர. எந்த நாள், எந்த நேரம் வசதி: காலை, மதியம் அல்லது மாலை?',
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
    'not_offered': {
        'en': 'I can’t make that change here, so nothing was sent. You can ask for a person from the delivery team.',
        'hi': 'यह बदलाव यहाँ नहीं हो सकता, इसलिए कुछ नहीं भेजा गया। आप डिलीवरी टीम के किसी व्यक्ति से बात करने के लिए कह सकते हैं।',
        'hinglish': 'Yeh change yahan nahi ho sakta, isliye kuch nahi bheja gaya. Aap delivery team ke kisi insaan se baat karne ko keh sakte hain.',
        'ta': 'இந்த மாற்றத்தை இங்கே செய்ய முடியாது, எனவே எதுவும் அனுப்பப்படவில்லை. டெலிவரி குழுவில் ஒருவரிடம் பேச வேண்டும் என்று கேட்கலாம்.',
    },
    'clarify': {
        'en': 'Please clarify one request at a time. If you permanently refuse the parcel, say “I refuse this parcel”.',
        'hi': 'कृपया एक बार में एक बात बताइए। अगर पार्सल वापस भेजना है, तो साफ़ बताइए।',
        'hinglish': 'Ek baar mein ek request bataiye. Parcel pakka wapas bhejna hai toh saaf bataiye.',
        'ta': 'தயவுசெய்து ஒரு கோரிக்கையை மட்டும் சொல்லுங்கள். பார்சலைத் திருப்ப வேண்டுமெனில் அதைத் தெளிவாகச் சொல்லுங்கள்.',
    },
}


# Fixed templates keep operational status and payment semantics identical across languages.
for key, english, hindi, tamil in (
    ('already_opted_out', 'This shipment has opted out of contact.',
     'इस शिपमेंट के लिए संदेश बंद कर दिए गए हैं।', 'இந்தப் பார்சலுக்கான செய்திகள் நிறுத்தப்பட்டுள்ளன.'),
    ('cod_only', 'Only a cash-on-delivery shipment can request a new prepaid link here.',
     'यहाँ ऑनलाइन भुगतान का नया लिंक केवल कैश ऑन डिलीवरी वाले पार्सल के लिए माँगा जा सकता है।',
     'பெறும்போது பணம் செலுத்த வேண்டிய பார்சலுக்கு மட்டுமே இங்கு புதிய இணையப் பணப்பரிவர்த்தனை இணைப்பைக் கோர முடியும்.'),
    ('invalid_proposal', 'The proposal has invalid shipment details. The delivery team can help.',
     'इस अनुरोध में शिपमेंट की जानकारी सही नहीं है। डिलीवरी टीम मदद कर सकती है।',
     'இந்தக் கோரிக்கையில் பார்சல் விவரங்கள் சரியாக இல்லை. டெலிவரி குழு உதவலாம்.'),
    ('write_rejected', 'The courier update could not be applied. The delivery team can help.',
     'कूरियर बदलाव लागू नहीं कर सका। डिलीवरी टीम मदद कर सकती है।',
     'கூரியரால் மாற்றத்தைச் செய்ய முடியவில்லை. டெலிவரி குழு உதவலாம்.'),
    ('shipment_changed', 'The shipment changed before I could apply this request. Please contact the delivery team.',
     'अनुरोध लागू करने से पहले शिपमेंट की स्थिति बदल गई। कृपया डिलीवरी टीम से संपर्क करें।',
     'கோரிக்கையைச் செயல்படுத்தும் முன் பார்சலின் நிலை மாறிவிட்டது. டெலிவரி குழுவைத் தொடர்புகொள்ளுங்கள்.'),
    ('conversation_changed', 'This conversation changed. No new action was proposed.',
     'बातचीत की स्थिति बदल गई है। कोई नया बदलाव सुझाया नहीं गया।',
     'உரையாடலின் நிலை மாறிவிட்டது. புதிய நடவடிக்கை எதுவும் முன்மொழியப்படவில்லை.'),
    ('already_confirmed', 'A previous action is already confirmed. The delivery team can help.',
     'पहले के अनुरोध की पुष्टि हो चुकी है। डिलीवरी टीम मदद कर सकती है।',
     'முந்தைய கோரிக்கை ஏற்கெனவே உறுதிசெய்யப்பட்டது. டெலிவரி குழு உதவலாம்.'),
    ('human_owned', 'The delivery team is handling this conversation.',
     'डिलीवरी टीम इस बातचीत को संभाल रही है।', 'டெலிவரி குழு இந்த உரையாடலைக் கவனித்துக்கொள்கிறது.'),
    ('human_request', 'I have asked the delivery team to take over. You can also tell me here what you would like to change.',
     'मैंने डिलीवरी टीम को आपसे बात करने के लिए कह दिया है। आप यहाँ भी बता सकते हैं कि क्या बदलना है।',
     'உங்களுடன் பேசும்படி டெலிவரி குழுவிடம் தெரிவித்துள்ளேன். என்ன மாற்ற வேண்டும் என்பதை இங்கேயும் சொல்லலாம்.'),
    ('support', 'The delivery team can help with this request.',
     'डिलीवरी टीम इस अनुरोध में मदद कर सकती है।', 'இந்தக் கோரிக்கையில் டெலிவரி குழு உதவலாம்.'),
    ('date_expired', 'That delivery date is no longer available. Please request a new slot.',
     'उस तारीख पर डिलीवरी अब संभव नहीं है। कृपया नया दिन और समय बताइए।',
     'அந்தத் தேதியில் இனி டெலிவரி செய்ய முடியாது. வேறு நாளையும் நேரத்தையும் சொல்லுங்கள்.'),
    ('slot_rejected', 'The courier did not accept that slot. The delivery team can help.',
     'कूरियर ने वह समय स्वीकार नहीं किया। डिलीवरी टीम मदद कर सकती है।',
     'அந்த நேரத்தைக் கூரியர் ஏற்கவில்லை. டெலிவரி குழு உதவலாம்.'),
    ('prepaid_verified', 'The courier recorded the prepaid request. Payment is not confirmed.',
     'कूरियर ने ऑनलाइन भुगतान का अनुरोध दर्ज किया है। भुगतान की पुष्टि नहीं हुई है।',
     'இணையத்தில் பணம் செலுத்தும் கோரிக்கையைக் கூரியர் பதிவு செய்துள்ளது. பணம் செலுத்தப்பட்டதா என்பது இன்னும் உறுதியாகவில்லை.'),
    ('advisory_instructions', ' Please state the action you want in your own words.',
     ' कृपया अपने शब्दों में बताइए कि आप कौन-सा बदलाव चाहते हैं।',
     ' என்ன செய்ய வேண்டும் என்பதை உங்கள் சொற்களில் தெளிவாகச் சொல்லுங்கள்.'),
    ('advisory_address_update', 'Would you like to correct the delivery address first?',
     'क्या आप पहले डिलीवरी का पता ठीक करना चाहते हैं?', 'முதலில் டெலிவரி முகவரியைச் சரிசெய்ய விரும்புகிறீர்களா?'),
    ('advisory_prepaid', 'Would you like to request a prepaid link first?',
     'क्या आप पहले ऑनलाइन भुगतान का लिंक माँगना चाहते हैं?', 'முதலில் இணையத்தில் பணம் செலுத்த இணைப்பைக் கோர விரும்புகிறீர்களா?'),
    ('advisory_rto', 'Would you like to discuss returning the parcel first?',
     'क्या आप पहले पार्सल वापस भेजने के बारे में बात करना चाहते हैं?', 'முதலில் பார்சலைத் திருப்பி அனுப்புவது பற்றிப் பேச விரும்புகிறீர்களா?'),
    ('advisory_reattempt', 'Would you like to arrange another delivery first?',
     'क्या आप पहले दोबारा डिलीवरी का समय तय करना चाहते हैं?', 'முதலில் மீண்டும் டெலிவரி செய்ய நேரம் ஏற்பாடு செய்ய விரும்புகிறீர்களா?'),
    ('pincode_unknown', 'That PIN code was not found in the postal directory. Please check it.',
     'यह पिन कोड डाक निर्देशिका में नहीं मिला। कृपया इसे जाँच लें।',
     'இந்த அஞ்சல் குறியீடு அஞ்சல் பட்டியலில் இல்லை. தயவுசெய்து சரிபாருங்கள்.'),
    ('address_rejected', 'That address will not be used, and nothing was changed. Which part is wrong: the street, landmark, city or PIN code? '
     'Please send the correct one.',
     'वह पता इस्तेमाल नहीं होगा और कुछ भी बदला नहीं गया है। क्या गलत है: गली या मकान, पहचान वाली जगह, शहर या पिन कोड? सही जानकारी भेजिए।',
     'அந்த முகவரி பயன்படுத்தப்படாது, எதுவும் மாற்றப்படவில்லை. எது தவறு: தெரு, அடையாள இடம், நகரம் அல்லது அஞ்சல் குறியீடு? சரியானதை அனுப்புங்கள்.'),
    ('postal_unavailable', 'I could not check the postal directory. No address change was sent.',
     'डाक निर्देशिका की जाँच नहीं हो सकी। पता बदलने का अनुरोध नहीं भेजा गया।',
     'அஞ்சல் பட்டியலைச் சரிபார்க்க முடியவில்லை. முகவரி மாற்றக் கோரிக்கை அனுப்பப்படவில்லை.'),
    ('payment_link', ' Payment link: ', ' भुगतान का लिंक: ', ' பணம் செலுத்தும் இணைப்பு: '),
):
    OUTCOMES[key] = {'en': english, 'hi': hindi, 'ta': tamil}


HINGLISH = {
    'courier_unavailable': 'Courier service abhi available nahi hai. Koi change nahi bheja gaya.',
    'pincode_unserviceable': 'Courier is PIN code par delivery nahi kar sakta. Address change nahi bheja gaya.',
    'address_prompt': 'Yeh delivery address confirm karein: ',
    'address_confirm_instruction': '. Confirm karne ke liye haan likhein.',
    'address_missing': 'Poora address bhejein: ghar aur gali, city, aur 6 digit ka PIN code.',
    'address_fields': 'Address mein kya badalna hai? Ghar aur gali, landmark, city ya PIN code likhein.',
    'ask_slot': 'Nayi delivery ke liye din aur time batayein, jaise “{example}”.',
    'confirm_return': 'Kya aap yeh parcel nahi lena chahte aur ise sender ko wapas bhejna hai? Confirm karne ke liye haan likhein.',
    'confirm_prepaid': 'Kya aapko online payment ka link chahiye? Confirm karne ke liye haan likhein.',
    'address_verified': 'Courier ne naya delivery address confirm kar diya hai.',
    'return_verified': 'Courier ne confirm kiya hai ki parcel sender ko wapas jaayega.',
    'already_opted_out': 'Is delivery ke messages pehle hi band hain.',
    'cod_only': 'Naya payment link sirf cash on delivery parcel ke liye mil sakta hai.',
    'invalid_proposal': 'Is request ki details sahi nahi hain. Delivery team madad kar sakti hai.',
    'write_rejected': 'Courier update nahi ho saka. Delivery team madad kar sakti hai.',
    'shipment_changed': 'Aapki request se pehle parcel ki details badal gayi. Delivery team se baat karein.',
    'conversation_changed': 'Is baatcheet mein kuch badal gaya hai. Koi naya change nahi kiya gaya.',
    'already_confirmed': 'Ek request pehle hi confirm ho chuki hai. Delivery team madad kar sakti hai.',
    'human_owned': 'Ab delivery team aapse baat kar rahi hai.',
    'human_request': 'Maine delivery team ko aapse baat karne ke liye bata diya hai. Aap yahan bhi bata sakte hain ki kya badalna hai.',
    'support': 'Delivery team is mein madad kar sakti hai.',
    'date_expired': 'Woh delivery date ab available nahi hai. Naya din aur time batayein.',
    'slot_rejected': 'Courier ne woh time accept nahi kiya. Delivery team madad kar sakti hai.',
    'prepaid_verified': 'Courier ne online payment ki request darj kar li hai. Payment abhi confirm nahi hua hai.',
    'advisory_instructions': ' Apne shabdon mein batayein ki aap kya chahte hain.',
    'advisory_address_update': 'Kya aap pehle address theek karna chahte hain?',
    'advisory_prepaid': 'Kya aap pehle online payment ka link chahte hain?',
    'advisory_rto': 'Kya aap pehle parcel wapas bhejne ki baat karna chahte hain?',
    'advisory_reattempt': 'Kya aap pehle nayi delivery ka time tay karna chahte hain?',
    'pincode_unknown': 'Yeh PIN code postal directory mein nahi mila. Ek baar check karein.',
    'address_rejected': 'Woh address use nahi hoga aur kuch change nahi hua. Kya galat hai: gali, landmark, city ya PIN code? Sahi detail bhejein.',
    'postal_unavailable': 'Postal directory check nahi ho saki. Address change nahi bheja gaya.',
    'payment_link': ' Payment link: ',
}
for _kind, _text in HINGLISH.items():
    OUTCOMES[_kind].setdefault('hinglish', _text)


PARTS = {
    'en': {'line1': 'house or street address', 'city': 'city', 'pincode': 'six-digit PIN code', 'landmark': 'landmark'},
    'hi': {'line1': 'मकान या गली का पता', 'city': 'शहर', 'pincode': 'छह अंकों का पिन कोड', 'landmark': 'पास की कोई पहचान वाली जगह'},
    'hinglish': {'line1': 'ghar ya gali ka address', 'city': 'city', 'pincode': '6 digit ka PIN code', 'landmark': 'landmark'},
    'ta': {'line1': 'வீடு அல்லது தெரு முகவரி', 'city': 'நகரம்', 'pincode': 'ஆறு இலக்க அஞ்சல் குறியீடு', 'landmark': 'அடையாள இடம்'},
}
ASK_PARTS = {
    'en': ('Please send: {parts}.', 'I won’t use the old address. '),
    'hi': ('कृपया यह जानकारी भेजिए: {parts}।', 'पुराना पता इस्तेमाल नहीं किया जाएगा। '),
    'hinglish': ('Yeh details bhejein: {parts}.', 'Purana address use nahi hoga. '),
    'ta': ('இந்த விவரங்களை அனுப்புங்கள்: {parts}.', 'பழைய முகவரி பயன்படுத்தப்படாது. '),
}


def address_question(parts, language, *, moved=False):
    """Ask only for the parts still missing."""
    ask, no_old = ASK_PARTS.get(language, ASK_PARTS['en'])
    names = PARTS.get(language, PARTS['en'])
    return (no_old if moved else '') + ask.format(parts=', '.join(names[part] for part in parts))


# The courier does not deliver on Sunday, so the example must not suggest one.
SLOT_EXAMPLES = {
    'en': ('reschedule for tomorrow morning', 'reschedule for the day after tomorrow, morning'),
    'hi': ('कल सुबह', 'परसों सुबह'), 'ta': ('நாளை காலை', 'நாளை மறுநாள் காலை'),
    'hinglish': ('kal subah bhej do', 'parson subah bhej do'),
}


def outcome(kind: str, language: str) -> str:
    variants = OUTCOMES[kind]
    reply = variants.get(language, variants['en'])
    if kind == 'ask_slot':
        saturday = datetime.now(ZoneInfo('Asia/Kolkata')).weekday() == 5
        reply = reply.format(example=SLOT_EXAMPLES.get(language, SLOT_EXAMPLES['en'])[saturday])
    return reply


LOCAL_OPENINGS = {
    'hinglish': {
        'CUSTOMER_NOT_REACHABLE': 'Delivery ke time aapse contact nahi ho paaya. Dobara kis din aur kis time aayein?',
        'ADDRESS_ISSUE': 'Courier ko aapka address nahi mila. Address theek karna hai ya naya delivery time chahiye?',
        'FUTURE_DELIVERY_REQUESTED': 'Aapne baad mein delivery maangi thi. Kaunsa din aur time theek rahega?',
        'CUSTOMER_REFUSED': 'Courier ke hisaab se parcel lene se mana kiya gaya tha. Kya delivery team ki madad chahiye?',
        'COD_NOT_READY': 'Delivery par payment nahi ho paaya. Naya time chahiye ya online payment mein madad?',
    },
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


# Answers to questions and remarks. Each one uses only facts that Artioq holds.
WEEKDAY_NAMES = {
    'en': ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'),
    'hi': ('सोमवार', 'मंगलवार', 'बुधवार', 'गुरुवार', 'शुक्रवार', 'शनिवार', 'रविवार'),
    'hinglish': ('Somvar', 'Mangalvar', 'Budhvar', 'Guruvar', 'Shukravar', 'Shanivar', 'Ravivar'),
    'ta': ('திங்கட்கிழமை', 'செவ்வாய்க்கிழமை', 'புதன்கிழமை', 'வியாழக்கிழமை', 'வெள்ளிக்கிழமை', 'சனிக்கிழமை', 'ஞாயிற்றுக்கிழமை'),
}
for _kind, _english, _hindi, _hinglish, _tamil in (
    ('today', 'Today is {weekday}, {date}.', 'आज {weekday}, {date} है।', 'Aaj {weekday}, {date} hai.', 'இன்று {weekday}, {date}.'),
    ('where', 'I can’t see the parcel’s live location here. The last delivery attempt did not succeed.',
     'मैं यहाँ पार्सल की मौजूदा जगह नहीं देख सकता। पिछली डिलीवरी की कोशिश पूरी नहीं हुई।',
     'Main yahan parcel ki live location nahi dekh sakta. Pichhli delivery ki koshish poori nahi hui.',
     'பார்சல் இப்போது எங்கே உள்ளது என்பதை என்னால் இங்கே பார்க்க முடியாது. கடந்த டெலிவரி முயற்சி நிறைவேறவில்லை.'),
    ('automated', 'I am Artioq, an automated delivery assistant. You can ask for a person at any time.',
     'मैं Artioq हूँ, एक ऑटोमेटेड डिलीवरी सहायक। आप कभी भी किसी व्यक्ति से बात करने के लिए कह सकते हैं।',
     'Main Artioq hoon, ek automated delivery assistant. Aap kabhi bhi kisi insaan se baat karne ko keh sakte hain.',
     'நான் Artioq, தானியங்கி டெலிவரி உதவியாளர். எப்போது வேண்டுமானாலும் ஒருவரிடம் பேச வேண்டும் என்று கேட்கலாம்.'),
    ('complaint', 'I am sorry about the trouble with this delivery.', 'इस डिलीवरी में हुई परेशानी के लिए माफ़ी चाहता हूँ।',
     'Is delivery mein hui pareshani ke liye maafi chahta hoon.', 'இந்த டெலிவரியில் ஏற்பட்ட சிரமத்துக்கு மன்னிக்கவும்.'),
    ('options', 'The courier can deliver from today up to three days ahead, except Sunday, in the morning, afternoon or evening. '
     'I can also correct the address, or you can ask for a person.',
     'डिलीवरी आज से अगले तीन दिन तक हो सकती है, रविवार को नहीं। समय सुबह, दोपहर या शाम का हो सकता है। मैं पता भी ठीक कर सकता हूँ, या आप किसी व्यक्ति से बात करने के लिए कह सकते हैं।',
     'Delivery aaj se agle teen din tak ho sakti hai, Sunday ko nahi. Time subah, dopahar ya shaam ka ho sakta hai. Main address bhi theek kar sakta hoon, ya aap kisi insaan se baat karne ko keh sakte hain.',
     'இன்று முதல் அடுத்த மூன்று நாட்கள் வரை, ஞாயிறு தவிர, காலை, மதியம் அல்லது மாலையில் டெலிவரி செய்யலாம். முகவரியையும் திருத்தலாம், அல்லது ஒருவரிடம் பேச வேண்டும் என்று கேட்கலாம்.'),
    ('unknown_question', 'I don’t have an answer to that here. The delivery team can help if you ask for a person.',
     'इसका जवाब मेरे पास यहाँ नहीं है। किसी व्यक्ति से बात करने के लिए कहें, तो डिलीवरी टीम मदद कर सकती है।',
     'Iska jawab mere paas yahan nahi hai. Kisi insaan se baat karne ko kahein, toh delivery team madad kar sakti hai.',
     'அதற்கான பதில் என்னிடம் இங்கே இல்லை. ஒருவரிடம் பேச வேண்டும் என்று கேட்டால் டெலிவரி குழு உதவலாம்.'),
    ('away', 'Understood. No delivery has been arranged. The courier can come from today up to three days ahead, except Sunday. '
     'Tell me a day and time when someone will be there, or ask for a person if you will be away longer.',
     'ठीक है। कोई डिलीवरी तय नहीं की गई है। कूरियर आज से अगले तीन दिन तक आ सकता है, रविवार को नहीं। जब कोई घर पर हो, वह दिन और समय बताइए। ज़्यादा दिन बाहर हैं, तो किसी व्यक्ति से बात करने के लिए कहिए।',
     'Theek hai. Koi delivery tay nahi ki gayi hai. Courier aaj se agle teen din tak aa sakta hai, Sunday ko nahi. Jab koi ghar par ho, woh din aur time bataiye. Zyada din bahar hain, toh kisi insaan se baat karne ko kahiye.',
     'சரி. எந்த டெலிவரியும் ஏற்பாடு செய்யப்படவில்லை. கூரியர் இன்று முதல் அடுத்த மூன்று நாட்கள் வரை வரலாம், ஞாயிறு தவிர. யாராவது இருக்கும் நாளையும் நேரத்தையும் சொல்லுங்கள். அதிக நாட்கள் வெளியில் இருந்தால் ஒருவரிடம் பேச வேண்டும் என்று கேளுங்கள்.'),
    ('wrong_party', 'Thank you for telling me. Nothing will be changed on this delivery, and I have asked the delivery team to check it. Reply STOP for no more messages.',
     'बताने के लिए धन्यवाद। इस डिलीवरी में कुछ नहीं बदला जाएगा, और मैंने डिलीवरी टीम को जाँच करने के लिए कहा है। संदेश बंद करने के लिए STOP लिखें।',
     'Batane ke liye dhanyavaad. Is delivery mein kuch change nahi hoga, aur maine delivery team ko check karne ke liye kaha hai. Messages band karne ke liye STOP likhein.',
     'தெரிவித்ததற்கு நன்றி. இந்த டெலிவரியில் எதுவும் மாற்றப்படாது. சரிபார்க்கும்படி டெலிவரி குழுவிடம் கேட்டுள்ளேன். செய்திகளை நிறுத்த STOP என்று பதிலளிக்கவும்.'),
    ('other_parcel', 'I can only help with the parcel in this chat. The delivery team can help with another one.',
     'मैं केवल इसी चैट वाले पार्सल में मदद कर सकता हूँ। दूसरे पार्सल के लिए डिलीवरी टीम मदद कर सकती है।',
     'Main sirf isi chat wale parcel mein madad kar sakta hoon. Doosre parcel ke liye delivery team madad kar sakti hai.',
     'இந்த உரையாடலில் உள்ள பார்சலுக்கு மட்டுமே என்னால் உதவ முடியும். வேறு பார்சலுக்கு டெலிவரி குழு உதவலாம்.'),
    ('condition', 'I can’t promise extra conditions to the courier, so nothing is confirmed yet.',
     'मैं कूरियर की ओर से कोई अतिरिक्त शर्त पक्की नहीं कर सकता, इसलिए अभी कुछ भी तय नहीं हुआ है।',
     'Main courier ki taraf se koi extra shart pakki nahi kar sakta, isliye abhi kuch confirm nahi hua hai.',
     'கூரியர் சார்பாகக் கூடுதல் நிபந்தனைகளை என்னால் உறுதியளிக்க முடியாது. எனவே இன்னும் எதுவும் உறுதியாகவில்லை.'),
    ('ask_time', 'Which time suits you on {date}: morning, afternoon or evening?', '{date} को कौन-सा समय ठीक रहेगा: सुबह, दोपहर या शाम?',
     '{date} ko kaunsa time theek rahega: subah, dopahar ya shaam?', '{date} அன்று எந்த நேரம் வசதி: காலை, மதியம் அல்லது மாலை?'),
    ('slot_only', 'The courier takes a morning, afternoon or evening slot, not an exact time. ',
     'कूरियर ठीक समय नहीं, केवल सुबह, दोपहर या शाम का समय लेता है। ', 'Courier exact time nahi, sirf subah, dopahar ya shaam ka slot leta hai. ',
     'கூரியர் துல்லியமான நேரத்தை ஏற்காது, காலை, மதியம் அல்லது மாலை நேரத்தை மட்டுமே ஏற்கும். '),
    ('slot_passed', 'That time today has already passed. Which later time or day suits you?', 'आज का वह समय निकल चुका है। बाद का कौन-सा समय या दिन ठीक रहेगा?',
     'Aaj ka woh time nikal chuka hai. Baad ka kaunsa time ya din theek rahega?', 'இன்றைய அந்த நேரம் ஏற்கெனவே கடந்துவிட்டது. பிறகு எந்த நேரம் அல்லது நாள் வசதி?'),
    ('address_same', 'That is the address the courier already has, so there is nothing to change yet. If part of it is wrong, send me the correct part.',
     'कूरियर के पास यही पता पहले से है, इसलिए अभी कुछ बदलना नहीं है। अगर इसमें कुछ गलत है, तो सही जानकारी भेजिए।',
     'Courier ke paas yahi address pehle se hai, isliye abhi kuch badalna nahi hai. Agar isme kuch galat hai, toh sahi detail bhejein.',
     'கூரியரிடம் ஏற்கெனவே இதே முகவரி உள்ளது, எனவே இப்போது மாற்ற எதுவும் இல்லை. அதில் ஏதாவது தவறாக இருந்தால் சரியானதை அனுப்புங்கள்.'),
    ('address_not_saved', 'The address change was not confirmed, so the courier still has the old address. ',
     'पते के बदलाव की पुष्टि नहीं हुई, इसलिए कूरियर के पास अब भी पुराना पता है। ', 'Address change confirm nahi hua, isliye courier ke paas abhi bhi purana address hai. ',
     'முகவரி மாற்றம் உறுதிசெய்யப்படவில்லை, எனவே கூரியரிடம் இன்னும் பழைய முகவரியே உள்ளது. '),
    ('address_first', 'Let us settle the address first. No delivery time has been arranged. ', 'पहले पता ठीक कर लेते हैं। डिलीवरी का समय अभी तय नहीं हुआ है। ',
     'Pehle address theek kar lete hain. Delivery ka time abhi tay nahi hua hai. ', 'முதலில் முகவரியைச் சரிசெய்வோம். டெலிவரி நேரம் இன்னும் ஏற்பாடு செய்யப்படவில்லை. '),
    ('change_after_done', 'Your earlier change is already with the courier, so I have not made this new one. I have asked the delivery team to look at it.',
     'आपका पिछला बदलाव कूरियर के पास पहुँच चुका है, इसलिए मैंने यह नया बदलाव नहीं किया है। मैंने डिलीवरी टीम को इसे देखने के लिए कहा है।',
     'Aapka pichhla change courier ke paas pahunch chuka hai, isliye maine yeh naya change nahi kiya hai. Maine delivery team ko ise dekhne ke liye kaha hai.',
     'உங்கள் முந்தைய மாற்றம் ஏற்கெனவே கூரியரிடம் உள்ளது, எனவே இந்தப் புதிய மாற்றத்தைச் செய்யவில்லை. இதைப் பார்க்கும்படி டெலிவரி குழுவிடம் கேட்டுள்ளேன்.'),
    ('change_while_checking', 'I am still checking your earlier request with the courier, so I have not made this new one. I have asked the delivery team to look at it.',
     'आपके पिछले अनुरोध की कूरियर से जाँच अभी चल रही है, इसलिए मैंने यह नया बदलाव नहीं किया है। मैंने डिलीवरी टीम को इसे देखने के लिए कहा है।',
     'Aapki pichhli request ki courier se jaanch abhi chal rahi hai, isliye maine yeh naya change nahi kiya hai. Maine delivery team ko ise dekhne ke liye kaha hai.',
     'உங்கள் முந்தைய கோரிக்கையைக் கூரியரிடம் இன்னும் சரிபார்த்து வருகிறேன், எனவே இந்தப் புதிய மாற்றத்தைச் செய்யவில்லை. இதைப் பார்க்கும்படி டெலிவரி குழுவிடம் கேட்டுள்ளேன்.'),
    ('nothing_more', 'Your earlier request is recorded, and nothing else has been changed.', 'आपका पिछला अनुरोध दर्ज है, और इसके अलावा कुछ नहीं बदला गया है।',
     'Aapki pichhli request darj hai, aur iske alawa kuch change nahi hua hai.', 'உங்கள் முந்தைய கோரிக்கை பதிவாகியுள்ளது, வேறு எதுவும் மாற்றப்படவில்லை.'),
    ('stuck', 'I am having trouble understanding, so I have asked the delivery team to help. Nothing has been changed. You can still tell me a day and time, or the correct address.',
     'मैं ठीक से समझ नहीं पा रहा हूँ, इसलिए मैंने डिलीवरी टीम से मदद माँगी है। कुछ भी बदला नहीं गया है। आप अब भी दिन और समय या सही पता बता सकते हैं।',
     'Main theek se samajh nahi pa raha hoon, isliye maine delivery team se madad maangi hai. Kuch bhi change nahi hua. Aap abhi bhi din aur time ya sahi address bata sakte hain.',
     'எனக்குச் சரியாகப் புரியவில்லை, எனவே டெலிவரி குழுவின் உதவியைக் கேட்டுள்ளேன். எதுவும் மாற்றப்படவில்லை. நாளையும் நேரத்தையும் அல்லது சரியான முகவரியை இப்போதும் சொல்லலாம்.'),
):
    OUTCOMES[_kind] = {'en': _english, 'hi': _hindi, 'hinglish': _hinglish, 'ta': _tamil}

REASONS = {
    'CUSTOMER_NOT_REACHABLE': ('The courier’s record says you could not be reached.', 'कूरियर के रिकॉर्ड के अनुसार आपसे संपर्क नहीं हो सका था।',
                               'Courier ke record ke hisaab se aapse contact nahi ho paaya tha.', 'உங்களைத் தொடர்புகொள்ள முடியவில்லை என்று கூரியர் பதிவு செய்துள்ளது.'),
    'ADDRESS_ISSUE': ('The courier’s record says the address could not be found.', 'कूरियर के रिकॉर्ड के अनुसार पता नहीं मिला था।',
                      'Courier ke record ke hisaab se address nahi mila tha.', 'முகவரியைக் கண்டுபிடிக்க முடியவில்லை என்று கூரியர் பதிவு செய்துள்ளது.'),
    'FUTURE_DELIVERY_REQUESTED': ('The courier’s record says a later delivery was requested.', 'कूरियर के रिकॉर्ड के अनुसार बाद में डिलीवरी माँगी गई थी।',
                                  'Courier ke record ke hisaab se baad mein delivery maangi gayi thi.', 'பிறகு டெலிவரி செய்யக் கேட்கப்பட்டதாகக் கூரியர் பதிவு செய்துள்ளது.'),
    'CUSTOMER_REFUSED': ('The courier’s record says the parcel was refused.', 'कूरियर के रिकॉर्ड के अनुसार पार्सल लेने से मना किया गया था।',
                         'Courier ke record ke hisaab se parcel lene se mana kiya gaya tha.', 'பார்சல் பெற மறுக்கப்பட்டதாகக் கூரியர் பதிவு செய்துள்ளது.'),
    'COD_NOT_READY': ('The courier’s record says the cash payment could not be collected.', 'कूरियर के रिकॉर्ड के अनुसार नकद भुगतान नहीं हो सका था।',
                      'Courier ke record ke hisaab se cash payment nahi ho paaya tha.', 'பணம் பெற முடியவில்லை என்று கூரியர் பதிவு செய்துள்ளது.'),
}


def answer(kind: str, language: str, *, reason: str, today) -> str:
    """Answer a question from the courier's record or the calendar."""
    if kind == 'reason':
        words = REASONS.get(reason)
        return words[('en', 'hi', 'hinglish', 'ta').index(language)] if words else outcome('unknown_question', language)
    return outcome(kind, language).format(weekday=WEEKDAY_NAMES[language][today.weekday()], date=today.isoformat())
