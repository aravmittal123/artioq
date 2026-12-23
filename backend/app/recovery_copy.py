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


def opening(reason: str) -> str:
    return OPENINGS.get(reason, OPENINGS['CUSTOMER_NOT_REACHABLE'])
