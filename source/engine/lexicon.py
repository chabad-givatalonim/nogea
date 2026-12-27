# -*- coding: utf-8 -*-
"""אוצר מילים: האם מילה קיימת בעברית, ואילו מילים אמיתיות נשמעות כמוה.
מילה שלא קיימת ("מגלדת") היא כמעט תמיד טעות תמלול; ההצעות נבחנות אחר כך מול הקול עצמו."""
import gzip
import re
from functools import lru_cache

import numpy as np

import learn
from captions import WEAK
from common import KIT, MODELS, _first, log, read_json
from hebrew import STOP, bare, ends_sentence, norm, similar

NEAR = [set(g) for g in ("טתד", "קכגח", "עאה", "סשצז", "ובפ", "מנ")]
SOFT = set("ויאה")                       # אותיות שנשמעות מעט או נכתבות לפעמים
# מילים תקינות שחסרות באוצר המילים של המודל: פנייה לצופים, פעלים בגוף שני ומושגים חסידיים
EXTRA = ("תעקבו תעקוב תשתפו תשתף תגיבו תגיב תייגו תייג תצטרפו תרמזו תדליקו תסגרו תתפללו תחייכו תברכו תפיצו חנוכיה חנוכיות הצילני הצילו "
         "להיוושע להיחרב להיכבש להימאס תשתחרר תשתחררו תתחזקו תתפלל תתמודדו תתגברו תתרגש תתרגשו תתעקש תתעקשו תתייאש תתייאשו תתאמץ תתאמצו "
         "תתקדמו תסתובב תסתובבו תשתדלו תתבונן תתבוננו תתרכזו תתאזר תשתוק תשתקו תצעקו תצחק תחבק תחבקו תתאר תדמיין תנשום תנשמו "
         "נבקע נבקעו נעליך חותן חותנו כותונת אוהליך מולדתך ממולדתך הצובאות קטרוג מקטרג קטגור הילולא פרוכת ערופה אושפיזין סביבון סופגניה אפיקומן לוויים זלפה עמורה מתושלח בעשט רילס סקרול גוללים תזוזו פאנצר פנצר פנצרים קלטתם פספסת להתפקס נפלתם דחיינות צלופן תתכוננו אתערותא דלתתא דלעילא מזריטש מעזריטש ליאדי ליובאוויטשער פארבריינגען התוועדויות").split()
PRE = re.compile("ו?(?:ש|כש|לכש|מש)?(?:ה|ב|כ|ל|מ|מה)?")      # צירופי אותיות שימוש שקיימים בעברית ("מה+", לא "המ+")


@lru_cache(maxsize=1)
def vocab():
    """{מילה: מקום ברשימה} – המקום משקף בערך כמה המילה נפוצה."""
    out = {}
    try:
        p = _first(MODELS / "dicta-joint" / "vocab.txt", KIT / "vocab.txt.gz")
        if p.exists():
            words = (gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()).decode("utf-8").replace("\r\n", "\n").split("\n")
        else:
            v = read_json(MODELS / "dicta-joint" / "tokenizer.json")["model"]["vocab"]
            words = sorted(v, key=v.get)
        for i, w in enumerate(words):
            if w and not w.startswith(("##", "[")):
                out.setdefault(norm(w), i)
        for w in EXTRA:
            out.setdefault(norm(w), 3000)
    except Exception as e:  # noqa: BLE001
        log("vocab:", e)
    return out


def splits(n, most=3):
    """אפשרויות להפרדת אותיות השימוש: 'שמפקפק' -> ('', 'שמפקפק'), ('ש', 'מפקפק')..."""
    out = [("", n)]
    for c in range(1, most + 1):
        if len(n) - c >= 2 and PRE.fullmatch(n[:c]):
            out.append((n[:c], n[c:]))
    return out


def listed(word):
    """המילה באוצר המילים, גם עם אותיות שימוש לפניה."""
    v, n = vocab(), norm(word)
    return not v or len(n) < 3 or any(b in v for _, b in splits(n))


def mine(word):
    """מילה שאינה באוצר המילים (שם, למשל), אבל המשתמש אישר או כתב אותה בסרטון קודם."""
    return not listed(word) and any(b in learn.mine() for _, b in splits(norm(word)))


def known(word):
    return listed(word) or mine(word)


