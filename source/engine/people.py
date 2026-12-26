# -*- coding: utf-8 -*-
"""האנשים שבתמונות: לכל גבר ולכל ילד יש כיסוי ראש כלשהו, מכיפה ועד תרבוש (אפשר לכבות ב"לוגו ופרטים"),
וכשלא מדובר בדמות מסוימת אלה אנשים רגילים מהציבור הכללי, בלבוש צנוע של יום יום.
הכלל על כיסוי הראש לא חל על גויים (פרעה, מצרים, רומאים): הלבוש שלהם הוא לפי העניין, ולא מוסיפים להם כלום.
במאגרים כיסוי הראש כתוב בסוגריים מרובעים, צמוד לאדם עצמו: כלי שמצייר מקיים מה שכתוב ליד האדם, ונוטה להתעלם ממשפט כללי בסוף."""
import re

import brand

EVERY = "Every %sman and boy in the picture has his head covered"          # %s = "Hebrew " או "Jewish " בתמונה שיש בה גם גויים
DONE = re.compile(r"\bEvery (?:Hebrew |Jewish )?man and boy in the picture has his head covered\b")

# ---------- מי נמצא בתמונה ----------
_NAMES = "moses|aaron|abraham|isaac|jacob|joseph|benjamin|ephraim|manasseh|nachshon|hur|joshua|noah|david|solomon|samuel|saul|mordecha?i|mordecai|elijah|elisha|jonah|gideon|samson"
_MALE = "father|dad|grandfather|grandpa|son|grandson|brother|husband|uncle|king|prince|priest|rabbi|shepherd|boy|groom|bridegroom"
_JOBS = "crafts|fisher|sales|business|police|fire|post|repair|work|noble|gentle"
_ANY = ("soldier|fighter|driver|runner|hiker|climber|cyclist|rider|baker|carpenter|labou?rer|worker|employer|teacher|pupil|student|neighbou?r|friend|passenger|travell?er|tourist|visitor|farmer|gardener|builder|"
        "musician|singer|dancer|guest|customer|resident|owner|merchant|vendor|shopkeeper|doctor|officer|sailor|captain|pilot|stranger|worshipper|teenager|toddler|figure|silhouette")
