"""Read address corrections written as ordinary sentences. The customer confirms the result before any write."""
import re

from app.recovery_language import words_of

CITIES = {
    'Delhi': ('new delhi', 'delhi', 'दिल्ली', 'டெல்லி'), 'Mumbai': ('mumbai', 'bombay', 'मुंबई', 'மும்பை'),
    'Bengaluru': ('bengaluru', 'bangalore', 'बेंगलुरु', 'பெங்களூரு'), 'Chennai': ('chennai', 'चेन्नई', 'சென்னை'),
    'Hyderabad': ('hyderabad', 'हैदराबाद', 'ஹைதராபாத்'), 'Pune': ('pune', 'पुणे', 'புனே'),
    'Kolkata': ('kolkata', 'कोलकाता', 'கொல்கத்தா'), 'Ahmedabad': ('ahmedabad', 'अहमदाबाद'),
    'Jaipur': ('jaipur', 'जयपुर', 'ஜெய்ப்பூர்'), 'Lucknow': ('lucknow', 'लखनऊ', 'லக்னோ'), 'Patna': ('patna', 'पटना', 'பாட்னா'),
    'Coimbatore': ('coimbatore', 'कोयंबटूर', 'கோயம்புத்தூர்', 'கோவை'), 'Madurai': ('madurai', 'மதுரை'),
    'Noida': ('noida', 'नोएडा'), 'Gurugram': ('gurugram', 'gurgaon', 'गुरुग्राम'), 'Kanpur': ('kanpur', 'कानपुर'),
    'Indore': ('indore', 'इंदौर'), 'Bhopal': ('bhopal', 'भोपाल'), 'Nagpur': ('nagpur', 'नागपुर'),
    'Varanasi': ('varanasi', 'वाराणसी'), 'Agra': ('agra', 'आगरा'), 'Chandigarh': ('chandigarh', 'चंडीगढ़'),
    'Kochi': ('kochi', 'cochin'), 'Surat': ('surat', 'सूरत'), 'Ranchi': ('ranchi', 'रांची'),
}
_CITY = {name: canonical for canonical, names in CITIES.items() for name in names}
_PIN_LABEL = (r'(?:(?:the |my |correct |right |new |sahi |सही )*(?:pin ?code|pin|पिन ?कोड|पिनकोड|பின் ?கோடு|அஞ்சல் குறியீடு)'
              r'(?: (?:number|no\.?))?(?: (?:is|should be|hai|है))?\s*[:\-]?\s*)?')
_PIN = re.compile(r'[,;.\-]?\s*' + _PIN_LABEL + r'(?<!\d)(?P<pin>\d{6})(?!\d)(?: (?:hai|है|தான்))?', re.I)
_LANDMARK = re.compile(
    r'(?:^|[,;.]\s*|\s)(?:(?:and )?(?:the |my |a |nearest |new )?landmark(?: (?:is|should be|hai))?\s*[:\-]?\s*(?:near |opposite )?'
    r'|near(?:by)?(?: to)? (?:the )?|close to (?:the )?|next to (?:the )?|beside (?:the )?|behind (?:the )?|opp(?:osite|\.)?(?: to)? (?:the )?'
    r'|निशानी\s*[:\-]?\s*|लैंडमार्क(?: है)?\s*[:\-]?\s*|அடையாளம்\s*[:\-]?\s*)(?P<value>[^,;.]+)', re.I)
_LANDMARK_AFTER = re.compile(
    r'(?:^|[,;.]\s*)(?P<value>[^,;.]+?)\s+(?:ke (?:paas|pass|samne|saamne|peeche|bagal mein)|के (?:पास|सामने|पीछे|बगल में)|அருகில்|பக்கத்தில்|எதிரில்)', re.I)
_ADDRESS_WORD = r'(?:address|addres|adress|house (?:number|no\.?)|flat (?:number|no\.?)|pata|पता|முகவரி|விலாசம்)'
_LEAD = re.compile(
    r'^(?:(?:hi|hello|hey|sorry|oh|please|pls|actually|yes|no|haan|ji|namaste|नमस्ते|வணக்கம்)\b[,.!]*\s*'
    r'|(?:the |my |our |your |this |mera |meri |mere |ghar ka |मेरा |घर का |எனது |என் )*(?:new |correct |right |full |complete |updated |sahi |naya |poora |सही |नया |पूरा |சரியான |புதிய |முழு )*'
    + _ADDRESS_WORD + r'(?:\s+(?:is|was|are|hai|tha|है|था))?(?:\s+(?:wrong|incorrect|missing|incomplete|not correct|not right|galat|galat hai|adhura|गलत है|ग़लत है|अधूरा है|தவறு|தவறாக உள்ளது))?'
    r'(?:\s+(?:hai|tha|है))?\s*[:,.;!\-–]*\s*'
    r'|(?:and |so )?(?:please |kindly )?(?:can you |could you )?(?:change|update|correct|deliver|send|bring|modify)\s*(?:it|this|(?:the |my )?(?:address|parcel|order|delivery))?\s*(?:to|at|as|with)\s*[:\-]?\s*'
    r'|(?:and |so )?(?:it|this|that|here|yeh|ye|यह|இது)(?:\'s| is| should be| must be| hai| है)\s*[:\-]?\s*'
    r'|(?:should be|sahi wala|i live (?:at|in)|i stay (?:at|in)|i have moved to|i(?: a|\')m (?:at|in))\s*[:\-]?\s*)', re.I)