PERSON = {"", "ת", "י", "נ", "א", "ה", "ל", "לה"}


def kin(a, b):
    """אותו פועל בגוף אחר ("תשתחרר" ו"השתחרר"): סימן שהמילה נשמעה נכון, ורק לא מופיעה ברשימה."""
    return any(x[:i] in PERSON and y[:j] in PERSON and len(x) - i >= 4 and x[i:].removesuffix("ו") == y[j:].removesuffix("ו")
               for _, x in splits(norm(a)) for _, y in splits(norm(b)) for i in (1, 2) for j in (0, 1, 2))


def is_common(phrase):
    v = vocab()
    return all(norm(w) in v for w in phrase.split()) if v else True


def cost(a, b, stop=1.6):
    """מרחק בין מילים לפי צליל: החלפת ק/כ זולה, החלפת ק/ל יקרה."""
    prev = [0.0]
    for y in b:
        prev.append(prev[-1] + (0.5 if y in SOFT else 1.0))
    for x in a:
        dx = 0.5 if x in SOFT else 1.0
        cur = [prev[0] + dx]
        for j, y in enumerate(b, 1):
            s = 0.0 if x == y else (0.45 if any(x in g and y in g for g in NEAR) else 1.0)
            cur.append(min(prev[j] + dx, cur[j - 1] + (0.5 if y in SOFT else 1.0), prev[j - 1] + s))
        prev = cur
        if min(prev) > stop:
            return 9.0
    return prev[-1]


@lru_cache(maxsize=1)
def _index():
    words = [w for w in vocab() if len(w) >= 3 and all("א" <= c <= "ת" for c in w)]
    mask = np.array([sum(1 << (ord(c) - 0x5D0) for c in set(w)) for w in words], np.uint32)
    return words, mask, np.array([len(w) for w in words])


def alike(word, n=14, stop=1.6):
    """מילים אמיתיות שנשמעות דומה: [(מילה, מרחק)]. המרחק כולל גם כמה המילה נדירה."""
    if not vocab():
        return []
    words, mask, size = _index()
    out = {}
    for pre, base in splits(norm(word)):
        if len(base) < 3:
            continue
        m = sum(1 << (ord(c) - 0x5D0) for c in set(base) if "א" <= c <= "ת")
        x = mask ^ np.uint32(m)
        bits = np.zeros(len(x), np.uint8)
        for k in range(27):
            bits += ((x >> np.uint32(k)) & 1).astype(np.uint8)
        for i in np.flatnonzero((bits <= 4) & (np.abs(size - len(base)) <= 2)):
            c = cost(base, words[i], stop)
            if c <= stop:
                t = pre + words[i]
                # מילה נפוצה ובלי ערימה של אותיות שימוש ("ה+מ+גלידת") סבירה יותר
                c += 0.3 * len(pre) + 0.09 * max(0.0, np.log2(max(1, vocab()[words[i]]) / 2000.0))
                if c < out.get(t, 9):
                    out[t] = c
    me = norm(word)
    return sorted(((t, round(float(c), 2)) for t, c in out.items() if t != me), key=lambda q: q[1])[:n]


PLAIN = {norm(w) for w in STOP} | WEAK                 # "אחר כך", "דברים": מילים שלא מלמדות על הנושא


def stem(n):
    """גרעין גס של מילה: "קרים" -> "קר", כדי לזהות שהיא מאותה משפחה של מילה אחרת בסרטון."""
    for s in ("ימ", "ות", "ית", "ה", "ת", "י"):
        if n.endswith(s) and len(n) - len(s) >= 2:
            return n[:-len(s)]
    return n


def family(words):
    """הגרעינים של מילות התוכן שנאמרו בסרטון."""
    return {stem(b) for w in words for n in [norm(w)] if n and n not in PLAIN for _, b in splits(n) if len(b) >= 2 and b not in PLAIN}


FINAL = dict(zip("כמנפצ", "ךםןףץ"))


def spell(n):
    """מחזיר אות סופית לסוף המילה."""
    return n[:-1] + FINAL[n[-1]] if len(n) > 1 and n[-1] in FINAL else n


def respelled(old, new):
    """אותה מילה בכתיב אחר: "שילחו" ו"שלחו" – רק ו/י באמצע המילה השתנו."""
    a, b = norm(old), norm(new)
    return len(a) > 2 and len(b) > 2 and a[0] == b[0] and a[-1] == b[-1] and re.sub("[וי]", "", a) == re.sub("[וי]", "", b)