MAN = re.compile(r"\b(?:man|(?:%s)man|kohen|%s|%s)\b" % (_JOBS, _MALE, _NAMES), re.I)
MEN = re.compile(r"\b(?:men|(?:%s)men|kohanim|(?:%s)s)\b" % (_JOBS, _MALE), re.I)
ONE = re.compile(r"\b(?:%s|child|person|someone)\b" % _ANY, re.I)                    # אולי גבר ואולי אישה
SOME = re.compile(r"\b(?:(?:%s)s|children|people|crowds?|multitude|famil(?:y|ies)|couple|slaves|egyptians|israelites|hebrews|jews)\b" % _ANY, re.I)
HE = re.compile(r"\b(?:he|him|himself)\b", re.I)                                     # "his" לא נספר: הוא נאמר גם על יד לבדה
SHE = re.compile(r"\b(?:she|her|herself|wom[ae]n|girls?|lady|ladies|bride|queen|mothers?|mom|grandmothers?|grandma|daughters?|granddaughters?|wife|wives|sisters?|aunt|nurse|midwives|sarah|miriam)\b", re.I)
_PERSON = "(?:m[ae]n|(?:%s)m[ae]n|(?:%s|%s)s?|child|children|people)" % (_JOBS, _MALE, _ANY)
_PART = "(?:hands?|fingers?|arms?|palms?|feet|foot|legs?|shoes|boots|footprints|shadows?)"
# מה שנראה כמו אדם ואינו אדם שרואים את ראשו: יד של מישהו, מקל של רועה, קבר של, רכבת נוסעים, דמויות זעירות, וכל מה שכתוב עליו "בלי"
_HIDDEN = [re.compile(r"\b(?:no|not|without|never|nor)\b[^.,;]*", re.I),
           re.compile(r"\b(?:star|shield|city|tower|citadel|tomb|house|throne|kingdom|days|time|psalms?|book|cup|chair) of (?:king |the prophet )?(?:david|solomon|samuel|saul|elijah|jonah)\b|"
                      r"\bshepherd's (?:staff|crook|stick|robes?|cloak|clothes)\b|\bdaughter of pharaoh\b|\bflocks of the hebrews\b|\(kohen gadol\)|\btiny \w+|\b(?:car|engine) hood\b|\ba couple of\b|\bman-?made\b|"
                      r"\bking[- ]size\b|\bgerman shepherds?\b|\b(?:bottle|mushroom|ice|snow|pen|gas|lens) caps?\b|\bfamily (?:kitchen|home|house|room|car|photos?|photo album|album|table)\b|"
                      r"\bfamil(?:y|ies) of (?!(?:two|three|four|five|six|seven|eight|nine|ten|\d+|people|immigrants|%s)\b)(?:[\w-]+\s+)?[\w-]+" % _NAMES, re.I),
           re.compile(r"\b%s\s+(?=(?:train|car|seat|plane|jet|bus|ship|boat|room|house|desk|table|chair|cent(?:er|re)|service|market|hats?|caps?|helmets?|uniforms?|clothes|shoes|boots|tools?|bags?|cards?|area|door|"
                      r"entrance|robes?|staff|crook|stick|cloak|bee|scout)\b)" % _PERSON, re.I),
           re.compile(r"(?:^|\b(?:view|shot|close-?up|detail) of\s+)(?:[\w-]+\s+){0,3}%s of\s+(?:[\w-]+\s+){0,3}?%s\b" % (_PART, _PERSON), re.I),
           re.compile(r"\b[\w-]+['’]s\b(?!\s+(?:[\w-]+\s+){0,2}(?:face|head|shoulders?|back|profile|silhouette|figure|eyes?|cheeks?|smile|reflection)\b)|\b[\w-]+s['’](?=\s+(?:[\w-]+\s+){0,2}%s\b)" % _PART, re.I),
           re.compile(r"\b[A-Z][a-z]+(?=(?:[:,]| as) an? )"),                        # "Moses: a dignified man" הוא אדם אחד
           re.compile(r"\b(?:brother|son|father|grandson|uncle|king)s?\s+(?=[A-Z][a-z])"),          # וכך גם "his brother Benjamin"
           re.compile(r"(?<=King )(?:David|Solomon|Saul)\b")]
_HELD = re.compile(r"\b(?:%s|%s)['’]s\s+(?:[\w-]+\s+){0,2}(?:hands?|arms?|fingers?|neck|lap)\b" % (_MALE, _ANY), re.I)          # "מחזיק ביד של בנו": גם את הבן רואים
# אחרי המילים האלה אפשר לומר "wearing" צמוד לאדם. אחרת זה משפט בפני עצמו
_AFTER = re.compile(r"\s*(?:$|[,.;:)]|(?:\s(?:\w+ly|still|alone)(?=\s))?\s(?:\w+ing|in|on|at|with|by|from|near|next|beside|behind|before|under|over|inside|outside|against|across|who|whose|and|seen|wrapped|dressed|lost|seated|asleep)\b)", re.I)

# ---------- מה יש לו על הראש ----------
COVER = re.compile(r"\b(?:kipp(?:ah|a|ot|as|ahs)|yarmulkes?|skull ?caps?|hats?|caps?|berets?|beanies?|turban(?:s|ed)?|tarboosh(?:es)?|fez(?:zes)?|helmets?|keffiyehs?|hoods?|hooded|"
                   r"head ?(?:cloths?|wraps?|coverings?|dress(?:es)?|scarf|scarves|gear)|covered heads?|heads? covered|over (?:his|their) heads?)\b", re.I)
