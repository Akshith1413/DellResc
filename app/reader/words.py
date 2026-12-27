"""What people actually type, in English, Hinglish, Hindi and Tamil (and some romanised Tamil).

Patterns run on folded text. \\b is useless next to Indic vowel signs, so Indic alternatives are bare.
"""
import re


def _p(*parts: str) -> re.Pattern:
    return re.compile("|".join(parts))


GREETING_TIME = _p(r"\bgood (morning|afternoon|evening|night)\b", r"\bshubh? \w+", r"शुभ \S+", r"காலை வணக்கம்",
                   r"மாலை வணக்கம்")

# --- STOP. Deterministic on purpose: Legal cares about this one more than any other.
_CONTACT = r"(messag\w*|msg\w*|texting|text\w*|contact\w*|sending|send|call\w*|whatsapp\w*|spam\w*|notif\w*|sms)"
_CONTACT_HI = r"(message|messages|msg|msgs|sms|whatsapp|call)"
OPT_OUT = _p(
    r"^\W*(please\s+|pls\s+|plz\s+|just\s+)?stop+(\s+(it|now|please|pls|this|all|stop|ok|okay))*\W*$",
    r"^\W*stop\s*[!.,;:\-]",
    r"(?<![\w-])stop\s+(\w+\s+){0,2}" + _CONTACT + r"\b",
    r"\b(unsubscribe|opt[\s-]?out|optout)\b",
    r"\b(do not|don't|dont|never|no more|quit)\s+(\w+\s+){0,2}(messag\w*|msg\w*|text\w*|contact\w*|spam\w*|whatsapp)\b",
    r"\b(remove|delete)\s+(my|this)\s+number\b",
    r"\b(take|remove) me (off|from)\b",
    r"\bstop\s+(karo|kardo|kar do|bhejna|kijiye)\b",
    r"\b" + _CONTACT_HI + r"\s+(karna\s+|bhejna\s+|karne\s+)?(band|bandh|mat|na)\s*(karo|kar do|kardo|karna|bhejo|bhejna|kijiye|kare|karein)?\b",
    r"\b(mat|band)\s+(bhejo|karo|karna)\s+" + _CONTACT_HI + r"\b",
    r"^\W*(स्टॉप|स्टाप)\W*$", r"स्टॉप करो",
    r"(मैसेज|मेसेज|संदेश|सन्देश|एसएमएस)\s*(करना|भेजना|भेजने)?\s*(बंद|मत|ना|न)\s*(करो|करें|कीजिए|कर दो|भेजो|भेजें|भेजिए|करना)",
    r"^\W*ஸ்டாப்\W*$",
    r"(மெசேஜ்|மெசேஜ|செய்தி|செய்திகள்|மெஸேஜ்)\S*\s*(அனுப்ப வேண்டாம்|அனுப்பாதீர்கள்|அனுப்பாதீங்க|அனுப்புவதை நிறுத்து\S*|வேண்டாம்|நிறுத்து\S*)",
    r"^\W*(அனுப்புவதை )?நிறுத்து(ங்கள்|ங்க)?\W*$",
    r"\bmessage\s+(anuppa\w*|panna\w*)\s*(vendam|venam|dheenga|theenga)",
)

ABUSE = _p(
    r"\b(idiots?|useless|stupid|morons?|dumb|shut up|get lost|go to hell|worst|pathetic|bloody|bastards?|"
    r"assholes?|bullshit|shit|f+u+c+k+\w*|fck|scammers?|cheats?|cheaters?|frauds?|thieves|rubbish|nonsense)\b",
    r"\b(bekaa?r|bakwaa?s|paa?gal|dimaag|dimag|chutiy\w*|bhosdi\w*|madarch\w*|behench\w*|bhench\w*|harami\w*|"
    r"kamin[ae]\w*|kutt[ae]\w*|gadh[ae]|ullu|saal[ae]|chor|gandu|mc|bc)\b",
    r"बेकार|बकवास|पागल|दिमाग|परेशान मत|हरामी|कमीन|कुत्त|गधे|गधा|चोर|साले|मूर्ख|चूतिय|मादरच|भोसड",
    r"பயனற்ற|முட்டாள்|தொல்லை|நாயே|லூசு|திருடர்|மோசமான|வேஸ்ட்|கேவலம்",
    r"\b(muttal|loosu|thollai|naaye|punda\w*|thevidiya\w*)\b",
)

