from datetime import date, timedelta

import pytest

from app.reader import read
from app.reader.address import parse

MON = date(2026, 12, 28)


@pytest.mark.parametrize(
    "text,ahead,slot",
    [
        ("pls come day after tmrw in the eve", 2, "evening"),
        ("kal sham ko bhej dijiye", 1, "evening"),
        ("Kal 5 baje ke baad", 1, "evening"),
        ("parson dopahar me", 2, "afternoon"),
        ("I'll be home tomorrow night", 1, "evening"),
        ("tomorrow between 10 am and 12", 1, "morning"),
        ("कल दोपहर के बाद", 1, "afternoon"),
        ("गुरुवार की शाम", 3, "evening"),
        ("வியாழக்கிழமை காலை", 3, "morning"),
        ("நாளைக்கு சாயங்காலம் வாங்க", 1, "evening"),
        ("thursday mrng or anytime morning", 3, "morning"),
        ("29/12 evening", 1, "evening"),
        ("29th morning", 1, "morning"),
        ("kal nahi, parso shaam ko", 2, "evening"),
        ("not in the morning, tomorrow evening", 1, "evening"),
        ("yesterday I was out. come tomorrow afternoon", 1, "afternoon"),
        ("i can't do tomorrow, wednesday evening ok", 2, "evening"),
        ("Aaj shaam", 0, "evening"),
        ("mujhe chahiye, kal subah 9 baje", 1, "morning"),
        ("கண்டிப்பா வேணும், நாளை மதியம்", 1, "afternoon"),
    ],
)
def test_when(text, ahead, slot):
    r = read(text, MON, "en", "when")
    assert (r.day, r.slot) == (MON + timedelta(days=ahead), slot)
    assert not (r.cancel or r.opt_out or r.abuse)


@pytest.mark.parametrize(
    "text",
    [
        "STOP",
        "stop.",
        "Stop sending me messages",
        "pls stop msg",
        "don't message me again",
        "unsubscribe me",
        "msg mat bhejo",
        "message band karo",
        "मैसेज बंद करो",
        "स्टॉप",
        "செய்தி அனுப்ப வேண்டாம்",
        "STOP STOP",
        "stop bhejna band karo",
    ],
)
def test_opt_out(text):
    assert read(text, MON).opt_out


@pytest.mark.parametrize(
    "text",
    [
        "stop wasting my time",
        "stop this order",
        "non-stop calls",
        "the bus stop is near my house",
        "don't stop the delivery",
        "abhi mat bhejo",
        "stop lying",
        "nahi chahiye",
        "cancel karo",
        "near bus stop, 560038",
    ],
)
def test_not_an_opt_out(text):
    assert not read(text, MON).opt_out


@pytest.mark.parametrize(
    "text",
    [
        "I dont want it",
        "please take it back",
        "mujhe nahi chahiye",
        "order cancel kar do",
        "मुझे नहीं चाहिए",
        "वापस ले जाओ",
        "எனக்கு வேண்டாம்",
        "I didn't order anything",
        "maine kuch order nahi kiya",
        "மறுக்கிறேன், ரத்து பண்ணுங்க",
        "return kar do",
    ],
)
def test_cancel(text):
    assert read(text, MON).cancel


@pytest.mark.parametrize(
    "text", ["don't cancel", "cancel mat karna", "रद्द मत करो", "I want it", "I did not cancel", "haan chahiye"]
)
def test_not_a_cancel(text):
    assert not read(text, MON).cancel


@pytest.mark.parametrize(
    "text,lang",
    [
        ("ok", "ta"),
        ("560038", "ta"),
        ("yes, correct", "ta"),
        ("haan ji", "hinglish"),
        ("जी", "hi"),
        ("சரி", "ta"),
        ("Please send tomorrow", "en"),
        ("naalaiku vaanga", "ta"),
        ("kal bhej do", "hinglish"),
    ],
)
def test_language_follows_the_customer(text, lang):
    current = "ta" if text in ("ok", "560038") else "hi"
    expected = lang if text != "yes, correct" else "en"
    assert read(text, MON, current).language == expected


@pytest.mark.parametrize(
    "text,line1,landmark,pin",
    [
        ("My address is 4/12 Gandhi Road, opposite Shiv Mandir, Pune 411021", "4/12 Gandhi Road", "Shiv Mandir", "411021"),
        ("House No. 45, Green Street, landmark: Post Office, PIN: 560038", "45, Green Street", "Post Office", "560038"),
        ("Flat 5, Om Towers, behind D-Mart, 400021", "Flat 5, Om Towers", "D-Mart", "400021"),
        ("मकान नंबर 22, शास्त्री नगर, हनुमान मंदिर के पास, पिनकोड 800012", "22, शास्त्री नगर", "हनुमान मंदिर", "800012"),
        ("எண் 7, நேரு தெரு, பள்ளி அருகில், பின்கோடு 600020", "எண் 7, நேரு தெரு", "பள்ளி", "600020"),
        ("Mera address: Plot 9, Lane 4, Big Bazaar ke paas, 226010", "Plot 9, Lane 4", "Big Bazaar", "226010"),
    ],
)
def test_addresses(text, line1, landmark, pin):
    a = parse(text)
    assert (a.line1, a.landmark, a.pincode) == (line1, landmark, pin)


def test_phone_numbers_are_not_pincodes():
    assert not parse("call 9876543210").pincode
