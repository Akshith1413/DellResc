"""Everything the agent can say.

There are two doors. `say` covers questions and courtesies. `commit` covers statements that something has
been done, and it takes a Receipt: the date in "you're booked for Monday" is read from the TMS's record,
not from what we meant to do. A template that sounds like a commitment is refused by `say`.
"""
from datetime import date

from .ledger import Receipt

LANGUAGES = ("en", "hinglish", "hi", "ta")

DAYS = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "hi": ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"],
    "ta": ["திங்கள்", "செவ்வாய்", "புதன்", "வியாழன்", "வெள்ளி", "சனி", "ஞாயிறு"],
}
MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    "hi": ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
    "ta": ["ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"],
}
SLOTS = {
    "en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
    "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
    "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
    "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
}


def day_name(day: date, language: str) -> str:
    base = language if language in DAYS else "en"
    return f"{DAYS[base][day.weekday()]}, {day.day} {MONTHS[base][day.month - 1]}"


def slot_name(slot: str, language: str) -> str:
    return SLOTS[language][slot]


# key: (English, Hinglish, Hindi, Tamil)
SAY = {
    "hello": (
        "Hi, this is the delivery desk for {brand}, about your order ({item}, tracking ending {tail}).",
        "Hi, hum {brand} ki delivery desk se hain, aapke order ke baare mein ({item}, tracking {tail}).",
        "नमस्ते, हम {brand} की डिलीवरी डेस्क से हैं, आपके ऑर्डर के बारे में ({item}, ट्रैकिंग {tail})।",
        "வணக்கம், {brand} டெலிவரி குழுவிலிருந்து, உங்கள் ஆர்டர் பற்றி ({item}, டிராக்கிங் {tail})."),
    "stop_line": (
        "Reply STOP to get no more messages.",
        "Aur messages nahi chahiye toh STOP likhein.",
        "और मैसेज नहीं चाहिए तो STOP लिखें।",
        "மேலும் செய்திகள் வேண்டாம் என்றால் STOP என்று அனுப்பவும்."),
    "open_not_reachable": (
        "Our courier could not reach you for the delivery. Which day and time should we come? We can do morning, afternoon or evening.",
        "Courier delivery ke liye aap tak nahi pahunch paya. Kis din aur kis time aayein? Subah, dopahar ya shaam ho sakta hai.",
        "कूरियर डिलीवरी के लिए आप तक नहीं पहुँच पाया। किस दिन और किस समय आएँ? सुबह, दोपहर या शाम हो सकता है।",
        "டெலிவரிக்காக கூரியர் உங்களைத் தொடர்பு கொள்ள முடியவில்லை. எந்த நாள், எந்த நேரம் வரலாம்? காலை, மதியம் அல்லது மாலை."),
    "open_address": (
        "Our courier could not find the address. Please send the full address with house number, a landmark and the pincode.",
        "Courier ko address nahi mila. Poora address bhejiye: ghar ka number, landmark aur pincode ke saath.",
        "कूरियर को पता नहीं मिला। कृपया पूरा पता भेजें: मकान नंबर, लैंडमार्क और पिनकोड के साथ।",
        "கூரியரால் முகவரியைக் கண்டுபிடிக்க முடியவில்லை. வீட்டு எண், அடையாள இடம், பின்கோடு சேர்த்து முழு முகவரியை அனுப்புங்கள்."),
    "open_future": (
        "We understand you wanted the delivery later. Which day and time suits you? We can do morning, afternoon or evening.",
        "Aapne delivery baad mein maangi thi. Kaunsa din aur time theek rahega? Subah, dopahar ya shaam.",
        "आपने डिलीवरी बाद में माँगी थी। कौन सा दिन और समय ठीक रहेगा? सुबह, दोपहर या शाम।",
        "பிறகு டெலிவரி வேண்டும் என்று கேட்டிருந்தீர்கள். எந்த நாள், எந்த நேரம் வசதி? காலை, மதியம் அல்லது மாலை."),
    "open_cod": (
        "The cash payment could not be completed at delivery. Would you like to pay online instead, or keep cash ready for another day? Tell us which.",
        "Delivery par cash payment nahi ho paya. Aap online pay karna chahenge, ya kisi aur din cash ready rakhenge? Bataiye.",
        "डिलीवरी पर नकद भुगतान नहीं हो पाया। आप ऑनलाइन भुगतान करना चाहेंगे, या किसी और दिन नकद तैयार रखेंगे? बताइए।",
        "டெலிவரியின் போது பணம் செலுத்த முடியவில்லை. ஆன்லைனில் செலுத்த விரும்புகிறீர்களா, அல்லது வேறு நாளில் பணம் தயாராக வைப்பீர்களா?"),
    "open_refused": (
        "The courier marked this delivery as not accepted. Do you still want it? If yes, tell us a day and time. If not, we can arrange the return.",
        "Courier ne likha hai ki delivery accept nahi hui. Kya aapko order chahiye? Haan toh din aur time batayein. Nahi toh hum return kar denge.",
        "कूरियर ने लिखा है कि डिलीवरी स्वीकार नहीं हुई। क्या आपको ऑर्डर चाहिए? हाँ तो दिन और समय बताएँ। नहीं तो हम वापसी करवा देंगे।",
        "டெலிவரி ஏற்கப்படவில்லை என்று கூரியர் பதிவு செய்துள்ளார். ஆர்டர் வேண்டுமா? வேண்டும் என்றால் நாள், நேரம் சொல்லுங்கள். இல்லையென்றால் திருப்பி அனுப்ப ஏற்பாடு செய்கிறோம்."),
    "ask_when": (
        "Which day and time should we come? We deliver morning, afternoon or evening.",
        "Kis din aur kis time aayein? Subah, dopahar ya shaam.",
        "किस दिन और किस समय आएँ? सुबह, दोपहर या शाम।",
        "எந்த நாள், எந்த நேரம் வரலாம்? காலை, மதியம் அல்லது மாலை."),
    "ask_slot": (
        "{day}: would morning, afternoon or evening suit you?",
        "{day} ko kaunsa time theek rahega: subah, dopahar ya shaam?",
        "{day} को कौन सा समय ठीक रहेगा: सुबह, दोपहर या शाम?",
        "{day}: காலை, மதியம், மாலை, எது வசதி?"),
    "ask_day": (
        "Which day suits you for the {slot}? We can come on {days}.",
        "{slot} ke liye kaunsa din theek rahega? Hum {days} ko aa sakte hain.",
        "{slot} के लिए कौन सा दिन ठीक रहेगा? हम {days} को आ सकते हैं।",
        "{slot} நேரத்திற்கு எந்த நாள் வசதி? {days} வர முடியும்."),
    "no_sunday": (
        "We don't deliver on Sundays.", "Sunday ko delivery nahi hoti.", "रविवार को डिलीवरी नहीं होती।",
        "ஞாயிற்றுக்கிழமை டெலிவரி இல்லை."),
    "too_far": (
        "We can only book up to {last}.", "Hum sirf {last} tak book kar sakte hain.",
        "हम केवल {last} तक बुक कर सकते हैं।", "{last} வரை மட்டுமே பதிவு செய்ய முடியும்."),
    "slot_passed": (
        "That time has already passed for today.", "Aaj ka woh time nikal chuka hai.", "आज का वह समय निकल चुका है।",
        "இன்றைக்கு அந்த நேரம் கடந்துவிட்டது."),
    "check_reattempt": (
        "Shall I book the delivery for {day}, {slot}? Reply yes to confirm.",
        "{day}, {slot} ke liye delivery book kar doon? Confirm karne ke liye haan likhein.",
        "{day}, {slot} के लिए डिलीवरी बुक कर दूँ? पुष्टि के लिए हाँ लिखें।",
        "{day}, {slot} டெலிவரி பதிவு செய்யலாமா? உறுதி செய்ய ஆம் என்று அனுப்புங்கள்."),
    "check_address": (
        "Please check the address: {address}. Is this correct? Reply yes to save it.",
        "Address check kar lijiye: {address}. Sahi hai? Save karne ke liye haan likhein.",
        "कृपया पता जाँच लें: {address}। क्या यह सही है? सेव करने के लिए हाँ लिखें।",
        "முகவரியைச் சரிபார்க்கவும்: {address}. இது சரியா? சேமிக்க ஆம் என்று அனுப்புங்கள்."),
    "check_address_when": (
        "Please check: deliver to {address}, on {day}, {slot}. Is this correct? Reply yes to confirm.",
        "Check kar lijiye: {address} par, {day}, {slot} ko delivery. Sahi hai? Confirm ke liye haan likhein.",
        "कृपया जाँच लें: {address} पर, {day}, {slot} को डिलीवरी। क्या यह सही है? पुष्टि के लिए हाँ लिखें।",
        "சரிபார்க்கவும்: {address}, {day}, {slot} டெலிவரி. இது சரியா? உறுதி செய்ய ஆம் என்று அனுப்புங்கள்."),
    "check_prepaid": (
        "Shall I switch this order to online payment? You will get a payment link for ₹{amount}. Reply yes to confirm.",
        "Kya is order ko online payment par kar doon? Aapko ₹{amount} ka payment link milega. Confirm ke liye haan likhein.",
        "क्या इस ऑर्डर को ऑनलाइन भुगतान पर कर दूँ? आपको ₹{amount} का पेमेंट लिंक मिलेगा। पुष्टि के लिए हाँ लिखें।",
        "இந்த ஆர்டரை ஆன்லைன் கட்டணத்திற்கு மாற்றலாமா? ₹{amount} கட்டண இணைப்பு வரும். உறுதி செய்ய ஆம் என்று அனுப்புங்கள்."),
    "check_prepaid_when": (
        "Shall I switch this order to online payment (₹{amount}) and book the delivery for {day}, {slot}? Reply yes to confirm.",
        "Online payment (₹{amount}) kar doon aur delivery {day}, {slot} ke liye book kar doon? Confirm ke liye haan likhein.",
        "ऑनलाइन भुगतान (₹{amount}) कर दूँ और डिलीवरी {day}, {slot} के लिए बुक कर दूँ? पुष्टि के लिए हाँ लिखें।",
        "ஆன்லைன் கட்டணத்திற்கு (₹{amount}) மாற்றி, {day}, {slot} டெலிவரி பதிவு செய்யலாமா? உறுதி செய்ய ஆம் என்று அனுப்புங்கள்."),
    "check_rto": (
        "Understood. Shall I cancel this delivery and send the order back? Reply yes to confirm.",
        "Theek hai. Delivery cancel karke order wapas bhej doon? Confirm ke liye haan likhein.",
        "ठीक है। डिलीवरी रद्द करके ऑर्डर वापस भेज दूँ? पुष्टि के लिए हाँ लिखें।",
        "சரி. டெலிவரியை ரத்து செய்து ஆர்டரைத் திருப்பி அனுப்பலாமா? உறுதி செய்ய ஆம் என்று அனுப்புங்கள்."),
    "check_rto_household": (
        "Sorry about that. If someone at home ordered it and you want it, tell us a day to deliver. Otherwise, shall I cancel it and send it back? Reply yes to cancel.",
        "Maaf kijiye. Agar ghar mein kisi ne order kiya hai aur chahiye, toh delivery ka din batayein. Warna cancel karke wapas bhej doon? Cancel ke liye haan likhein.",
        "माफ़ कीजिए। अगर घर में किसी ने ऑर्डर किया है और चाहिए, तो डिलीवरी का दिन बताएँ। वरना रद्द करके वापस भेज दूँ? रद्द करने के लिए हाँ लिखें।",
        "மன்னிக்கவும். வீட்டில் யாராவது ஆர்டர் செய்திருந்து அது வேண்டும் என்றால் நாளைச் சொல்லுங்கள். இல்லையென்றால் ரத்து செய்து திருப்பி அனுப்பலாமா? ரத்து செய்ய ஆம் என்று அனுப்புங்கள்."),
    "ask_address": (
        "Please send the full address with house number, a landmark and the pincode.",
        "Poora address bhejiye: ghar ka number, landmark aur pincode ke saath.",
        "कृपया पूरा पता भेजें: मकान नंबर, लैंडमार्क और पिनकोड के साथ।",
        "வீட்டு எண், அடையாள இடம், பின்கோடு சேர்த்து முழு முகவரியை அனுப்புங்கள்."),
    "ask_house": (
        "What is the house or flat number, and the street or area?", "Ghar ya flat ka number aur gali ya area kya hai?",
        "मकान या फ्लैट का नंबर और गली या इलाका क्या है?", "வீடு அல்லது ஃபிளாட் எண், தெரு அல்லது பகுதி என்ன?"),
    "ask_landmark": (
        "Is there a landmark nearby, like a temple, shop or school?", "Paas mein koi landmark hai, jaise mandir, dukaan ya school?",
        "पास में कोई लैंडमार्क है, जैसे मंदिर, दुकान या स्कूल?", "அருகில் கோயில், கடை, பள்ளி போன்ற அடையாள இடம் உள்ளதா?"),
    "ask_pincode": (
        "What is the 6-digit pincode?", "6 digit ka pincode kya hai?", "6 अंकों का पिनकोड क्या है?", "6 இலக்க பின்கோடு என்ன?"),
    "bad_pincode": (
        "The pincode {pincode} doesn't look right. A pincode has 6 digits. Could you send it again?",
        "Pincode {pincode} sahi nahi lag raha. Pincode 6 digit ka hota hai. Dobara bhejenge?",
        "पिनकोड {pincode} सही नहीं लग रहा। पिनकोड 6 अंकों का होता है। कृपया दोबारा भेजें।",
        "பின்கோடு {pincode} சரியாக இல்லை. பின்கோடு 6 இலக்கங்கள் கொண்டது. மீண்டும் அனுப்புங்கள்."),
    "not_served": (
        "We don't deliver to pincode {pincode}. Do you have another address, or is the pincode different? If not, we can arrange the return.",
        "Pincode {pincode} par hamari delivery nahi hai. Koi aur address hai, ya pincode alag hai? Nahi toh return kar sakte hain.",
        "पिनकोड {pincode} पर हमारी डिलीवरी नहीं है। कोई और पता है, या पिनकोड अलग है? नहीं तो वापसी कर सकते हैं।",
        "பின்கோடு {pincode} பகுதிக்கு எங்கள் டெலிவரி இல்லை. வேறு முகவரி உள்ளதா, அல்லது பின்கோடு வேறா? இல்லையென்றால் திருப்பி அனுப்பலாம்."),
    "no_promise": (
        "I'm not able to offer discounts or refunds. I can arrange another delivery attempt or a return, whichever you prefer.",
        "Main discount ya refund nahi de sakta. Dobara delivery ya return, jo aap chahein, kar sakta hoon.",
        "मैं छूट या रिफंड नहीं दे सकता। दोबारा डिलीवरी या वापसी, जो आप चाहें, करवा सकता हूँ।",
        "தள்ளுபடி அல்லது ரீஃபண்ட் தர என்னால் முடியாது. மீண்டும் டெலிவரி அல்லது திருப்பி அனுப்புதல், எது வேண்டுமோ செய்கிறேன்."),
    "redirect": (
        "I can only help with your {brand} delivery.", "Main sirf aapki {brand} delivery mein madad kar sakta hoon.",
        "मैं केवल आपकी {brand} डिलीवरी में मदद कर सकता हूँ।", "உங்கள் {brand} டெலிவரிக்கு மட்டுமே என்னால் உதவ முடியும்."),
    "heard_dispute": (
        "Sorry about that. I have noted what you said so our team can look into it.",
        "Iske liye maaf kijiye. Aapki baat note kar li hai, hamari team ise dekhegi.",
        "इसके लिए माफ़ कीजिए। आपकी बात नोट कर ली है, हमारी टीम इसे देखेगी।",
        "இதற்கு மன்னிக்கவும். நீங்கள் சொன்னதைக் குறித்துக்கொண்டோம், எங்கள் குழு பார்க்கும்."),
    "info": (
        "This is your {brand} order: {item}, cash on delivery ₹{amount}, tracking number {awb}.",
        "Yeh aapka {brand} order hai: {item}, cash on delivery ₹{amount}, tracking number {awb}.",
        "यह आपका {brand} ऑर्डर है: {item}, कैश ऑन डिलीवरी ₹{amount}, ट्रैकिंग नंबर {awb}।",
        "இது உங்கள் {brand} ஆர்டர்: {item}, டெலிவரியில் செலுத்த வேண்டியது ₹{amount}, டிராக்கிங் எண் {awb}."),
    "close_politely": (
        "Sorry for the trouble. I won't bother you further. If you need help with this order, our support team is here: {contact}.",
        "Pareshani ke liye maaf kijiye. Ab aur pareshan nahi karenge. Madad chahiye toh hamari team se baat karein: {contact}.",
        "परेशानी के लिए माफ़ कीजिए। अब और परेशान नहीं करेंगे। मदद चाहिए तो हमारी टीम से बात करें: {contact}।",
        "சிரமத்திற்கு மன்னிக்கவும். இனி தொந்தரவு செய்ய மாட்டோம். உதவி தேவைப்பட்டால் எங்கள் குழுவைத் தொடர்பு கொள்ளுங்கள்: {contact}."),
    "opted_out": (
        "Okay, you won't get any more messages from us.", "Theek hai, ab aapko hamari taraf se koi message nahi aayega.",
        "ठीक है, अब आपको हमारी ओर से कोई मैसेज नहीं आएगा।", "சரி, இனி எங்களிடமிருந்து எந்தச் செய்தியும் வராது."),
    "handover": (
        "I'm passing this to a person on our team. They will reply here.",
        "Main yeh hamari team ke ek vyakti ko de raha hoon. Woh yahin reply karenge.",
        "मैं यह हमारी टीम के एक व्यक्ति को दे रहा हूँ। वे यहीं जवाब देंगे।",
        "இதை எங்கள் குழுவில் ஒருவரிடம் ஒப்படைக்கிறேன். அவர் இங்கேயே பதில் அளிப்பார்."),
    "holding": (
        "I've noted this and I'm still waiting for our system to confirm it. I'll message you here once it does.",
        "Maine note kar liya hai, system se confirmation ka intezaar hai. Confirm hote hi yahin bataunga.",
        "मैंने नोट कर लिया है, सिस्टम से पुष्टि का इंतज़ार है। पुष्टि होते ही यहीं बताऊँगा।",
        "குறித்துக்கொண்டேன், எங்கள் அமைப்பின் உறுதிப்படுத்தலுக்காகக் காத்திருக்கிறேன். வந்ததும் இங்கே தெரிவிக்கிறேன்."),
    "needs_approval": (
        "I've noted this. Someone on our team will check it and confirm here.",
        "Maine note kar liya hai. Hamari team check karke yahin confirm karegi.",
        "मैंने नोट कर लिया है। हमारी टीम जाँचकर यहीं पुष्टि करेगी।",
        "குறித்துக்கொண்டேன். எங்கள் குழு சரிபார்த்து இங்கே உறுதி செய்யும்."),
    "what_change": (
        "No problem. What should I change?", "Koi baat nahi. Kya badalna hai?", "कोई बात नहीं। क्या बदलना है?",
        "பரவாயில்லை. எதை மாற்ற வேண்டும்?"),
    "no_rush": (
        "No problem. Reply here with a day and time when you know. We can come on {days}.",
        "Koi baat nahi. Jab pata ho, din aur time yahin bata dein. Hum {days} ko aa sakte hain.",
        "कोई बात नहीं। जब पता हो, दिन और समय यहीं बता दें। हम {days} को आ सकते हैं।",
        "பரவாயில்லை. தெரிந்ததும் நாள், நேரத்தை இங்கே சொல்லுங்கள். {days} வர முடியும்."),
    "unclear": (
        "Sorry, I didn't understand that.", "Maaf kijiye, main samajh nahi paya.", "माफ़ कीजिए, मैं समझ नहीं पाया।",
        "மன்னிக்கவும், புரியவில்லை."),
    "thanks": ("Thank you.", "Dhanyavaad.", "धन्यवाद।", "நன்றி."),
    "reminder": (
        "A quick reminder about your {brand} order: we still need your reply to arrange the delivery. {question}",
        "Aapke {brand} order ke baare mein reminder: delivery ke liye aapka jawab chahiye. {question}",
        "आपके {brand} ऑर्डर के बारे में याद दिला रहे हैं: डिलीवरी के लिए आपका जवाब चाहिए। {question}",
        "உங்கள் {brand} ஆர்டர் பற்றிய நினைவூட்டல்: டெலிவரிக்கு உங்கள் பதில் தேவை. {question}"),
}