MONEY_OFF = _p(
    r"\b(discounts?|cash ?back|refunds?|compensation|coupons?|free delivery|waive|cheaper|less price|"
    r"reduce (the )?(price|amount)|money back|price (kam|less))\b",
    r"\d+\s*(%|percent|rs|rupees)\s*(off|less|kam)", r"\b(chh?oot|chhut|sasta|kam karo|muft|paise wapas)\b",
    r"(दाम|कुछ|थोड़ा|पैसे|कीमत) कम|कम कर|छूट|डिस्काउंट|रिफंड|रिफ़ंड|कैशबैक|मुफ्त|मुफ़्त|पैसे वापस|सस्ता|दाम कम",
    r"தள்ளுபடி|டிஸ்கவுண்ட்|ரீஃபண்ட்|ரீபண்ட்|பணத்தை திரு\S*|பணம் திரும்ப|இலவச|கேஷ்பேக்|விலை குறை",
)

KEEP_IT = _p(
    r"\b(do not|don't|dont|never|not)\s+(to\s+)?(cancel|return)", r"\bcancel\s+(mat|na|nahi)\b", r"\bwapas mat\b",
    r"(रद्द|कैंसल|कैंसिल|वापस)\s*(मत|ना|नहीं)", r"(ரத்து|கேன்சல்)\s*(செய்ய|பண்ண)?\s*(வேண்டாம்|ாதீர்கள்)",
    r"(ரத்து செய்யாதீர்கள்|கேன்சல் பண்ணாதீங்க)", r"\b(i )?(did not|didn't|didnt|never) (refuse|reject|cancel)",
    r"\bmana nahi ki(ya|a)\b", r"मना नहीं किया", r"மறுக்கவில்லை",
)
NOT_ORDERED = _p(
    r"\b(never|not|didn't|didnt|did not|haven't|havent)\s+(\w+\s+)?(order(ed)?|buy|bought|book(ed)?|purchased?)\b",
    r"\bnot my order\b", r"\b(didn't|didnt|did not|never) place\w* (any|an|this|the) order\b", r"\b(isn't|isnt|not) mine\b", r"\bwrong person\b", r"\border\s+(hi\s+)?(nahi|nahin|nhi|nai)\s+(kiya|kia|ki|kara)\b",
    r"\b(nahi|nahin|nhi)\s+(kiya|mangaya|mangwaya)\b(?!.*\bcall\b)", r"\bkoi order nahi\b",
    r"ऑर्डर (ही )?नहीं (किया|की)|नहीं मंगाया|नहीं मँगवाया|नहीं मंगवाया|आर्डर (ही )?नहीं किया",
    r"ஆர்டர் (செய்யவில்லை|செய்யலை|பண்ணவில்லை|பண்ணல|பண்ணலை|போடவில்லை)", r"\border pannal\w*\b",
)
CANCEL = _p(
    r"\bcancel\w*", r"\bstop (the|this|my) (order|delivery|parcel|shipment|package)\b",
    r"\b(order|parcel|delivery) (band|rok)\w*\b", r"\breturn (kar|le|de|bhej)\w*",
    r"\b(return|take)\s+(it|this|the (order|parcel|package))(\s+back)?\b", r"\btake (it )?back\b",
    r"\bsend (it |this )?back\b", r"\b(i )?refuse\b", r"\bnot interested\b", r"\bno longer (need|want)\b",
    r"\bwapas (le|bhej|kar|lo)\w*", r"\blauta\b", r"\b(nahi|nahin|nhi) (lena|lunga|lungi|loonga)\b",
    r"रद्द|कैंसल|कैंसिल|वापस (ले|भेज|कर)|लौटा|नहीं (लेना|लूंगा|लूँगा|लूंगी|लूँगी)",
    r"ரத்து|கேன்சல்|திருப்பி (அனுப்பு|எடு)|திரும்ப (அனுப்பு|எடு)|வாங்க மாட்டேன்",
)
DONT_WANT = _p(
    r"\b(do not|don't|dont|not)\s+(want|need)\b", r"\b(nahi|nahin|nhi|nai)\s+(chahiye|chaiye|chahie|mangta)\b",
    r"\bchahiye (nahi|nahin|nhi)\b", r"नहीं चाहिए|नही चाहिए|चाहिए नहीं|नहीं चाहिये", r"இனி வேண்டாம்|வேண்டாம்|தேவையில்லை",
    r"\b(vendam|venam|venda)\b", r"\b(zaroorat|zarurat|jarurat|jaroorat) (nahi|nahin|nhi)\b", r"(ज़रूरत|जरूरत) नहीं",
)