def dress(old, new):
    """המילה החדשה עם הפיסוק של הישנה."""
    core = bare(old)
    i = old.find(core) if core else -1
    return old[:i] + spell(new) + old[i + len(core):] if i >= 0 else spell(new)


ONE = {norm(w) for w in "אני אתה הוא היא הייתי היית היה הייתה היתה אהיה תהיה תהיי יהיה".split()}
MANY = {norm(w) for w in "אנחנו אתם אתן הם הן היינו הייתם הייתן היו נהיה תהיו יהיו".split()}
BETWEEN = {norm(w) for w in "לא כבר גם רק עוד תמיד באמת ממש פשוט".split()}


def plural(one, many):
    """"משלם" ו"משלמים", "עושה" ו"עושים", "אומרת" ו"אומרות"."""
    s = many[:-2]
    return many[-2:] in ("ימ", "ות") and len(s) >= 2 and one in (s, s + "ה", s + "ת")


def agree(toks):
    """שני מעברי התמלול לא הסכימו רק על יחיד או רבים: המילה שלפני מכריעה ("היית משלם", לא "היית משלמים"). המקום נשאר מסומן לבדיקה."""
    for k, t in enumerate(toks):
        if not t.get("alt") or t.get("learned") or t.get("heard") or t.get("p", 1) >= 0.93:
            continue
        j = k - 1
        while k - j <= 2 and j > 0 and norm(toks[j]["t"]) in BETWEEN:
            j -= 1
        if j < 0 or toks[j]["t"][-1:] in ".,?!…":
            continue
        who, a, b = norm(toks[j]["t"]), norm(t["t"]), norm(t["alt"])
        if who in ONE and plural(b, a) or who in MANY and plural(a, b):
            swap(t, t["alt"])


NO_THE = {"ה" + n for n in "משה אהרן אהרון אברהם יצחק יעקב יוסף".split()}          # שם של אדם לא מקבל ה"א: "המשה רבנו" הוא "משה רבנו"


def swap(t, word):
    """המילה מתחלפת, ומה שנשמע נשמר לידה: המקום מסומן לבדיקה, ובלחיצה אחת אפשר לחזור."""
    word = bare(word)
    t["heard"], t["t"] = t["t"], dress(t["t"], word[1:] if word in NO_THE else word)


def _roots(word):
    """המילה בלי אותיות השימוש, רק אם היא מלמדת על הנושא."""
    return set() if norm(word) in PLAIN else {b for _, b in splits(norm(word)) if len(b) >= 3 and b not in PLAIN}


# מילים שלא יוצאות בסרטון בלי שאדם ראה אותן. התמלול שמע פעם "הזיון" במקום "האזינו"
FOUL = {norm(w) for w in "זיון זיונים מזיין מזיינת מזיינים לזיין להזדיין מזדיין מזדיינים שרמוטה זונה זונות חרא פאק סקס סקסי פורנו מניאק".split()}
FINE = {norm(w) for w in "בזיון בזיונות מזונות".split()}          # "ובזיון", "מזונות" הן מילים אחרות לגמרי


def foul(word):
    n = norm(word)
    S = {b for _, b in splits(n)}
    return n in (norm("זין"), norm("שיט"), norm("ציצי")) or bool(S & FOUL) and not S & FINE


def _named(toks, k, word):
    """שם של פרשה, אחרי "פרשת" או "בפרשת"."""
    from texts import PARSHIOT
    return k > 0 and norm(toks[k - 1]["t"]).endswith(norm("פרשת")) and norm(word) in {norm(x) for x in PARSHIOT}


def _akin(a, b):
    """אותה מילה בנטייה אחרת ("הצעד", "לצעדים", "נפל", "נפלו"): כאן הנושא לא יכול להכריע מה נשמע."""
    A, B = ([x for _, x in splits(norm(w)) if len(x) >= 3] for w in (a, b))
    return kin(a, b) or bool(family([a]) & family([b])) or any(x.startswith(y) or y.startswith(x) for x in A for y in B)


