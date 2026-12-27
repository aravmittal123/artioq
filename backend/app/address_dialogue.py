"""Build a delivery address over several messages.

A draft keeps what the customer said apart from what the courier had on file. The old address may fill a gap only when the
customer is correcting part of it. After a move, or after a part was called wrong, Artioq asks instead.
"""
import re
import unicodedata
from dataclasses import dataclass, field

from app.recovery_address import _CITY
from app.recovery_language import has_time_reference

FIELDS = ('line1', 'landmark', 'city', 'pincode')
REQUIRED = ('line1', 'city', 'pincode')
PIN = re.compile(r'[1-9]\d{5}')


def _norm(value):
    return unicodedata.normalize('NFKC', value).casefold()


def _words(*groups):
    return frozenset(_norm(' '.join(groups)).split())


def _regex(pattern):
    return re.compile(unicodedata.normalize('NFKC', pattern), re.I)


ADDRESS_NOUN = _words('address addres adress addr pata mugavari एड्रेस अड्रेस அட்ரஸ் அட்ரஸை पता पते முகவரி முகவரியை முகவரிக்கு விலாசம்')
HOME_NOUN = _words('house home flat ghar makaan makan room घर मकान फ्लैट வீடு வீட்டை')
DWELLING = _words('home ghar घर வீடு')
NEW = _words('new naya naye nayi nai नया नये नए नई புதிய புது pudhu puthiya updated correct sahi right सही சரியான full poora पूरा முழு')
FIELD_NOUN = {word: name for name, words in {
    'city': 'city town shehar shahar शहर नगर நகரம் நகரத்தை ஊர் oor',
    'pincode': 'pin pincode zip postcode पिन पिनकोड பின் பின்கோடு அஞ்சல்',
    'landmark': 'landmark निशानी लैंडमार्क அடையாளம்',
    'line1': 'street gali सड़क गली தெரு',
}.items() for word in _words(words)}
PIN_NOUN = _words('digit अंक எண் postal pin pincode zip postcode code number no पिन पिनकोड कोड नंबर பின் பின்கோடு கோடு அஞ்சல் குறியீடு')
CITY_WORD = _words('city town सिटी शहर சிட்டி நகரம்')
CITY_NAMED = _words('bank mall hospital centre center light plaza market tower school bus walk square')  # "City Bank" is not a city.
REGION_WORD = _words('district dist zila jila zilla tehsil taluka taluk state जिला ज़िला तहसील तालुका राज्य மாவட்டம் வட்டம் மாநிலம்')
STREET = _words("""court residences road rd street st lane marg nagar colony sector block phase gali galli mohalla muhalla society apartment
apartments apt tower towers villa vihar enclave layout cross floor flat house plot bazaar bazar market puram chawl residency heights
building lines complex village gaon chowk shop ward quarter quarters highway bypass salai theru avenue extension estate wing
रोड सड़क मार्ग गली नगर कॉलोनी कालोनी मोहल्ला मुहल्ला सेक्टर ब्लॉक सोसाइटी सोसायटी अपार्टमेंट अपार्टमेंट्स टावर विला विहार मंजिल मंज़िल
फ्लैट फ़्लैट मकान प्लॉट बाजार बाज़ार चौक गांव गाँव दुकान वार्ड हाईवे लेन स्ट्रीट பில்டிங் சாலை ரோடு தெரு தெருவில் நகர் காலனி வீதி பிளாட்
அபார்ட்மெண்ட் அபார்ட்மென்ட் மாடி மனை கிராமம் கடை வார்டு லேன் ஸ்ட்ரீட் செக்டர்""")
STATES = tuple(sorted((_norm(name) for name in """andhra pradesh|arunachal pradesh|assam|bihar|chhattisgarh|goa|gujarat|haryana
himachal pradesh|jharkhand|karnataka|kerala|madhya pradesh|maharashtra|manipur|meghalaya|mizoram|nagaland|odisha|orissa|punjab|rajasthan
sikkim|tamil nadu|tamilnadu|telangana|tripura|uttar pradesh|uttarakhand|west bengal|jammu and kashmir|jammu & kashmir|ladakh|puducherry
आंध्र प्रदेश|अरुणाचल प्रदेश|असम|बिहार|छत्तीसगढ़|गोवा|गुजरात|हरियाणा|हिमाचल प्रदेश|झारखंड|कर्नाटक|केरल|मध्य प्रदेश|महाराष्ट्र|मणिपुर|मेघालय
मिजोरम|नागालैंड|ओडिशा|उड़ीसा|पंजाब|राजस्थान|सिक्किम|तमिलनाडु|तमिल नाडु|तेलंगाना|त्रिपुरा|उत्तर प्रदेश|उत्तराखंड|पश्चिम बंगाल|जम्मू और कश्मीर|लद्दाख
ஆந்திரப் பிரதேசம்|ஆந்திரா|அசாம்|பீகார்|சத்தீஸ்கர்|கோவா|குஜராத்|ஹரியானா|இமாச்சலப் பிரதேசம்|ஜார்கண்ட்|கர்நாடகா|கேரளா|மத்தியப் பிரதேசம்
மகாராஷ்டிரா|ஒடிசா|பஞ்சாப்|ராஜஸ்தான்|சிக்கிம்|தமிழ்நாடு|தமிழ் நாடு|தெலங்கானா|திரிபுரா|உத்தரப் பிரதேசம்|உத்தரகண்ட்|மேற்கு வங்காளம்|புதுச்சேரி""".replace('\n', '|').split('|')),
    key=len, reverse=True))