_TRAIL = re.compile(r'[\s,.;:\-–]*(?:please|thanks|thank you|hai|है|par|पर|pe|and|or|update it|bhej do|bhejo|deliver there)?[\s,.;:!।\-–]*$', re.I)
_NOT_ADDRESS = re.compile(r'\b(?:deliver|delivery|come|call|time|want|need|when|why|what|how|parcel|order|cash|pay|chahiye|kab|kyun|tomorrow|today)\b', re.I)
_PIN_WORDS = frozenset("""sorry oh ok it is it's its the my correct right actual actually new pin pincode code no number should be was
wrong not please change update to instead of yes sir madam and so galat hai sahi mera ka toh ji haan tha oops mistake by typo
यह है सही पिन कोड पिनकोड माफ़ माफ कीजिए गलत मेरा का नहीं மன்னிக்கவும் பின் கோடு பின்கோடு சரியான தான் அஞ்சல் குறியீடு என் தவறு i meant
correction""".split())


# "Near" adds nothing to a landmark, but these words tell the rider which side to look on.
_PLACE_BEFORE = re.compile(r'\b(opposite|opp|behind|beside|next to)\b', re.I)
_PLACE_AFTER = re.compile(r'(?:samne|saamne|peeche|bagal mein|सामने|पीछे|बगल में|எதிரில்)$', re.I)


def _landmark(match, pattern):
    value = _clean(match['value'])
    if not value:
        return None
    if pattern is _LANDMARK_AFTER:
        found = _PLACE_AFTER.search(match[0])
        return match[0][match.start('value') - match.start():].strip() if found else value
    found = _PLACE_BEFORE.search(match[0][:match.start('value') - match.start()])
    if not found:
        return value
    word = found[1].lower()
    return f"{'opposite' if word == 'opp' else word} {value}"


def _clean(value):
    value = value.strip(' ,.;:-–।')
    previous = None
    while value != previous:
        previous, value = value, _LEAD.sub('', value).strip(' ,.;:-–।')
    return _TRAIL.sub('', value).strip(' ,.;:-–।')


def corrected_pin(message):
    """Return the PIN when the message only gives a PIN code, possibly naming the wrong one first."""
    pins = re.findall(r'(?<!\d)\d{6}(?!\d)', message)
    rest = [word for word in words_of(message).split() if not re.fullmatch(r'\d{6}', word)]
    if not pins or len(set(pins)) > 2 or any(word not in _PIN_WORDS for word in rest):
        return None
    if len(set(pins)) == 2:
        swapped = re.search(r'(\d{6})[, ]+(?:and )?not (\d{6})', message)
        if swapped:
            return swapped[1]
        changed = re.search(r'(?:not|from|instead of|wrong) .*?(\d{6}).*?(\d{6})', message)
        return changed[2] if changed and 'instead of' not in message else None
    return pins[0]


def sentence_edits(message):
    """Return only the address fields the customer gave. An empty result means Artioq must ask."""
    return read_sentence(message)[0]


def read_sentence(message):
    """Return the address fields and any words that fit none of them."""
    if pin := corrected_pin(message):
        return {'pincode': pin}, ''
    edits, rest = {}, ' ' + message.strip() + ' '
    pins = set(re.findall(r'(?<!\d)\d{6}(?!\d)', rest))
    if len(pins) > 1:
        return {}, rest.strip()
    if pins and (match := _PIN.search(rest)):
        edits['pincode'] = match['pin']
        rest = rest[:match.start()] + ' , ' + rest[match.end():]
    for pattern in (_LANDMARK, _LANDMARK_AFTER):
        if match := pattern.search(rest):
            if value := _landmark(match, pattern):
                edits['landmark'] = value
            rest = rest[:match.start()] + ' , ' + rest[match.end():]
            break
    segments = [segment for part in rest.split(',') if (segment := part.strip(' .;:-–।'))]
    kept = []
    for position, segment in enumerate(segments):
        name = re.sub(r'^(?:city(?: is)?|शहर|நகரம்)\s*[:\-]?\s*', '', segment, flags=re.I).strip()
        if 'city' not in edits and name.casefold() in _CITY:
            edits['city'] = _CITY[name.casefold()] if name.isascii() else name
            continue
        tail = re.search(r'^(?P<street>.*\d.*?)\s+(?P<city>[^\W\d]+)$', segment)
        if position == len(segments) - 1 and 'city' not in edits and tail and tail['city'].casefold() in _CITY:
            edits['city'] = _CITY[tail['city'].casefold()] if tail['city'].isascii() else tail['city']
            segment = tail['street']
        kept.append(segment)
    sentences = re.split(r'(?<=[.!?।])\s+', ', '.join(kept))
    while len(sentences) > 1 and len(sentences[0].split()) > 2 and not any(char.isdecimal() for char in sentences[0]):
        sentences.pop(0)  # Explanations before the address, such as "The label is wrong."
    line = _clean(' '.join(sentences))
    if line and any(char.isdecimal() for char in line) and not _NOT_ADDRESS.search(line):
        edits['line1'] = line
    elif line:
        return edits if edits.keys() & {'pincode', 'landmark'} else {}, line
    return edits, ''