def topic(toks):
    """שני מעברי התמלול שמעו מילים שונות: "כשמאים הגיעו עד לצווארו" ו"כשהמים". אם רק אחת מהן נאמרה בבירור בעוד מקום בסרטון, היא הנכונה."""
    said = [_roots(t["t"]) for t in toks]
    sure = [s if t.get("p", 1) >= 0.9 and not t.get("alt") and not t.get("near") else set() for s, t in zip(said, toks)]          # מילה בספק היא לא ראיה
    for k, t in enumerate(toks):
        alt = t.get("alt")
        if not alt or t.get("learned") or t.get("heard") or foul(alt) or _named(toks, k, t["t"]):
            continue
        if _named(toks, k, alt):                             # "פרשת הזיון" ו"פרשת האזינו"
            swap(t, alt)
        elif said[k] and known(alt) and not _akin(t["t"], alt):
            rest, clear = (set().union(*(s for i, s in enumerate(L) if i != k)) for L in (said, sure))
            if not said[k] & rest and _roots(alt) & clear:
                swap(t, alt)


def echo(toks):
    """צירוף שחוזר בסרטון ובמקום אחד נשמע קצת אחרת, ולא בבירור ("הצד הראשון", כשבשאר המקומות "הצעד הראשון"): המילה החוזרת היא הנכונה."""
    ns = [norm(t["t"]) for t in toks]
    for k, t in enumerate(toks[:-1]):
        if t.get("p", 1) >= 0.93 or t.get("learned") or t.get("heard") or ns[k] in PLAIN or ns[k + 1] in PLAIN or ns.count(ns[k]) > 1 or _named(toks, k, t["t"]):
            continue
        near = [i for i in range(len(toks) - 1) if i != k and ns[i + 1] == ns[k + 1] and 0.7 <= similar(ns[i], ns[k]) < 1 and not foul(ns[i])]
        if len(near) >= 2 and len({ns[i] for i in near}) == 1 and not _akin(t["t"], toks[near[0]]["t"]):
            swap(t, toks[near[0]]["t"])


# המשפטים שחוזרים כמעט בכל סרטון ונאמרים מהר, ולכן התמלול הקטן טועה בהם: "תלחצו לייק" נשמע לו "תלחצו עליי", ו"תעקבו לעוד" נשמע "את הגבול עוד"
CALLS = """תעקבו לעוד|תעקוב לעוד|עקבו לעוד|תעקבו לעוד רעיונות מהפרשה|תעקבו לעוד רעיונות קצרים מהפרשה|תעקבו לעוד תוכן|תעקוב לעוד תוכן|תעקבו לחיבור שבועי|תעקוב לחיבור שבועי|תעקבו כאן לחיבור שבועי
שים לייק|שימו לייק|תלחצו לייק|לחצו לייק|תנו לייק|תלחצו לייק ותשתפו
תשתפו עם חבר ש|שתפו עם חבר ש|תשתפו לחבר ש|שתפו לחבר ש|תשתפו את החבר ש|חבר שחייב לשמוע את זה|לחבר שחייב לשמוע את זה|תשתפו את זה
שלחו את זה למי ש|שלחו למי ש|שלחו לחבר ש|תשלחו למי ש|תשלחו את זה למי ש|תעבירו למי ש|תעבירו את זה למי ש|למי שמרגיש|למי שמפחד|למי שעומד לפני|למי שמפקפק בעצמו|למי שצריך לשמוע את זה
כתבו לי בתגובות|תכתבו לי בתגובות|כתבו בתגובות|תכתבו בתגובות|תייגו חבר
הרבי מסביר|הרבי אומר|הרבי מלמד|הרבי מגלה|הרבי מליובאוויטש|החסידות מסבירה|החסידות מלמדת|הבעל שם טוב|התורה אומרת|התורה מלמדת|רשי מסביר|רשי אומר|רשי מגלה
חזל מספרים|חזל אומרים|חכמינו זיכרונם לברכה|המדרש מספר|הגמרא אומרת|פרשת השבוע|בפעם הבאה ש|רעיונות מהפרשה|נוגע בפרשה
הקדוש ברוך הוא|אלוקים אומר|אלוקים אמר|השם אומר|השם אמר|ויאמר השם אל משה|משה רבינו|משה רבנו|עם ישראל|בני ישראל"""
SAID = """אדמור הזקן|הרבי הרשב|הצמח צדק|הרבי הקודם|ספר התניא|לקוטי שיחות|ליקוטי שיחות|רבי עקיבא|אברהם אבינו|יצחק אבינו|יעקב אבינו|יוסף הצדיק|דוד המלך|שלמה המלך|אהרן הכהן
אהבת ישראל|השגחה פרטית|יצר הרע|היצר הרע|הנפש האלוקית|הנפש הבהמית|ארץ ישראל|הגאולה השלמה|משיח צדקנו|עבודת השם|ברוך השם|בעזרת השם|מהרגע הזה|כשהמים הגיעו
שבת שלום|חג שמח|חנוכה שמח|שנה טובה|חודש טוב|מזל טוב|גמר חתימה טובה"""