NOT = _words("not isn't isnt")
WRONG = _words('मत mat வேண்டாம் வேணாம் नहीं नही nahi nahin nhi illa illai இல்லை அல்ல இல்ல wrong incorrect galat गलत ग़लत தவறு தவறானது')
BARE_NO = _words('no nope nah नहीं नही ना nahi nahin nhi இல்லை illa illai')
RIGHT = _words('correct right sahi theek ok okay सही ठीक சரி சரியாக சரியானது')
LEAD = _words("""ஒரு ek एक its place idea its that's thats there's well hmm um just note likho likhiye likhna likhen bhaiya bhai arre अरे भैया लिखो लिखिए लिखें it is it's its the my our your this that then use using these days nowadays currently in at to into from please pls ok okay yes haan han haanji ji actually sorry oh so and
aur also mera meri mere hamara main mai hum log mujhe yeh ye hai ab abhi aajkal now i am i'm we have live stay of se sir madam
आजकल मेरा मेरी मेरे हमारा हमारे मैं हम लोग मुझे यह ये वह है अब जी हाँ हां और से माफ़ कीजिए कृपया तो भाई என் எனது எங்கள் நான் இது அது ஆம் ஆமா ஆமாம் இப்போது மற்றும் மன்னிக்கவும்
நாங்கள் நாம் எங்க enoda ennoda ippo naan naanga idhu""")
TRAIL = _words("""hoga hogi honge होगा होगी होंगे liya lia li liye लिया लिये ली hai hain hoon hu ka ki ke mein me main par pe ko please ji thanks only now tha is and aur se rehta rehti rehte raha rahi rahe wala
है हैं हूँ हूं का की के में पर को जी था और से रहता रहती रहते ஆகும் தான் உள்ளது இருக்கிறது irukku dhan thaan sir madam bhai भाई""")
CHATTER = _words("""confirm confirmed confirmation i we you he she they why what how when who where which maybe later will would can could should do don't dont did does change
update deliver delivery delivered come coming call called want need wait check checking tell told said say already again parcel order package cash
pay money thing nothing something everything anything same old purana purane wrong know think sure thanks thank hello hi hey great good fine
moved shifted changed last week weeks month months year ago yesterday recently living pichhle pichle hafte mahine message bhai bola bataya batao bolo kaha kab kyun kyon kya kaise kaun karo kar karna kiya chahiye pehle phir abhi baad wahi yahi sab kuch
whatever anywhere jaldi please likh likhna bhejna aana jana dekho suno
aap tum mujhe maine galat time kal aaj driver agent team person
पिछले हफ्ते हफ़्ते महीने साल बदला मैंने बताया बताओ बोला कहा क्यों क्या कैसे कब कौन करो कर करना करें किया चाहिए पहले फिर अभी बाद वही यही सब कुछ आप तुम गलत पुराना पुराने कल आज पार्सल
डिलीवरी भेजो भेज दो दीजिए समय बदल बदलो பார்சல் டெலிவரி ஏன் என்ன எப்போது எப்படி யார் வேண்டும் வேண்டாம் சொன்னேன் பழைய நீங்கள் மாற்ற மாற்றுங்கள்
கடந்த வாரம் மாதம் அனுப்புங்கள் நன்றி எல்லாம் நாளை இன்று""")
QUESTION = _words('where what why when who how used i you we they कहाँ कहां क्यों क्या कब कौन kahan kyun kya எங்கே ஏன் என்ன')
IN, FROM = _words('mein me में'), _words('se से from')
# Tamil "from Mumbai" and "to Mumbai" are one word, so the bare name cannot be read out safely.
TAMIL_CASE = re.compile(r'(?:லிருந்து|இருந்து|க்கு|ிலே)$')

BEFORE = _regex(r'(?<!\S)(?P<word>(?:and )?(?:near ?by|near|close to|next to|beside|behind|in front of|opposite(?: to)?|opp|adjacent to|above|below'
                r'|landmark(?: is)?|(?:निशानी|लैंडमार्क)(?: है)?|அடையாளம்))(?: the)?(?!\S)')
AFTER = _regex(r'(?<!\S)(?P<word>(?:ke|ki) (?:paas|pass|pas|samne|saamne|peeche|piche|pichhe|bagal (?:mein|me|main)|nazdeek|najdeek|najdik|kareeb|upar|neeche)'
               r'|(?:के|की) (?:पास|सामने|पीछे|(?:बगल|बग़ल) में|नज़दीक|नजदीक|करीब|क़रीब|ऊपर|नीचे)'
               r'|அருகில்|அருகே|பக்கத்தில்|எதிரில்|எதிரே|பின்னால்|பின்புறம்|முன்னால்|அடுத்து|arugil|pakkathil|ethiril|edhiril|pinnadi)(?!\S)')
PLAIN_NEAR = _regex(r'^(?:and )?(?:near ?by|near|close to|landmark.*|निशानी.*|लैंडमार्क.*|அடையாளம்|(?:ke|ki) (?:paas|pass|pas|nazdeek|najdeek|najdik|kareeb)'
                    r'|(?:के|की) (?:पास|नज़दीक|नजदीक|करीब|क़रीब)|அருகில்|அருகே|பக்கத்தில்|arugil|pakkathil)$')

_NEW = r'(?:new|naya|naye|nayi|नया|नये|नए|नई|புதிய|புது|pudhu|puthiya)'
_ADDRESS = r'(?:address|addres|adress|addr|pata|mugavari|एड्रेस|अड्रेस|அட்ரஸ்\S*|पता|पते|முகவரி\S*|விலாசம்)'
_HOUSE = r'(?:house|home|flat|apartment|place|residence|city|ghar|makaan|makan|room|kamra|घर|मकान|फ्लैट|फ़्लैट|शहर|कमरा|வீடு|வீட்டை|ஊர்|veedu)'
# Words that may stand between "address" and "has changed" without altering the meaning.
_FILL = (r'(?: (?:hi|bhi|to|toh|ab|abhi|now|has|have|is|been|just|also|already|recently|completely|totally|entirely|fully|poora|pura|puri|poori|poore|tarah|se|ekdum|bilkul'
         r'|मेरा|ही|भी|तो|अब|पूरा|पूरी|पूरे|तरह|से|एकदम|बिल्कुल|முழுவதும்|முழுமையாக|முழுசா|இப்போது|இப்ப|motthama|full|fulla))*')
_DONE = (r'(?:(?:badal|change|chenj|बदल|चेंज) (?:ho |हो |kar |कर )?(?:gaya|gayi|gya|gyi|chuka|chuki|liya|diya|गया|गयी|गई|चुका|चुकी|लिया|दिया)|changed|badla(?: hua)?|बदला(?: हुआ)?'
         r'|மாறிவிட்டது|மாறி விட்டது|மாறிடுச்சு|மாறிடுச்சி|மாறியது|மாறிப்போச்சு|மாறி போச்சு|மாற்றிவிட்டேன்|maari\S*|mari ?\S*)')