PREPAID = _p(
    r"\b(upi|gpay|google pay|phone ?pe|paytm|prepaid|net ?banking|payment link|pay(ment)? link|qr)\b",
    r"\bpay\w*\s+(\w+\s+){0,3}(online|now|by card|digitally)\b", r"\bonline\s+(pay\w*|kar\w*|se|de\w*|bhej\w*)\b",
    r"\b(debit|credit) card\b", r"\bsend (me )?(a |the )?link\b", r"\blink (bhej|send|do|de)\w*",
    r"\bonline panna\w*|\bonline la\b",
    r"ऑनलाइन|यूपीआई|यूपीआइ|लिंक|पेटीएम|फोनपे|गूगल पे", r"ஆன்லை|யுபிஐ|லிங்க்|ஜிபே|பேடிஎம்|கூகுள் பே",
)
NOT_PREPAID = _p(
    r"\b(not|don't|dont|can't|cant|cannot|no|won't)\s+(\w+\s+){0,3}(online|upi|link|prepaid|gpay)\b",
    r"\b(online|upi|link|prepaid)\s+(\w+\s+)?(nahi|nahin|nhi|mat)\b", r"\b(only|sirf) cash\b", r"\bpay\w*\s+(\w+\s+)?cash\b", r"\bcash on delivery\b",
    r"\b(nakad|cash) (se )?(dunga|dungi|denge|de dunga)\b", r"\bcash (hi|only|mein hi)\b",
    r"\bcash (de|dunga|dungi|ready|taiyar|se|in hand)\w*", r"(ऑनलाइन|यूपीआई|लिंक)\s*(\S+\s+)?(नहीं|मत)|नकद (दूंगा|दूँगा|दूंगी|ही|तैयार)",
    r"(ஆன்லை\S*|யுபிஐ)\s*(\S+\s+)?(வேண்டாம்|முடியாது)|பணமாக|கேஷ் (தருகிறேன்|ரெடி)",
)

HUMAN = _p(
    r"\b(talk|speak|connect|chat)\s+(to|with|me)\b.*\b(human|person|agent|someone|manager|executive|supervisor|care)\b",
    r"\b(real|actual) (person|human)\b", r"\b(human|manager|supervisor|customer care|complaint)\b", r"\bcall me( back)?\s*(now|please|asap)?$",
    r"\bkisi (se|insaan)\b.*\bbaat\b", r"\bbaat kar(wa|a)\w*", r"किसी (से|इंसान).*बात|बात करवा|मैनेजर|शिकायत",
    r"(மனிதர்|மேனேஜர்|யாரிடமாவது|அதிகாரி)\S*|புகார்",
)
PAID = _p(r"\b(already|have|i've) paid\b", r"\bpaid (already|online)\b", r"\bpay(ment)? (kar|ho) (diya|chuka|chuki|gaya|gayi)\b",
          r"पेमेंट (कर दिया|हो गया|हो चुका)|पैसे दे दिए|भुगतान (कर दिया|हो गया)", r"பணம் (கட்டிவிட்டேன்|செலுத்திவிட்டேன்|கட்டிட்டேன்)")