_MANY = re.compile(r"(?:kippot|kippas|kippahs|yarmulkes|hats|caps|berets|beanies|turbans|tarbooshes|fezzes|helmets|keffiyehs|hoods|cloths|wraps|coverings|dresses|scarves|gear|heads|heads covered)$", re.I)
# גויים: שם של אדם, בני עם אחר, או תפקיד אצלם ("Roman soldiers", "the king of Persia"), יחד עם מה שכתוב שיש להם על הראש
_PAST = "pharaoh|potiphar|haman|ahasuerus|achashverosh|bilam|balaam|balak|laban|nimrod|abimelech|goliath|sisera|sennacherib|nebuchadnezzar|belshazzar|antiochus|titus|vespasian|taskmasters?|centurions?|legionnaires?|gladiators?"
_THEN = "egyptian|philistine|canaanite|hittite|midianite|moabite|ammonite|amalekite|edomite|aramean|babylonian|chaldean|assyrian|persian|greek|hellenist|seleucid|roman|byzantine|crusader"
_NOW = "cossack|tsarist|czarist|soviet|nazi|arab|bedouin|druze|muslim|pagan|heathen|gentile|non-?jew(?:ish)?"
_ROLE = r"(?:%s|wom[ae]n|girls?|guards?|officials?|servants?|warriors?|nobles?|slaves?|crowds?|famil(?:y|ies)|arm(?:y|ies)|emperors?|generals?|governors?|princess(?:es)?|magicians?|peasants?|villagers?|traders?)" % _PERSON
GENTILE = re.compile(r"\b(?:{past}|(?:{then}|{now})s|(?:{then}|{now})\s+(?:(?!{stop})[\w-]+\s+)*?{role}|"
                     r"(?:russian|german|polish|ukrainian|austrian|turkish|british)\s+(?:(?!{stop})[\w-]+\s+)*?(?:soldiers?|officers?|guards?|police\w*|noble\w*|peasants?|villagers?|generals?|landowners?)|"
                     r"(?:an?|the|one|another|two|three)\s+(?:{then}|{now})(?=\s*(?:$|[,.;]|(?:(?!build|paint|cloth|wedd)\w\w+ing|in|on|at|with|who|and|is|beside|behind|near|stands?|sits?|walks?)\b))|"
                     r"(?:{role}|rulers?)\s+of\s+(?:ancient\s+)?(?:egypt|persia|babylon|assyria|greece|rome|moab|midian|aram|nineveh|sodom|(?:the|all|other|many|seventy)\s+nations))\b"
                     r"(?:\s+(?:in|with|wearing)\s+(?:(?!and\b|before\b|beside\b|while\b|on\b|at\b)[\w-]+\s+)*?{cover})?".format(
                         past=_PAST, then=_THEN, now=_NOW, role=_ROLE, cover=COVER.pattern,
                         stop=r"jew|hebrew|israel|(?:with|and|or|in|on|at|of|where|while|as|before|behind|near|by|the|an?|to|from|full|is|are)\b"), re.I)
OLD = re.compile(r"\b(?:biblical|robes?|tunics?|egypt\w*|israelites?|hebrews|hebrew (?:man|men|slaves?|famil\w+|women|shepherds?)|tabernacle|shepherds?|mesopotamia\w*|canaan\w*|mount sinai|"
                 r"ancient (?:israel|near east|times|world|king\w*|palace|temple|clothes|clothing)|%s|%s|(?:%s)(?:s|\s+%s))\b" % (_NAMES, _PAST, _THEN, _ROLE), re.I)
FIGURE = re.compile(r"\b(?:hasid\w*|chass?id\w*|rabbis?|kohen|kohanim|priests?|kings?|princes?|soldiers?|uniforms?|costumes?)\b", re.I)
# (מה רואים, לאחד, לכמה). הראשון שמתאים קובע
KINDS = [(re.compile(rx, re.I | re.S), one, some) for rx, one, some in (
    (r"\b(?:kings?|princes?)\b", "a cloth turban with a narrow gold crown", "cloth turbans"),
    (OLD.pattern, "a simple cloth turban", "cloth turbans and head wraps"),
    (r"\b(?:wedding|groom|bridegroom|chuppah|huppah|bar mitzvah)\b", "a kippah", "kippot"),
    (r"\b(?:swim\w*|diving|divers?|surf(?:er|ers|ing))\b", "a swimming cap", "swimming caps"),
    (r"\b(?:rain\w*|umbrella|storm\w*)\b", "a rain jacket with the hood up", "rain jackets with the hoods up"),
    (r"\b(?:winter\w*|snow\w*|frost\w*|freezing|icy|cold (?:\w+ )?(?:street|night|morning|day|wind|air|evening))\b", "a warm wool hat", "warm wool hats"),
    (r"\b(?:runners?|jogg\w+|marathon|finish line|starting line|gym|sports?|football|basketball)\b", "a sports cap", "sports caps"),
    (r"\b(?:bicycles?|bikes?|cycl\w+|motorcycles?|climbing (?:wall|rope|gear)|climbers?|scaffold\w*|construction|firem[ae]n|firefighters?|miners?)\b", "a helmet", "helmets"),
    (r"\b(?:bakers?|bakery|dough|chefs?)\b", "a white baker's cap", "white baker's caps"),
    (r"\b(?:soldiers?|army|military)\b", "a beret", "berets"),
    (r"\b(?:pray\w*|synagogue|torah|psalms|stud(?:y|ying|ies)|shabbat|home|house|kitchen|living room|bed\w*|table|office|desk|hospital|classroom|books?|mirror)\b", "a small knitted kippah", "small knitted kippot"),
    (r"\b(?:sun|sunny|fields?|gardens?|hik\w+|beach|summer|orchards?|vineyards?|farm\w*|desert)\b", "a sun hat", "sun hats"),
    ("", "a flat cap", "caps and knitted kippot"))]