_DIFFERENT = r"(?:completely|totally|entirely|whole|very)? ?(?:new|different|naya|nayi|alag|नया|अलग|புதியது|புதுசு|வேறு)"
MOVED = tuple(_regex(r'(?<!\S)(?:' + pattern + r')(?!\S)') for pattern in (
    r"(?:(?:i|we|i've|we've|i have|we have|have|has)(?: (?:just|recently|already|now))? )(?:moved|shifted|relocated)(?: (?:out|house|home|houses))?(?: (?:to|into|in))?",
    _ADDRESS + _FILL + ' ' + _DONE + r'(?: (?:hai|hain|है|हैं))?',
    _ADDRESS + _FILL + ' ' + _DIFFERENT + r'(?: (?:hai|है|ho gaya hai|now))?(?=$)',
    r'(?:not|no longer|nahi|nahin|नहीं) (?:my|mine|mera|मेरा) ' + _ADDRESS + r'(?: (?:any ?more|now))?',
    _ADDRESS + r' (?:is )?(?:no longer|not) mine(?: (?:any ?more|now))?', _ADDRESS + r' (?:ab |अब )?(?:mera |मेरा )(?:nahi|nahin|नहीं)(?: (?:hai|raha|है|रहा))?',
    r"(?:completely|totally|entirely) (?:different|new) (?:address|place|house|location)(?: now)?",
    r"(?:living|staying|live|stay|rehte|rehta|rehti|rehne lage|रहते|रहता|रहती|रहने लगे)(?: (?:hain|hoon|हैं|हूँ))? (?:somewhere else|elsewhere|at a (?:new|different) place)(?: now)?",
    r'(?:doosri|dusri|nayi|kisi aur|दूसरी|नई|किसी और) (?:jagah|जगह)(?: (?:pe|par|mein|पर|में))? (?:rehta|rehti|rehte|rehne|aa gaya|aa gaye|chala gaya|रहता|रहती|रहते|रहने|आ गया|आ गए|चला गया)(?: \S+){0,2}',
    r'(?:kahin|kahi|kahin pe|कहीं|कही) (?:aur|और)(?: (?:pe|par|mein|पर|में))? (?:rehta|rehti|rehte|rehne|shift|chala|chale|रहता|रहती|रहते|रहने|शिफ्ट|चला|चले)(?: \S+){0,2}',
    r'(?:வேறு|புதிய) (?:இடத்துக்கு|இடத்திற்கு|வீட்டுக்கு|வீட்டிற்கு) (?:மாறி\S*|வந்து\S*|போய்\S*)',
    r"(?:recently|just|already) (?:moved|shifted|relocated)(?: (?:to|into))?",
    r"(?:changed|have changed|have switched|switched) (?:my |our )?(?:houses|homes|" + _HOUSE + ')',
    r"(?:not|no longer) (?:at|in) (?:that|this|the old) (?:address|house|place)(?: any ?more| now)?", r"(?:live|living|stay|staying) (?:at|in) (?:a |my |our )?new (?:address|place|house|home|flat)(?: now)?",
    r"(?:naye|नए|नये) (?:address|pate|ghar|पते|घर|एड्रेस) (?:par|pe|mein|पर|में|पे)(?: (?:rehta|rehti|rehte|रहता|रहती|रहते))(?: (?:hoon|hu|hain|हूँ|हूं|हैं))?",
    r"(?:us|उस|is|इस|purane|पुराने) (?:address|pate|ghar|पते|घर) (?:se|से) (?:nikal|ja|निकल|जा) (?:gaye|chuke|गए|गये|चुके)(?: (?:hain|हैं))?",
    r"(?:you have|aapke paas|आपके पास|உங்களிடம்|உங்ககிட்ட) (?:my |the |mera |मेरा |என் )?(?:old|purana|puraana|पुराना|பழைய) (?:flat|house|" + _ADDRESS + r')(?: (?:hai|है|இருக்கு|உள்ளது|இருக்கிறது))?',
    r'(?:வீடு |வீட்டை )?(?:மாறினோம்|மாறினேன்|மாத்திட்டோம்|மாத்திட்டேன்|மாறியாச்சு)',
    r'(?:வேறு|புதிய) (?:முகவரியில்|வீட்டில்|இடத்தில்) (?:இருக்கிறேன்|இருக்கிறோம்|வசிக்கிறேன்|வசிக்கிறோம்)',
    r'(?:அந்த |பழைய )?வீட்டிலிருந்து (?:கிளம்பி\S*|மாறி\S*|வெளியேறி\S*)',
    r'(?:my |our )?(?:' + _HOUSE + '|' + _ADDRESS + r') (?:has |have )changed',
    r"(?:i |we )?(?:(?:don't|do not|dont) live (?:there|here)(?: any ?more| now)?|no longer (?:live|living|stay|staying)(?: (?:there|here|at|in))?)",
    r'(?:shift|move|relocate) (?:ho (?:gaya|gayi|gaye|gya|chuka|chuki|chuke)|kar (?:liya|chuka|chuki|gaya))(?: (?:hoon|hu|hun|hai|hain))?',
    r'(?:शिफ्ट|शिफ़्ट|मूव) (?:हो|कर) (?:गया|गयी|गई|गए|गये|चुका|चुकी|चुके|लिया)(?: (?:हूँ|हूं|है|हैं))?',
    _HOUSE + r' (?:badal|change|chhod|chod) (?:liya|diya|gaya|gya|chuka|chuki|kar liya|kiya)(?: (?:hai|hoon|hu))?',
    _HOUSE + r' (?:बदल|छोड़|चेंज) (?:लिया|दिया|गया|चुका|चुकी|कर लिया)(?: (?:है|हूँ|हूं))?',
    r'(?:is|iss|us|purane|इस|उस|पुराने) (?:pate|address|ghar|पते|घर)(?: (?:par|pe|mein|me|पर|में))? (?:ab |अब )?(?:nahi|nahin|nhi|नहीं) '
    r'(?:rehta|rehti|rehte|रहता|रहती|रहते)(?: (?:hoon|hu|hain|हूँ|हूं|हैं))?',
    r'(?:ab |अब )?(?:wahan|wahaan|vahan|udhar|yahan|वहाँ|वहां|यहाँ|यहां) (?:nahi|nahin|nhi|नहीं) (?:rehta|rehti|rehte|रहता|रहती|रहते)(?: (?:hoon|hu|hain|हूँ|हूं|हैं))?',
    r'(?:' + _HOUSE + r' )?(?:மாறிவிட்டேன்|மாறிவிட்டோம்|மாறிட்டேன்|மாறிட்டோம்|மாற்றிவிட்டேன்|மாற்றிவிட்டோம்|மாறியுள்ளேன்|மாறி விட்டேன்|மாறி விட்டோம்'
    r'|குடிபெயர்ந்துவிட்டேன்|குடிபெயர்ந்தேன்|maaritten|maarittom|maari vitten|shift aagitten|shift pannitten|ஷிஃப்ட் ஆகிவிட்டேன்)',
))
NEW_ADDRESS = _regex(r'(?<!\S)' + _NEW + r' (?:(?:delivery |postal |home |ghar ka |घर का )?' + _ADDRESS + '|' + _HOUSE + r')(?!\S)')
OLD_ADDRESS = _regex(r'(?<!\S)(?:old|purana|purane|पुराना|पुराने|பழைய|pazhaya) (?:delivery |home )?' + _ADDRESS + r'(?!\S)')
ALL_WRONG = _regex(r'(?<!\S)(?:whole|entire|complete|poora|pura|saara|sara|पूरा|सारा|முழு) ' + _ADDRESS
                   + r' (?:is |hi |ही )?(?:wrong|incorrect|different|galat|alag|गलत|ग़लत|अलग|தவறு)(?!\S)')