def usual():
    """המשפטים הרגילים, וכמה שווה לתמלול כל אות מהם (hear.Usual): הפניות לצופים, צירופים מהפרשה ומהרעיונות שחוזרים בסרטונים, ופחות מזה כשיש בהם רק שתי מילים."""
    known = SAID.replace("\n", "|").split("|")
    try:
        import knowledge
        import scenes
        from texts import PARSHIOT
        known += [p for k in knowledge.K for p in k[1]] + [p.strip("=~") for v in scenes.KEYS.values() for p in re.split(r"\|+", v)] + ["פרשת " + p for p in PARSHIOT]
    except ImportError:                                      # התמלול באתר נטען עם מעט קבצים
        pass
    return [(p, 0.5) for p in CALLS.replace("\n", "|").split("|")] + [(p.replace("~", ""), 0.35 if p.count(" ") == 1 else 0.5) for p in known if " " in p]


SEND = {norm(w) for w in "שילכו שלכו שילחו שיחלו ששלחו שמלחו".split()}
WHOM = {norm(w) for w in "לי לו לה להם".split()}


FOLLOW = {norm(v + w) for v in ("", "ו") for w in "תעקבו תעקוב תעקבי עקבו עקוב".split()}
MORE = {norm(w) for w in "תוכן תכנים רעיון רעיונות סרטון סרטונים מסר מסרים חיזוק חיזוקים השראה שיעור שיעורים תובנה תובנות נקודה נקודות".split()}


def _join(toks, tips, a, b, word):
    """המילים a עד b הן מילה אחת שנשמעה כמה. מחזיר את ההצעות במקומן החדש."""
    t, span = toks[a], toks[a:b + 1]
    t.update(heard=" ".join(bare(x["t"]) for x in span), t=word, b=toks[b]["b"], p=min(x.get("p", 1) for x in span))
    t.pop("alt", None)
    del toks[a + 1:b + 1]
    return {i - (b - a) * (i > b): v for i, v in tips.items() if not a <= i <= b}


def send(toks, tips):
    """הפניות לצופים, שנאמרות מהר כמעט בכל סרטון: "שלחו למי ש..." שנשמע "שילכו מי ש..." או "שלחו לי מי ש...",
    ו"תעקבו לעוד תוכן" שנשמע "תעקבו לו את התוכן". מחזיר את ההצעות במקומן החדש."""
    k = 0
    while k + 2 < len(toks):
        w, j = norm(toks[k]["t"]), k + 1
        if (w in SEND or w == norm("שלחו")) and (k == 0 or ends_sentence(toks[k - 1]["t"]) or toks[k]["a"] - toks[k - 1]["b"] > 0.4):
            if norm(toks[j]["t"]) in WHOM and j + 2 < len(toks):
                j += 1
            who = norm(toks[j]["t"])
            if who in (norm("מי"), norm("לימי"), norm("למי")) and norm(toks[j + 1]["t"]).startswith("ש"):
                if w in SEND:
                    swap(toks[k], "שלחו")
                if j > k + 1 or who != norm("למי"):
                    tips = _join(toks, tips, k + 1, j, "למי")
        elif w in FOLLOW and norm(toks[j]["t"]) == norm("לו"):
            if norm(toks[j + 1]["t"]) == norm("את") and j + 2 < len(toks):
                j += 1
            what = bare(toks[j + 1]["t"])
            plain = what[1:] if norm(what) not in MORE and what.startswith("ה") else what
            if norm(plain) in MORE:
                tips = _join(toks, tips, k + 1, j, "לעוד")
                if plain != what:
                    swap(toks[k + 2], plain)
        k += 1
    return tips