_HE_MEN = re.compile(r"(?<![א-ת])[והבלכשמ]{0,2}(?:גבר|גברים|איש|אנשים|אדם|אבא|סבא|הבן|בנו|נכד|נכדו|ילד|ילדים|ילדיו|נער|נערים|בחור|בחורים|מישהו|זקן|קשיש|חייל|חיילים|נהג|שכן|שכנים|חבר|חברים|אחיו|אחים|נגר|אופה|רועה|"
                     r"פועלים|מורה|תלמיד|תלמידים|מתפלל|מתפללים|קהל|משפחה|משפחות|רופא|סוחר|גנן|קצין|שוטר|כבאי|מלצר|אורח|אורחים|נוסעים|תיירים|לקוח|חתן|מלך|בני ישראל|עם ישראל|משה|אהרן|אהרון|אברהם|יצחק|יעקב|יוסף|נחשון|מרדכי|יהודים)(?![א-ת])")
_HE_GENTILE = re.compile(r"(?<![א-ת])(?:[והבלכשמ]{0,2}(?:פרעה|פוטיפר|אחשוורוש|בלעם|נמרוד|גלית|סיסרא|סנחריב|נבוכדנצר|אנטיוכוס|טיטוס|גויים|גוי|פלשתים|רומאים|קוזקים|נאצים|מלך (?:מצרים|פרס|בבל|אשור|יוון|רומי|מואב))|"
                         r"[א-ת]+ ה?(?:מצרי|מצרים|מצריים|רומאי|רומאים|רומי|רומיים|יווני|יוונים|יווניים|פרסי|פרסים|פרסיים|בבלי|בבלים|פלשתי|פלשתים|ערבי|ערבים|נאצי|נאצים|גרמני|גרמנים|רוסי|רוסים|גוי|גויים|(?:ש?לא[- ])יהודי(?:ם)?))(?![א-ת])")
_HE_HAND = re.compile(r"(?<![א-ת])(?:[והבלכשמ]{0,2}(?:יד|ידיים|ידי|ידיו|כף יד|כפות ידיים|אצבע|אצבעות|רגליים|רגלי|נעליים|נעלי)\s+(?:של\s+)?|(?<!פנים )של\s+)[א-ת]+")          # יד של אדם, הכתר של המלך: לא רואים ראש
_HE_COVER = re.compile(r"כיפה|כיפות|כובע|מצנפת|טורבן|תרבוש|קסקט|קסדה|קסדות|כומתה|כומתות|ברדס|כיסוי ראש|כיסויי ראש|על ראשו|על ראשם|על הראש")


def on():
    return bool(brand.get("hats"))


def _seen(t):
    """אותו טקסט באותו אורך, ורווחים במקום מה שלא באמת רואים."""
    for rx in _HIDDEN:
        t = rx.sub(lambda m: " " * len(m.group(0)), t)
    return t


def _ours(s):
    """אותו טקסט באותו אורך, בלי הגויים: הכלל לא חל עליהם."""
    return GENTILE.sub(lambda m: " " * len(m.group(0)), s)


def _whose(s):
    """על מי מדובר כשהכלל נכתב במשפט כללי. בתמונה בלי גויים אין צורך לפרט."""
    return "" if not GENTILE.search(s) else "Hebrew " if OLD.search(s) else "Jewish "