# "I live in Kota now": the place is named as home, so it is a city even when nothing was asked.
LIVES = _regex(r'(?<!\S)(?:(?:live|living|stay|staying) (?:in|at)|(?:mein|me|में) (?:rehta|rehti|rehte|hoon|hun|hu|hain|रहता|रहती|रहते|हूँ|हूं|हैं))(?!\S)')
LIVES_NOW = _regex(r'(?<!\S)(?:now|ab|अब)(?!\S)')
KEEP_OLD = _regex(r"(?<!\S)(?:same|keep|use|send|deliver|right|correct|sahi|bhej\S*|rakho|सही|भेज\S*|रखो|वही|சரி\S*|அனுப்பு\S*)(?!\S)")
STAYED = _regex(r"(?<!\S)(?:kya|क्या|haven't|have not|hasn't|didn't|did not|not|never|nahi|nahin|नहीं|இல்லை|will|going|might|may|if|agar|अगर|parcel|order|package|delivery"
                r"|पार्सल|ऑर्डर|டெலிவரி|பார்சல்)(?!\S)")
SPLIT = re.compile(r'[,;\n।|!?]+|\.(?=\s|$)|\s[-–]\s')
CONNECTOR = _regex(r'(?<!\S)(?:but|rather|balki|lekin|बल्कि|लेकिन|ஆனால்)(?!\S)')
AND_PART = _regex(r'(?<!\S)(?:and|aur|और|மற்றும்)(?= (?:(?:the|my|mera|मेरा) )?(?:pin|pincode|city|landmark|street|पिन|पिनकोड|शहर|பின்|நகரம்)(?!\S))')
DELIVER_TO = _regex(r'(?<!\S)(?:please )?(?:deliver|send|bring|ship)(?: (?:it|this|(?:the|my) (?:parcel|order|package)))? (?:to|at)(?!\S)')
INSTEAD = _regex(r'(?<!\S)(?:(?:ki|ke) (?:jagah|badle|bajay|bajaye)(?: par| pe)?|(?:की|के) (?:जगह|बदले|बजाय)(?: पर)?|பதிலாக|badhila)(?!\S)')


@dataclass
class AddressTurn:
    given: dict = field(default_factory=dict)      # Parts the customer stated. `region` is a district or state.
    rejected: dict = field(default_factory=dict)   # Part -> the words the customer ruled out.
    moved: bool = False
    refused: bool = False                          # A no that names nothing.

    def __bool__(self):
        return bool(self.given or self.rejected or self.moved)


def _fold(token):
    return _norm(token).strip('.,;:!?()[]"“”\'')


def place(value):
    """One spelling for a well-known city in any script, otherwise the words themselves."""
    folded = ' '.join(_fold(token) for token in (value or '').split())
    return _CITY.get(folded, folded)


def well_known(value):
    return place(value) in _CITY.values()


def same_place(first, second):
    return bool(first and second) and place(first) == place(second)


def has_moved(message):
    """The customer says that the address on file is no longer where they live."""
    return _moved(_spaced(message))[0]


def _spaced(message):
    text = unicodedata.normalize('NFKC', message).replace('’', "'")
    text = ''.join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in text)
    text = re.sub(r'\b(opp|no|st|rd|nr|apt|bldg|sec|h|dist)\.', r'\1 ', text, flags=re.I)
    text = re.sub(r'(?<!\d)([1-9]\d{2})[ -](\d{3})(?=\s*(?:$|[.,;।]|hai\b|है))(?<!\d{4})', r'\1\2', text)
    text = re.sub(r'[\s\-–]*(?<!\d)([1-9]\d{5})(?!\d)', r' \1 ', text)
    return re.sub(r'[ \t]+', ' ', re.sub(r'\s*[:：]\s*', ' : ', text)).strip()


def _moved(text):
    moved, parts = False, []
    text, settled = _TAMIL_HOME.subn(_tamil_home, text)
    moved = bool(settled and re.search(r'(?<!\S)(?:இப்போது|இப்ப|ippo|ippodhu|ippothu)(?!\S)', text))
    for part in re.split(r'([,;\n।!?]+|\.(?=\s|$))', text):
        for pattern in MOVED:
            if (match := pattern.search(part)) and not STAYED.search(part[:match.start()]):
                # "Main Kota mein shift ho gaya" names the city. Other words before the verb only say who moved.
                said = part[:match.start()].split()
                keep = said and (_fold(said[-1]) in IN or any(_fold(word) in FROM for word in said))
                moved, part = True, (part[:match.start()] if keep else '') + ' , ' + part[match.end():]
                part = re.sub(r'(\S+) (?:से|se) (\S.*?)(?= , |$)', _from_to, part)
        if LIVES.search(part) and LIVES_NOW.search(part) and not STAYED.search(part):
            moved = True
        if NEW_ADDRESS.search(part) or ALL_WRONG.search(part) or (OLD_ADDRESS.search(part) and not KEEP_OLD.search(part)):
            moved = True
        parts.append(part)
    return moved, ''.join(parts)