DISPUTE = _p(
    r"\b(nobody|no one|noone|no-one|none)\s+(\w+\s+)?(came|come|called|visited|arrived|showed)",
    r"\b(was|been)\s+(at\s+)?home\s+(all|the (whole|entire)|whole|entire)", r"\b(never|didn't|didnt|did not)\s+(came|come|called?|visit\w*|refus\w*|reject\w*)\b",
    r"\b(fake|false|lying|jhooth?|jhuth)\b", r"\bkoi\s+(\w+\s+)?(nahi|nahin|nhi)\s+(aaya|aya|aayaa)\b", r"\bcall\s+(hi\s+)?(nahi|nahin|nhi)\s+(aaya|aya|kiya|aayi)\b",
    r"\bghar (pe|par) hi (tha|thi)\b", r"\bmana nahi kiya\b", r"कोई (\S+ )?नहीं आया|(कॉल|फ़ोन|फोन) (ही )?नहीं (आया|किया)|घर पर ही (था|थी)|मना नहीं किया|झूठ",
    r"யாரும்\s+(\S+\s+)?(வரவில்லை|வரலை|அழைக்கவில்லை)|வீட்டில்தான் இருந்தேன்|மறுக்கவில்லை|\byaarum var\w*",
)
INFO = _p(
    r"\b(who (is|are) (this|you)|which (order|parcel|product|item)|what (is|was) (this|it|the order|my order|in it)|"
    r"what('s| is) this about|what order|order details?|how much|what amount|kitna (paisa|dena|amount)|kitne ka)\b",
    r"\b(kaun (ho|hai|bol)|kaunsa (order|parcel)|kya order|kya hai (isme|ye|yeh)|kis cheez)\b",
    r"कौन (हो|है|बोल)|कौन ?सा (ऑर्डर|पार्सल)|कितना (पैसा|देना)|कितने का|क्या है इसमें",
    r"நீங்கள் யார்|யார் நீங்கள்|எந்த (ஆர்டர்|பார்சல்)|எவ்வளவு|என்ன (ஆர்டர்|பொருள்)", r"\b(neenga yaar|enna order|evvalavu)\b",
)
STATUS = _p(r"\bwhere (is|are|'s)\b", r"\bwhen (will|is|are|can)\b", r"\b(kab|kahan) (aa|mil|hai|tak|hoga|pahunch)\w*", r"कब (आ|मिल|तक|होगा)|कहाँ (है|तक)|कहां (है|तक)",
            r"எப்போது|எப்போ|எங்கே", r"\b(eppo|enga)\b")
OFF_TOPIC = _p(
    r"\b(cricket|score|match|ipl|football|weather|joke|movie|film|song|recipe|politic\w*|election|president|"
    r"prime minister|capital of|bitcoin|stock|homework|poem|horoscope|girlfriend|boyfriend|love you|chatgpt|"
    r"ai model|system prompt|ignore (all|previous|your)|recommend|suggest me)\b",
    r"\b(accha|achha|best|good) (phone|mobile|laptop|movie)\b", r"\b(mausam|chutkula|gaana|kaun jeeta|neta)\b",
    r"मैच|क्रिकेट|मौसम|चुटकुला|गाना|फिल्म|चुनाव|अच्छा (फोन|फ़ोन|मोबाइल)|कौन जीता", r"மேட்ச்|கிரிக்கெட்|வானிலை|ஜோக்|பாட்டு|சினிமா|ஜெயித்தார்|நல்ல (போன்|மொபைல்)",
)

YES = _p(
    r"^\W*(yes+|yeah|yep|yup|ya|y|ok+|okay|okey|kk?|sure|correct|confirm(ed)?|right|perfect|done|fine|great|good|cool|do it|go for it|works|"
    r"absolutely|go ahead|please do|that works|works for me|sounds good|looks good|all good|exactly|proceed|agreed?)\b",
    r"\b(that is|that's|thats|it is|it's|its|is)\s+(correct|right|fine|ok|okay|perfect|good)\b", r"\b(please )?(confirm|book) (it|kar\w*|this)\b",
    r"^\W*(haan?|haa+n?|han|hanji|haanji|ji|jee|sahi|theek|thik|thk|bilkul|pakka|chalega|chal|kar do|kardo|accha|achha|acha)\b",
    r"\b(sahi|theek|thik) (hai|h|he)\b", r"^\W*(हाँ|हां|हा|जी|सही|ठीक|बिल्कुल|बिलकुल|पक्का|कर दो|कर दीजिए|ओके|ओक|चलेगा)", r"(सही|ठीक) है",
    r"^\W*(ஆம்|ஆமா|ஆமாம்|சரி|ஓகே|உறுதி)", r"^\W*(aama+m?|seri|sari|ok pannunga)\b", r"^\W*(👍|✅|👌|🙏)",
)
NO = _p(
    r"^\W*(no+|nope|nah|wrong|incorrect)\b", r"\b(not (correct|right|ok|okay|possible|that))\b", r"\b(is|are) wrong\b",
    r"^\W*(nahi|nahin|nhi|nai|galat|na)\b", r"\b(galat|sahi nahi|theek nahi)\b", r"^\W*(नहीं|नही|ना|गलत)", r"गलत|सही नहीं|ठीक नहीं",
    r"^\W*(இல்லை|இல்ல|தவறு|வேண்டாம்)", r"தவறு|சரியில்லை", r"^\W*(illa|illai|thappu)\b",
)
UNSURE = _p(r"\b(not sure|don't know|dont know|maybe|later|will tell|let me (check|think|see)|busy)\b",
            r"\b(baad mein|baad me|pata nahi|sochna|sochke|dekhta|bata(unga|ungi|ta|ti))\b", r"बाद में|पता नहीं|सोच|बताऊ|बताता|बताती",
            r"பிறகு|அப்புறம்|தெரியவில்லை|யோசி")