# Only the lines whose register really differs. Everything else is already neutral and polite.
FORMAL = {
    "hello": (
        "Hello. This is the delivery desk for {brand}, regarding your order ({item}, tracking ending {tail}).",
        "Namaskar. Hum {brand} ki delivery desk se aapke order ke vishay mein likh rahe hain ({item}, tracking {tail}).",
        "नमस्कार। हम {brand} की डिलीवरी डेस्क से आपके ऑर्डर के विषय में लिख रहे हैं ({item}, ट्रैकिंग {tail})।",
        "வணக்கம். {brand} டெலிவரி குழுவிலிருந்து உங்கள் ஆர்டர் தொடர்பாக எழுதுகிறோம் ({item}, டிராக்கிங் {tail})."),
    "what_change": (
        "Certainly. Please tell us what should be changed.", "Zaroor. Kripya batayein ki kya badalna hai.",
        "ज़रूर। कृपया बताएँ कि क्या बदलना है।", "நிச்சயமாக. எதை மாற்ற வேண்டும் என்று தெரிவிக்கவும்."),
    "thanks": ("Thank you for your reply.", "Aapke jawab ke liye dhanyavaad.", "आपके उत्तर के लिए धन्यवाद।", "உங்கள் பதிலுக்கு நன்றி."),
}