_TAMIL_HOME = _regex(r'(?<!\S)(\S+?)(?:யில்|வில்|த்தில்|ில்|la|il) (?:தான் )?(?:இருக்கிறேன்|இருக்கிறோம்|இருக்கோம்|இருக்கேன்|வசிக்கிறேன்|வசிக்கிறோம்|irukken|irukkiren|irukkom)(?!\S)')


def _tamil_home(match):
    """"Kovaiyil irukkiren" names the city with a case ending. Only a well-known city can be read out of it."""
    name = next((name for name in (match[1], match[1] + 'ம்', match[1] + '்') if well_known(name)), '')
    return f' , {name} , '


def _from_to(match):
    return match[0] if _fold(match[1]) in ADDRESS_NOUN | HOME_NOUN else f'{match[1]} नहीं , {match[2]}'


def _clean(tokens):
    tokens = [token for token in tokens if _fold(token)]
    while tokens:
        first, following = _fold(tokens[0]), _fold(tokens[1]) if len(tokens) > 1 else ''
        if first in {'main', 'st'} and following in STREET:
            break
        if first in NEW and following in DWELLING:
            tokens = tokens[2:]
            continue
        if first in FIELD_NOUN and FIELD_NOUN[first] == 'line1' and following in {'is', 'hai', 'है'}:
            tokens = tokens[2:]  # "Street is College Road" names the street after the verb.
            continue
        if first in HOME_NOUN and following in {'number', 'no', 'नंबर'} and len(tokens) > 3 and _fold(tokens[2]) in {'is', 'hai', 'है'}:
            tokens = tokens[3:]  # "House number is 14" states the number.
            continue
        if first in NEW and following in HOME_NOUN:
            tokens = tokens[1:]
            continue
        if (first in LEAD or first in ADDRESS_NOUN or first in {'old', 'purane', 'purana'} | _words('पुराने पुराना பழைய')
                or first in NEW and (following in ADDRESS_NOUN or following in FIELD_NOUN or not following)):
            tokens = tokens[1:]
        else:
            break
    while tokens and _fold(tokens[-1]) in TRAIL | ADDRESS_NOUN:
        tokens = tokens[:-1]
    return tokens


def _text(tokens):
    return ' '.join(tokens).strip(' ,.;:-–।"“”()')


def _region(tokens):
    """Take a state off the end of a phrase."""
    folded = ' '.join(map(_fold, tokens))
    for state in STATES:
        if folded == state or folded.endswith(' ' + state):
            size = len(state.split())
            return tokens[:-size], tokens[-size:]
    return tokens, []


def _is_landmark(value):
    words = {_fold(token) for token in value.split()}
    return len(words) <= 8 and not words & QUESTION


def _positive(tokens, items):
    """Sort one phrase into (kind, words). `place` means a name that nothing else explains."""
    home = LIVES.search(' '.join(tokens))
    pins = [token for token in map(_fold, tokens) if PIN.fullmatch(token)]
    if pins:
        items += [('pincode', pin) for pin in pins]
        tokens = [token for token in tokens if not PIN.fullmatch(_fold(token))]
        while tokens and _fold(tokens[-1]) in PIN_NOUN | TRAIL | NEW | LEAD:
            tokens = tokens[:-1]
    phrase = ' '.join(tokens)
    if match := BEFORE.search(phrase):
        _positive(phrase[:match.start()].split(), items)
        rest = phrase[match.end():]
        following = BEFORE.search(rest)
        name, state = _region((rest[:following.start()] if following else rest).split())
        value = _text(_clean(name))
        if value and not _is_landmark(value):
            items.append(('unclear', value))
        elif value:
            word = _norm(match['word']).removeprefix('and ')
            items.append(('landmark', value if PLAIN_NEAR.match(word) else f"{'opposite' if word == 'opp' else word} {value}"))
        if state:
            items.append(('region', _text(state)))
        if following:
            _positive(rest[following.start():].split(), items)
        return
    if match := AFTER.search(phrase):
        name = _clean(phrase[:match.start()].split())
        # "Station Road SBI Bank ke paas" holds a street and then a landmark.
        street = next((index for index, token in enumerate(name) if _fold(token) in STREET and index), None)
        if street is not None and street + 1 < len(name) and not any(kind == 'line' for kind, _ in items):
            items.append(('line', _text(name[:street + 1])))
            name = name[street + 1:]
        if (value := _text(name)) and not _is_landmark(value):
            items.append(('unclear', value))
        elif value:
            items.append(('landmark', value if PLAIN_NEAR.match(match['word']) else f"{value} {match['word']}"))
        _positive(phrase[match.end():].split(), items)
        return
    tokens = _clean([token for token in tokens if token != ':'])
    tokens, state = _region(tokens)
    tokens = _clean(tokens)
    folded = [_fold(token) for token in tokens]
    if not tokens or all(word in PIN_NOUN | LEAD | TRAIL | RIGHT for word in folded):
        pass
    elif len(folded) > 1 and FIELD_NOUN.get(folded[0]) == 'city' and folded[1] not in CITY_NAMED:
        if name := _clean(tokens[1:]):
            items.append(('unclear' if set(map(_fold, name)) & CHATTER else 'city', _text(name)))
    elif any(re.search(r'\d{7}', word) for word in folded) or FIELD_NOUN.get(folded[0]) == 'pincode':
        items.append(('unclear', _text(tokens)))
    elif REGION_WORD & {folded[0], folded[-1]}:
        items.append(('region', _text(tokens)))
    elif well_known(_text(tokens)):
        items.append(('city', _text(tokens)))
    elif set(folded) & STREET or any(any(char.isdigit() for char in word) for word in folded):
        if set(folded) & CHATTER - STREET or len(folded) > 12:
            items.append(('unclear', _text(tokens)))
        elif len(folded) > 1 and folded[-1] in _CITY:
            items += [('line', _text(tokens[:-1])), ('city', _text(tokens[-1:]))]
        else:
            items.append(('line', _text(tokens)))
    elif set(folded) <= CHATTER | LEAD | TRAIL:
        pass  # Talk without any name in it.
    elif set(folded) & CHATTER or len(folded) > 4 or any(TAMIL_CASE.search(word) for word in folded):
        items.append(('unclear', _text(tokens)))
    elif len(folded) == 1 and folded[0] in FIELD_NOUN:
        pass  # "City hai" names no city.
    else:
        items.append(('city' if home or folded[-1] in CITY_WORD and len(folded) > 1 else 'place', _text(tokens)))
    if state:
        items.append(('region', _text(state)))