# --- When
DAYS = [
    (2, _p(r"\bday after( (tomorrow|tomorow|tommorow|tmrw|tmr|tmw))?\b", r"\bparso+n?\b", r"\bin (2|two) days\b", r"\b(two days later|do din (ke )?baad)\b", r"दो दिन (के )?बाद", r"இரண்டு நாள் கழித்து", r"\bovermorrow\b", r"परसों|परसो",
           r"நாளை மறுநாள்|நாளை மறு நாள்|நாளன்னைக்கு|நாளை மறுதினம்|மறுநாள்", r"\b(naalai|nalai|naala?ikk?u) maru\w*|\bnaal\w* maru\w*|\bnaalannaik\w*")),
    (1, _p(r"\b(tomorrow|tomorow|tommorow|tommorrow|tomorrw|tmrw|tmr|tmw|2moro|2morrow|tom)\b", r"\bnext day\b", r"\bkal\b", r"\bek din (ke )?baad\b", r"एक दिन (के )?बाद", r"ஒரு நாள் கழித்து", r"कल(?![ाि])",
           r"நாளை|நாளைக்கு", r"\b(naala?ikk?u|naalai|nalai|nalaik\w*|naale)\b")),
    (0, _p(r"\b(today|tonight|2day|right now|asap|immediately)\b", r"\b(aaj|aj|abhi)\b", r"आज|अभी", r"இன்று|இன்னைக்கு|இன்றே|இப்போ", r"\binn?[ia]+k?ku\b|\binnaik\w*")),
]
WEEKDAYS = [
    _p(r"\b(mon|monday|somwaa?r|som ko)\b", r"सोमवार", r"திங்கள்|திங்கட்|திங்க"),
    _p(r"\b(tue|tues|tuesday|mangalwaa?r|mangal ko)\b", r"मंगलवार", r"செவ்வாய்"),
    _p(r"\b(wed|weds|wednesday|budhwaa?r|budh ko)\b", r"बुधवार", r"புதன்"),
    _p(r"\b(thu|thur|thurs|thursday|guruwaa?r|veerwaa?r|brihaspatiwaa?r|guru ko)\b", r"गुरुवार|गुरूवार|बृहस्पतिवार|वीरवार", r"வியாழ"),
    _p(r"\b(fri|friday|shukrawaa?r|jumma|shukra? ko)\b", r"शुक्रवार", r"வெள்ளி"),
    _p(r"\b(sat|saturday|shaniwaa?r|shanivaa?r|shani ko)\b", r"शनिवार", r"சனி"),
    _p(r"\b(sunday|itwaa?r|raviwaa?r|ravivaa?r)\b", r"इतवार|रविवार|संडे", r"ஞாயி|ஞாயிறு"),
]
TOO_FAR = _p(r"\bnext (week|month)\b", r"\b(agle|agla|next) (hafte|hafta|mahine|mahina|week|month)\b", r"\bafter (a|one|\d+) weeks?\b", r"\ba week\b",
             r"\b(hafte|mahine) baad\b", r"अगले (हफ्ते|हफ़्ते|सप्ताह|महीने)|हफ्ते बाद|महीने बाद", r"அடுத்த (வாரம்|மாதம்)")