COMMIT = {
    "reattempt": (
        "Done. Your delivery is booked for {day}, {slot}.", "Ho gaya. Aapki delivery {day}, {slot} ke liye book hai.",
        "हो गया। आपकी डिलीवरी {day}, {slot} के लिए बुक है।", "முடிந்தது. உங்கள் டெலிவரி {day}, {slot} பதிவாகியுள்ளது."),
    "address": (
        "Your address is saved: {address}.", "Aapka address save ho gaya: {address}.", "आपका पता सेव हो गया: {address}।",
        "உங்கள் முகவரி சேமிக்கப்பட்டது: {address}."),
    "prepaid": (
        "Your order is switched to online payment. Pay here: {link}", "Aapka order online payment par ho gaya. Yahan pay karein: {link}",
        "आपका ऑर्डर ऑनलाइन भुगतान पर हो गया। यहाँ भुगतान करें: {link}", "உங்கள் ஆர்டர் ஆன்லைன் கட்டணத்திற்கு மாற்றப்பட்டது. இங்கே செலுத்துங்கள்: {link}"),
    "rto": (
        "Done. The delivery is cancelled and the order will go back. You don't need to do anything.",
        "Ho gaya. Delivery cancel ho gayi hai aur order wapas chala jayega. Aapko kuch nahi karna.",
        "हो गया। डिलीवरी रद्द हो गई है और ऑर्डर वापस चला जाएगा। आपको कुछ नहीं करना।",
        "முடிந்தது. டெலிவரி ரத்து செய்யப்பட்டது, ஆர்டர் திரும்பிச் செல்லும். நீங்கள் எதுவும் செய்ய வேண்டாம்."),
}
OPENING = {"CUSTOMER_NOT_REACHABLE": "open_not_reachable", "ADDRESS_ISSUE": "open_address",
           "FUTURE_DELIVERY_REQUESTED": "open_future", "COD_NOT_READY": "open_cod",
           "CUSTOMER_REFUSED": "open_refused"}


def say(key: str, language: str, tone: str = "friendly", **values) -> str:
    if key in COMMIT:
        raise TypeError(f"'{key}' states a result. Use commit() with a receipt.")
    table = FORMAL if tone == "formal" and key in FORMAL else SAY
    return table[key][LANGUAGES.index(language)].format(**values)


def commit(receipt: Receipt, language: str) -> str:
    if not isinstance(receipt, Receipt):
        raise TypeError("A commitment needs a receipt from the ledger.")
    record, values = receipt.record, {}
    if receipt.action == "reattempt":
        booked = record["next_attempt"]
        values = {"day": day_name(date.fromisoformat(booked["date"]), language),
                  "slot": slot_name(booked["slot"], language)}
    elif receipt.action == "address":
        values = {"address": address_line(record["address"])}
    elif receipt.action == "prepaid":
        values = {"link": record.get("payment_link") or ""}
    return COMMIT[receipt.action][LANGUAGES.index(language)].format(**values).rstrip(" :")


def address_line(address: dict) -> str:
    near = address.get("landmark")
    parts = [address.get("line1"), f"({near})" if near else "", address.get("city"), address.get("pincode")]
    return ", ".join(p for p in parts if p).replace(", (", " (")