def _negative(tokens, turn, known, items):
    """Work out which part the customer ruled out."""
    tokens = [token for token in tokens if token != ':' and _fold(token) not in RIGHT]
    fresh = [token for token in tokens if PIN.fullmatch(_fold(token)) and _fold(token) != known.get('pincode')]
    if fresh and set(map(_fold, tokens)) - PIN_NOUN - LEAD - TRAIL - set(fresh):
        items += [('pincode', _fold(pin)) for pin in fresh]  # "Not Mumbai 301001" gives a new PIN code.
        tokens = [token for token in tokens if token not in fresh]
    named = _clean(tokens)
    if len(named) > 1 and (well_known(named[0]) or same_place(named[0], known.get('city'))):
        turn.rejected['city'] = named[0]
        _positive(named[1:], items)  # "Not Mumbai Alwar"
        return
    if value := _text(named):
        for name in ('landmark', 'line1'):
            if len(named) > 1 and _norm(value) in _norm(known.get(name) or ''):
                turn.rejected[name] = value
                return
    raw = [_fold(token) for token in tokens]
    if named := next((FIELD_NOUN[word] for word in raw if word in FIELD_NOUN), None):
        rest = [token for token in tokens if _fold(token) not in FIELD_NOUN and _fold(token) not in PIN_NOUN]
        turn.rejected[named] = _text(_clean(rest))
        return
    tokens = _clean(tokens)
    value = _text(tokens)
    folded = {_fold(token) for token in tokens}
    if not value or folded & ADDRESS_NOUN or folded <= ADDRESS_NOUN | HOME_NOUN | LEAD | TRAIL | NEW:
        turn.refused = True
    elif any(PIN.fullmatch(word) for word in folded):
        turn.rejected['pincode'] = next(word for word in folded if PIN.fullmatch(word))
    elif match := next((name for name in ('line1', 'landmark') if _norm(value) in _norm(known.get(name) or '')), None):
        turn.rejected[match] = value
    elif BEFORE.search(value) or AFTER.search(value):
        turn.rejected['landmark'] = value
    elif well_known(value):
        turn.rejected['city'] = value
    elif folded & CHATTER:
        turn.refused = True
    elif folded & STREET or any(any(char.isdigit() for char in word) for word in folded):
        turn.rejected['line1'] = value
    elif len(tokens) <= 4:
        turn.rejected['city'] = value


def read_turn(message, *, known=None, missing=(), city_known=False):
    """Read one message about the address. Anything not understood is left out, never guessed."""
    known = known or {}
    turn, items = AddressTurn(), []
    turn.moved, text = _moved(_spaced(message))
    text = DELIVER_TO.sub(' ', text)
    text = INSTEAD.sub('नहीं', re.sub(r'(?<!\S)instead of(?!\S)', 'not', text, flags=re.I))
    text = re.sub(r'(?<!\S)from (\S+(?: \S+)?) to (?=\S)', r'not \1 , ', text, flags=re.I)
    text = _regex(r"(?<=\S) (?:it should be|should be|it is|it's)(?= )").sub(' ,', text)
    phrases = [part for whole in SPLIT.split(CONNECTOR.sub(',', AND_PART.sub(',', text))) if (part := whole.split())]
    for tokens in phrases:
        leading_no = _fold(tokens[0]) in BARE_NO
        if leading_no:
            tokens = tokens[1:]
            if not tokens or all(_fold(token) in TRAIL | LEAD for token in tokens):
                turn.refused = True
                continue
        while tokens:
            at = next((index for index, token in enumerate(tokens) if _fold(token) in NOT | WRONG), None)
            if at is None:
                if len(tokens) > 1 and _fold(tokens[-1]) in RIGHT:
                    tokens = [token for token in tokens if PIN.fullmatch(_fold(token))]  # "Shillong is right" changes nothing.
                if not tokens:
                    break
                if leading_no and same_place(_text(_clean(tokens)), known.get('city')):
                    turn.rejected['city'] = _text(_clean(tokens))  # "No Mumbai", said about an offer that names Mumbai.
                else:
                    _positive(tokens, items)
                break
            before, after = tokens[:at], tokens[at + 1:]
            stated = _clean([token for token in before if token != ':'])
            if _fold(tokens[at]) in NOT:
                if stated and not all(_fold(token) in RIGHT | TRAIL for token in after):
                    _positive(before, items)
                    _negative(after, turn, known, items)
                else:
                    _negative(after if not stated else before, turn, known, items)
                break
            if not stated and not any(_fold(token) in FIELD_NOUN or _fold(token) in ADDRESS_NOUN for token in before):
                _negative(after, turn, known, items)
                break
            _negative(before, turn, known, items)
            tokens = after
            while tokens and _fold(tokens[0]) in TRAIL:
                tokens = tokens[1:]
    _settle(turn, items, known, missing, city_known)
    if (turn.refused and not turn.rejected and turn.given.keys() == {'city'}
            and same_place(turn.given['city'], known.get('city'))):
        turn.rejected, turn.given = {'city': turn.given['city']}, {}  # "No, Mumbai", said about an offer that names Mumbai.
    return turn