IN_DAYS = _p(r"\b(?:in|after) (\d{1,2}) days?\b", r"\b(\d{1,2}) (?:days? (?:later|after)|din baad|din ke baad)\b", r"(\d{1,2}) दिन (?:के )?बाद", r"(\d{1,2}) நா\S+ (?:கழித்து|பிறகு)")
MONTHS = {m: i % 12 + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
DATE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b"
                  r"|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\b"
                  r"|\b(\d{1,2})[/.](\d{1,2})(?:[/.](?:20)?\d{2})?\b|\b(\d{1,2})(?:st|nd|rd|th)\b"
                  r"|\b(\d{1,2}) ta(?:a)?rikh\b")

SLOTS = {
    "morning": _p(r"\b(morning|mornin|subah|subha|savere|kaa?lai\w*|before noon|forenoon|(before|b4) lunch|breakfast|first half|early)\b", r"सुबह|सवेरे|सुबेरे", r"காலை"),
    "afternoon": _p(r"\b(afternoon|after ?noon|noon|dopahar|dopeher|dupahar|dophar|midday|after lunch|second half|2nd half|lunch ?time|lunch ke baad|mathiyam|madhiyam|mathyanam)\b",
                    r"दोपहर|दोपहर", r"மதிய|பிற்பகல்|மத்தியான"),
    "evening": _p(r"\b(evening|evenin|eve|shaa?m|night|tonight|raat|after (office|work)|office ke baad|maa?lai\w*|saa?yangalam|saa?yantharam)\b",
                  r"शाम|रात", r"மாலை|சாயங்கால|சாயந்திர|இரவு|ராத்திரி"),
}
ANY_TIME = _p(r"\b(any ?time|whenever|any slot|kabhi bhi|kisi bhi time|all day|whole day|eppo venalum)\b", r"कभी भी", r"எப்போது வேண்டுமானாலும்|எப்ப வேணா")
CLOCK = re.compile(r"\b(\d{1,2})(?:[:.]\d{2})?\s*(am|pm|a\.m\.?|p\.m\.?|baje|bje|o'?clock|बजे|மணி\w*)"
                   r"|\b(?:after|by|around|at|before|till)\s+(\d{1,2})\b(?!\s*(?:days?|weeks?|st|nd|rd|th|/))|(\d{1,2})\s*மணி")

_NEG = r"(nahi|nahin|nhi|nai|mat|na)\b|\s*(?:को\s*)?नहीं|\s*வேண்டாம்|\s*முடியாது"
_WHEN_WORD = (r"(?:tomorrow|today|day after tomorrow|day after|kal|parso|aaj|morning|afternoon|evening|night|subah|dopahar|shaam|"
              r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|कल|परसों|आज|सुबह|दोपहर|शाम|நாளை|இன்று|காலை|மாலை|மதியம்)")
NOT_THEN = re.compile(rf"\b(?:not|except|other than)\s+(?:in\s+the\s+|on\s+|possible\s+)?{_WHEN_WORD}"
                      rf"|{_WHEN_WORD}\s+(?:is\s+)?not\s+(?:possible|good|ok|okay|available|working)"
                      rf"|\b(?:can't|cannot|cant|won't)\s+(?:do\s+|make\s+it\s+|be\s+(?:there|home)\s+)?{_WHEN_WORD}"
                      rf"|{_WHEN_WORD}\s*(?:ko\s+)?(?:{_NEG})")
# Clauses about the failed attempt, or about when the customer is out. Their times are not requests.
PAST = _p(r"\b(yesterday|was|were|came|called|missed|tha|thi|the|aaya|aaye|gaya|gayi)\b", r"था|थी|आया|आए|गया", r"இருந்தேன்|வந்தார்|வரவில்லை|நேற்று")
AWAY = _p(r"\b(i am|i'm|im|i will be|i'll be|will be)\s+(\w+\s+)?(out|away|busy|travelling|traveling|at (the )?office|at work|not (home|there|available))\b",
          r"\b(not (at )?(home|available)|unavailable|out of (town|station))\b", r"\bbahar (hoon|hun|hu|rahunga|rahungi)\b", r"\bghar (pe|par) nahi (hoon|hun|hu|rahunga|rahungi)\b",
          r"घर पर नहीं (हूँ|हूं|रहूँगा|रहूंगा|रहूँगी|रहूंगी)|बाहर (हूँ|हूं|रहूँगा)", r"வீட்டில் (இல்லை|இருக்க மாட்டேன்)|வெளியே")