def _who(s):
    """(אנשים בודדים, קבוצות): [(איפה המילה נגמרת, המילה)]. מי שאולי אישה לא נספר לבדו בתמונה שיש בה אישה."""
    def got(*rx):
        out = {}
        for m in sorted((m for r in rx for m in r.finditer(s)), key=lambda m: m.start()):
            w = m.group(0).lower()
            if re.search(r"\b(?:another|second|other)\s+(?:[\w-]+\s+){0,2}$", s[:m.start()], re.I):          # "איש ליד איש אחר"
                w += " 2"
            out.setdefault(w, m.end())
        return [(e, w) for w, e in out.items()]
    return got(MAN) if SHE.search(s) else got(MAN, ONE), got(MEN, SOME)


def men(text):
    """רואים כאן גבר או ילד."""
    s = _seen(text)
    return any(_who(s)) or bool(HE.search(s))


def plain(text):
    """רואים כאן אנשים של היום, ולא דמות מסוימת."""
    s = _seen(text)
    return (men(text) or bool(SHE.search(s))) and not OLD.search(s) and not FIGURE.search(s) and not GENTILE.search(s)


def check(text):
    """מה בודקים בתמונה מוכנה: all = לכל גבר יש כיסוי ראש. ours = יש בה גם גויים, ובודקים רק את היהודים. ריק = הכלל לא נוגע לה."""
    s = _seen(text)
    return "" if not on() else "all" if not GENTILE.search(s) else "ours" if any(_who(_ours(s))) else ""


def hat(text, many=False):
    """כיסוי ראש שמתאים למקום, למזג האוויר ולתקופה. מלך של גויים שבתמונה לא קובע מה לובש היהודי שלידו, אבל התקופה שלו כן."""
    s = _seen(text)
    s = _ours(s) + (" robes" if OLD.search(s) else "")
    return next(some if many else one for rx, one, some in KINDS if rx.search(s))


def _more(t, x):
    return "%s. %s." % (t.rstrip(". "), x)


def _he_men(t):
    return bool(_HE_MEN.search(_HE_HAND.sub(" ", t)))


def _cover(t):
    """תיאור באנגלית, ועליו כיסוי ראש ליהודי שלא נכתב לו."""
    s, whose = _seen(t), _whose(_seen(t))
    own = _ours(s)
    one, some = _who(own)
    have = [m.group(0) for m in COVER.finditer(own)]
    if not one and not some:                                   # "he" ליד גוי הוא הגוי עצמו
        return _more(t, "He wears %s" % hat(t)) if HE.search(s) and not have and not whose else t
    n = len(one) + 2 * len(some) + len(_HELD.findall(t))
    if len(have) >= n or any(_MANY.search(h) for h in have):
        return t
    if have:                                                   # לאחד יש, ועל השאר לא נאמר
        return _more(t, EVERY % whose)
    if n > 1:
        return _more(t, "The %smen and boys wear %s" % (whose, hat(t, True)))
    at = one[0][0]
    if not _AFTER.match(t[at:]):                               # "The man's face", "An old man walks"
        return _more(t, "%s wears %s" % ("The %sman" % whose if whose else "He", hat(t)))
    return "%s wearing %s%s" % (t[:at], hat(t), t[at:])


def dress(text, said=""):
    """התיאור כפי שהוא נשלח לציור: עם כיסוי הראש שכתוב בו, ואם לא נכתב – עם אחד שמתאים. כשהאפשרות כבויה, בלי מה שבסוגריים.
    said = המשפט העברי שהתיאור תורגם ממנו: באנגלית אין הבדל בין חייל לחיילת."""
    yes = on()
    t = re.sub(r"\s*\[([^\[\]]*)\]", lambda m: m.group(0) if not COVER.search(m.group(1)) else m.group(0).replace("[", "").replace("]", "") if yes else "", text or "")
    t = re.sub(r"\s+([,.;:])", r"\1", re.sub(r"[ \t]{2,}", " ", t)).strip()
    if not yes or not t or DONE.search(t):
        return t
    if re.search("[א-ת]", t):
        own = _HE_GENTILE.sub(" ", t)
        return _more(t, EVERY % ("" if own == t else "Jewish ")) if _he_men(own) and not _HE_COVER.search(own) else t
    new, own = _cover(t), _HE_GENTILE.sub(" ", said)
    return _more(t, EVERY % (_whose(_seen(t)) or ("" if own == said else "Jewish "))) if new == t and _he_men(own) and not COVER.search(_ours(_seen(t))) else new