def _settle(turn, items, known, missing, city_known):
    pins = list(dict.fromkeys(value for kind, value in items if kind == 'pincode' and value != turn.rejected.get('pincode')))
    if len(pins) == 2 and known.get('pincode') in pins:
        pins.remove(known['pincode'])  # "400013 should be 322230"
    if len(pins) == 1:
        turn.given['pincode'] = pins[0]
    items = [item for item in items if item[0] != 'pincode']
    if landmarks := [value for kind, value in items if kind == 'landmark']:
        turn.given['landmark'] = ', '.join(landmarks)
    kinds = [kind for kind, _ in items]
    city = next((index for index, kind in enumerate(kinds) if kind == 'city'), None)
    lines = [index for index, kind in enumerate(kinds) if kind == 'line']
    if 'unclear' in kinds and not ('region' in kinds or turn.given.get('pincode') or turn.rejected):
        # A lone word beside something unreadable is more likely talk than a place.
        items = [item for item in items if item[0] != 'place']
        kinds = [kind for kind, _ in items]
        city = next((index for index, kind in enumerate(kinds) if kind == 'city'), None)
        lines = [index for index, kind in enumerate(kinds) if kind == 'line']
    settled = city_known and lines and 'region' not in kinds and 'city' not in turn.rejected
    if city is None and not settled and (
            turn.given.get('pincode') or 'region' in kinds or 'city' in turn.rejected or 'city' in missing or turn.moved):
        start = max((index for index, kind in enumerate(kinds) if kind in {'line', 'landmark'}), default=-1)
        names = [index for index, kind in enumerate(kinds) if kind == 'place' and index > start]
        # "Street, locality, city" ends in the city. With a state it is usually "city, district, state".
        city = (names[-1] if lines and 'region' not in kinds else names[0]) if names else None
        if city is None and not lines:
            city = next((index for index, kind in enumerate(kinds) if kind == 'place'), None)
    street, region = [], []
    for index, (kind, value) in enumerate(items):
        if index == city:
            turn.given['city'] = value
        elif kind == 'line':
            street.append(value)
        elif kind == 'region' or kind in {'place', 'city'} and city is not None and index > city:
            region.append(value)
        elif kind == 'place' and lines and (city is None or index < city):
            street.append(value)
        elif kind == 'place' and list(missing) and 'city' not in missing and 'line1' in missing:
            street.append(value)
    if street:
        turn.given['line1'] = ', '.join(street)
        wrong, numbers = turn.rejected.get('line1') or '', re.findall(r'\S*\d\S*', turn.given['line1'])
        parts = re.split(r'([\s,]+)', known.get('line1') or '')
        if re.fullmatch(r'\S*\d\S*', wrong) and len(numbers) == 1 and parts.count(wrong) == 1:
            # "Sector 28, not 29" changes one number and leaves the rest of the street alone.
            turn.given['line1'] = ''.join(numbers[0] if part == wrong else part for part in parts)
    if region:
        turn.given['region'] = ', '.join(region)


# Drafts

def empty_draft():
    return {'given': {}, 'moved': False, 'cleared': [], 'ruled_out': [], 'offered': False}


def draft_of(proposal):
    """The draft stored with an address proposal, including one saved before drafts existed."""
    payload = proposal.payload or {}
    if payload.get('draft'):
        return payload['draft']
    before = payload.get('before') or {}
    given = {name: value for name, value in (payload.get('desired') or {}).items() if value and value != before.get(name)}
    return empty_draft() | {'given': given, 'offered': proposal.confirmation_status == 'pending'}


HOUSE = r'\d+[a-z]?(?:[/-]\d*[a-z]?)?'
_HOUSE_LABEL = _regex(r'(?<!\S)(?:house|flat|door|plot|apartment|room|home|makaan|makan|ghar ka|ghar|मकान|घर का|घर|फ्लैट|फ़्लैट|प्लॉट|வீட்டு|வீடு|கதவு|பிளாட்|veettu|kadhavu)'
                      r' ?(?:number|no|num|nr|nambar|नंबर|नम्बर|न|எண்ணை|எண்|நம்பர்|நம்பரை|enn?)\.?(?!\S)')
_HOUSE_TALK = _words("""hoga होगा know idea remember forgot yaad याद पता தெரியாது தெரியல என்று போடுங்க place is my moved shifted liya diya gaya लिया लिये दिया गया गए is it it's its should be to change update correct correction wrong incorrect one right you wrote written have put but was ke kr badalkar badlo likha likhi i we not my the a please pls sorry no yes and of from instead actually make set new right
hai hain nahi nahin nhi galat sahi hona chahiye kar karo do dijiye dena mera meri likho likhiye badal badlo se ko ka par
के बदलकर लिखा है हैं नहीं नही गलत सही होना चाहिए कर करो दो दीजिए दीजिये मेरा मेरे लिखो लिखिए बदल बदलो बदलकर से को का की जगह माफ़ माफ कीजिए और
என் எனது இல்லை அல்ல தவறு சரி சரியான ஆக என்று தான் மாற்றுங்கள் மாற்றவும் இருக்க வேண்டும் illa ennoda""")


def house_correction(message):
    """Read "house number is 14, not 108". Returns (new number, old number or None), or None when anything else is said."""
    text = re.sub(r'\s*,\s*', ' , ', _spaced(message))
    labelled = _HOUSE_LABEL.search(text)
    rest = _HOUSE_LABEL.sub(' ', text)
    words = [word for word in (_fold(token) for token in re.split(r'[\s,;।!?]+', rest)) if word]
    numbers = [word for word in words if re.fullmatch(HOUSE, word)]
    if not numbers or len(numbers) > 2 or any(PIN.fullmatch(number) for number in numbers) or set(words) - set(numbers) - _HOUSE_TALK:
        return None
    if len(numbers) == 1:
        denied = set(words) & (NOT | (WRONG - _words('wrong incorrect galat गलत தவறு'))) and not re.search(r'(?<!\S)not (?:right|correct)(?!\S)', rest)
        return (numbers[0], None) if labelled and not denied else None
    first, second = numbers
    said = ' '.join(words) + ' '
    # "Not 108, 14", "108 nahi 14", "from 108 to 14" and "108 instead of" name the old number first.
    old_first = re.search(rf'(?:not|from|instead of) {re.escape(first)}|{re.escape(first)}(?: hai| है)? ?(?:nahi|nahin|nhi|galat|wrong|नहीं|नही|गलत|இல்லை|அல்ல|தவறு|illa)(?!\S)'
                          rf'|{re.escape(first)}[ ,]+(?:to|should be|ki jagah|की जगह) ', said)
    old_second = re.search(rf'(?:not|instead of) {re.escape(second)}|{re.escape(second)} ?(?:nahi|nahin|nhi|नहीं|नही|இல்லை|அல்ல|illa)(?!\S)', said)
    if bool(old_first) == bool(old_second):
        return None
    return (second, first) if old_first else (first, second)