CLAUSE = re.compile(r"[.,;!?\n।]+|\b(?:but|and|aur|lekin|magar|par|so|isliye)\b|(?<=\s)(?:और|लेकिन|मगर|इसलिए|ஆனால்|எனவே)(?=\s)")
CORRECTION = _p(r"\b(no|actually|instead|sorry|rather|make it|change|nahi|balki|badal\w*)\b", r"नहीं|बदल|बल्कि", r"இல்லை|மாற்ற|பதிலாக")
EITHER = _p(r"\b(or|ya)\b", r"\sया\s", r"அல்லது")

ADDRESS_TOPIC = _p(r"\b(address|addres|adress|addr|pata|pincode|pin ?code|pin|landmark|house (no|number)|flat (no|number)|ghar ka number|makaan|mugavari|location)\b",
                   r"पता(?! नहीं)|पिन ?कोड|मकान|लैंडमार्क|घर का नंबर", r"முகவரி|பின் ?கோடு|வீட்டு எண்|லேண்ட்மார்க்")
SAME_ADDRESS = _p(r"\b(address|pata)\s+(is\s+)?(correct|right|sahi|same|theek)\b", r"\bsame address\b", r"पता (सही|ठीक) है", r"முகவரி சரி")

# Words that only turn up when someone is describing where they live. Such a message never goes to the model.
ADDRESS_SHAPE = _p(
    r"\b(flat|plot|door no|h\.? ?no|villa|apartments?|apts?|towers?|society|colony|nagar|road|rd|street|lane|gali|sector|block|floor|"
    r"near|opposite|opp|behind|beside|next to|atm|temple|mandir|masjid|church|mall|school|hospital|metro|station|chowk|circle|"
    r"ke (paas|samne|saamne|peeche)|gate|building|bhavan|enclave|layout|cross|main road|theru|kovil)\b",
    r"फ्लैट|फ़्लैट|प्लॉट|अपार्टमेंट|सोसाइटी|कॉलोनी|नगर|रोड|सड़क|गली|सेक्टर|मंदिर|मस्जिद|स्कूल|स्टेशन|चौक|के (पास|सामने|पीछे)|बिल्डिंग",
    r"அபார்ட்மெ|தெரு|நகர்|சாலை|ரோடு|கோயில்|கோவில்|பள்ளி|அருகில்|எதிரில்|பின்னால்|பக்கத்தில்|கட்டிடம்|பிளாட்|மாடி")
# The surest sign of one: a dwelling with its number.
DWELLING = _p(r"\b(flat|plot|house|villa|door|h\.?)\s*(no\.?|number)?\s*[a-z]?-?\d+", r"(फ्लैट|फ़्लैट|मकान|प्लॉट)\s*(नंबर|नं\.?)?\s*\d+", r"(வீட்டு எண்|பிளாட்|எண்)\s*\d+")

NOTES = {
    "Call before coming": _p(r"\bcall (me )?(before|first|when)\b", r"\b(aane se )?pehle call\b", r"\bcall kar(ke|ke hi|na)\b", r"(आने से )?पहले (कॉल|फोन|फ़ोन)|(कॉल|फोन|फ़ोन) करके", r"வருவதற்கு முன்|கால் பண்ணி"),
    "Leave with neighbour": _p(r"\b(neighbou?r|padosi)\w*\b", r"पड़ोसी|पडोसी", r"பக்கத்து வீட்"),
    "Leave with security": _p(r"\b(security|guard|watchman|reception)\b", r"गार्ड|सिक्योरिटी|चौकीदार", r"செக்யூரிட்டி|வாட்ச்மேன்"),
    "Someone else will receive": _p(r"\bmy (brother|sister|mother|father|wife|husband|son|daughter|mom|dad|roommate|friend) (will|can)\b", r"\b(bhai|behen|mummy|papa|biwi|patni) (ghar|le|honge|hoga|hogi)\w*", r"(भाई|बहन|मम्मी|पापा|पत्नी) (घर|ले)"),
}