def _with_house(line, house):
    """Put a corrected house number into a street line. An empty answer means the number does not fit, so Artioq must ask."""
    new, old = house
    found = re.search(rf'(?<![\w/]){re.escape(old) if old else HOUSE}(?![\w/])', line, re.I)
    if found:
        return line[:found.start()] + new.upper() + line[found.end():]
    return '' if old or not line else f'{new.upper()}, {line}'


def advance(draft, turn):
    """Apply one message. What the customer said earlier stays unless this message replaces or rejects it."""
    given, cleared, ruled_out = dict(draft['given']), set(draft['cleared']), list(draft['ruled_out'])
    for name, value in turn.rejected.items():
        if name == 'city' and given.get('city') and value and not same_place(value, given['city']) and (
                place(value) in map(place, ruled_out) or well_known(value)):
            continue  # The old city is being ruled out again. The city given since then still stands.
        if name == 'pincode' and given.get(name) and value and given[name] != value:
            continue
        if name == 'city' and value and given.get('region') and not same_place(value, given.get('city')) and any(
                same_place(value, part) for part in given['region'].split(',')):
            # The name taken for the city was a locality, and the one after it was the city.
            given['line1'] = ', '.join(filter(None, (given.get('line1'), given['city'])))
        given.pop(name, None)
        cleared.add(name)
        if name == 'city':
            given.pop('region', None)
            if value:
                ruled_out.append(value)
    new = dict(turn.given)
    if new.get('region') and not new.get('city') and not given.get('city'):
        cleared |= {'city', 'pincode'}  # A state without a city says the parcel goes elsewhere. The old city must not come back.
    if 'line1' in new:
        given.pop('house', None)
    elif 'house' in new and given.get('line1'):
        # The number belongs to the street the customer has already given.
        new['line1'] = _with_house(given['line1'], new.pop('house')) or given.pop('line1')
    if new.get('city') and given.get('city') and not same_place(new['city'], given['city']) and 'region' not in new:
        given.pop('region', None)
    if draft['moved'] and missing_parts(draft) and not set(REQUIRED) <= new.keys():
        # The new address is still arriving in parts, so a second street or landmark adds to the first.
        for name in ('line1', 'landmark'):
            if new.get(name) and given.get(name) and name not in turn.rejected:
                old = given[name]
                new[name] = old if _norm(new[name]) in _norm(old) else (
                    new[name] if _norm(old) in _norm(new[name]) else f'{old}, {new[name]}')
    return {'given': given | new, 'moved': draft['moved'] or turn.moved, 'cleared': sorted(cleared),
            'ruled_out': ruled_out[-5:], 'offered': False}


# Words about the change itself. They never belong in the street or the city that is sent to the courier.
_TALK = _words("""change changed update correct correction wrong incorrect please want meant matlab badal badlo badalkar karo kardo kijiye likho likha bataiye batao
मतलब बदल बदलकर बदलो करो कीजिए लिखो लिखा बताइए गलत सही தவறான தவறு சரியானது சரியான மாற்றுங்கள் மாற்றவும் சொன்னது வேண்டும்""")
_PIN_TALK = _words('pin pincode zip पिन पिनकोड பின் பின்கோடு one')


def plausible(turn):
    """Drop a street or a city that is really a sentence about the change, so Artioq asks instead of sending it."""
    for name in ('city', 'line1', 'region'):
        value = turn.given.get(name)
        if not value:
            continue
        said = value.split()
        if len(said) > 2 and _fold(said[0]) in NEW and _fold(said[1]) in ADDRESS_NOUN | {'place'}:
            said.pop(0)
        while len(said) > 1 and _fold(said[0]) in _TALK | LEAD | ADDRESS_NOUN:
            said.pop(0)  # "New place is 44 Lake Road" keeps only the road.
        value = turn.given[name] = ' '.join(said)
        words = {_fold(word) for word in value.split()}
        timed = has_time_reference(value) and not words & STREET
        if words & _TALK or words & (_PIN_TALK - {'one'}) or name != 'line1' and (words & _PIN_TALK or any(char.isdigit() for char in value) and name == 'city') or timed:
            del turn.given[name]
    denied = [_fold(word) for word in turn.rejected.get('city', '').split()]
    if any(word in _PIN_TALK - {'one'} or word.startswith(_norm('பின்கோ')) for word in denied):
        del turn.rejected['city']  # "One digit of the PIN is wrong" says nothing about the city.
        if 'pincode' not in turn.given:
            turn.rejected['pincode'] = ''
    return turn


def compose(draft, current):
    """The address to offer. Old details fill gaps only in a partial correction."""
    given = dict(draft['given'])
    region, house = given.pop('region', None), given.pop('house', None)
    base = {} if draft['moved'] else {name: current.get(name) for name in FIELDS if name not in draft['cleared']}
    if {'line1', 'city', 'pincode'} <= given.keys():
        base = {}  # A whole address was given, so the old landmark does not belong to it.
    elif ('city' in given or 'city' in draft['cleared']) and not same_place(given.get('city'), current.get('city')):
        base.pop('pincode', None)  # The old PIN code belongs to the old city.
    elif 'city' not in given and given.get('pincode') and current.get('pincode') and given['pincode'][:2] != current['pincode'][:2]:
        base.pop('city', None)  # The first two digits name the postal region, so this PIN code is not in the old city.
    if house and not given.get('line1'):
        given['line1'] = _with_house(base.pop('line1', None) or '', house)
    if region and given.get('city') and not well_known(given['city']):
        given['city'] = f"{given['city']}, {region}"
    return {name: given.get(name) or base.get(name) or '' for name in FIELDS}


def missing_parts(draft, current=None):
    desired = compose(draft, current or {})
    # A bare number is not a street, so the rider could not use it.
    return [name for name in REQUIRED if not desired[name] or name == 'line1' and not any(char.isalpha() for char in desired[name])]
