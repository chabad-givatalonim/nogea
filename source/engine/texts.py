# -*- coding: utf-8 -*-
"""הטקסטים לפרסום: כותרת, תיאור והאשטגים לכל רשת. נבנים מהמילים שנאמרו בסרטון – בלי להמציא."""
import datetime
import re

import brand
import knowledge
import scenes
from captions import glue_costs
from hebrew import bare, norm
from moments import is_cta, live

PARSHIOT = ("בראשית|נח|לך לך|וירא|חיי שרה|תולדות|ויצא|וישלח|וישב|מקץ|ויגש|ויחי|שמות|וארא|בא|בשלח|יתרו|משפטים|תרומה|תצוה|כי תשא|ויקהל|פקודי|ויקרא|צו|שמיני|"
            "תזריע|מצורע|אחרי מות|קדושים|אמור|בהר|בחוקותי|במדבר|נשא|בהעלותך|שלח|קורח|חוקת|בלק|פינחס|מטות|מסעי|דברים|ואתחנן|עקב|ראה|שופטים|כי תצא|כי תבוא|"
            "נצבים|וילך|האזינו|וזאת הברכה").split("|")
HOLIDAYS = "ראש השנה|יום כיפור|סוכות|שמחת תורה|חנוכה|טו בשבט|פורים|פסח|לג בעומר|שבועות|תשעה באב|יט כסלו|י שבט|יא ניסן|ג תמוז|כ חשוון".split("|")
ALIAS = {"תצווה": "תצוה", "פנחס": "פינחס", "חקת": "חוקת", "בחקתי": "בחוקותי", "שלח לך": "שלח", "ניצבים": "נצבים", "קרח": "קורח", "בחוקתי": "בחוקותי"}
TAGS = {"temple": "בית_המקדש", "tabernacle": "המשכן", "bush": "משה_רבינו", "moses": "משה_רבינו", "pharaoh": "יציאת_מצרים", "slavery": "יציאת_מצרים", "blood": "עשר_המכות", "plagues": "עשר_המכות", "lice": "עשר_המכות", "wild": "עשר_המכות", "locust": "עשר_המכות", "darkplague": "עשר_המכות",
        "frogs": "עשר_המכות", "hail": "עשר_המכות", "exodus": "יציאת_מצרים", "sea": "קריעת_ים_סוף", "trapped": "קריעת_ים_סוף", "moses_sea": "קריעת_ים_סוף", "nachshon": "קריעת_ים_סוף", "sinai": "מתן_תורה", "abraham": "אברהם_אבינו", "joseph": "יוסף_הצדיק",
        "joseph_brothers": "יוסף_הצדיק", "chanukah": "חנוכה", "roshhashana": "ראש_השנה", "amalek": "משה_רבינו", "song": "קריעת_ים_סוף", "batya": "משה_רבינו", "lechlecha": "אברהם_אבינו", "besht": "הבעל_שם_טוב", "tanya": "תניא", "shofar": "ראש_השנה", "yomkippur": "יום_כיפור", "sukkah": "סוכות", "species": "סוכות", "purim": "פורים", "pesach": "פסח",
        "shabbat": "שבת", "tefillin": "תפילין", "mashiach": "גאולה", "rebbe": "הרבי", "boils": "עשר_המכות", "cattle": "עשר_המכות", "firstborn": "יציאת_מצרים", "joseph_pharaoh": "יוסף_הצדיק"}


def find_parsha(name, words=None):
    """הפרשה או החג: לפי שם הקובץ; ואם אין – לפי מה שנאמר ("פרשת ...")."""
    clean = name.replace('"', "").replace("״", "").replace("'", "")
    first = re.match(r"\s*([א-ת ]+?)\s*[-–—:|]", clean)               # "דברים - ביקורת"
    if first and ALIAS.get(first.group(1), first.group(1)) in PARSHIOT:
        return ALIAS.get(first.group(1), first.group(1))
    n = " %s " % re.sub(r"[^\wא-ת]+", " ", clean)
    for a, b in ALIAS.items():
        n = n.replace(" %s " % a, " %s " % b)
    m = re.search(r" (?:ב?פרשת?|ב?פרשה|פרשת) (.+)$", n)
    tail = " %s " % m.group(1).strip() if m else None
    for scope in ([tail] if tail else []) + [n]:
        hits = [(scope.rfind(" %s " % p), len(p), p) for p in PARSHIOT + HOLIDAYS if " %s " % p in scope]
        # "בא", "ראה", "שלח" הן גם מילים רגילות: רק אחרי המילה פרשה
        if scope is n:
            hits = [h for h in hits if h[2] not in ("בא", "ראה", "שלח", "נח", "צו", "אמור", "עקב", "דברים", "שמות", "נשא", "בהר", "משפטים", "תרומה", "שמיני", "במדבר")]
        if hits:
            return max(hits, key=lambda h: (h[1], h[0]))[2]
    ws = [bare(w) for w in words or []]
    for i, w in enumerate(ws[:-1]):
        if norm(w) in (norm("פרשת"), norm("בפרשת")):
            for L in (2, 1):
                p = " ".join(ws[i + 1: i + 1 + L])
                p = ALIAS.get(p, p)
                if p in PARSHIOT:
                    return p
    return None


def parsha_by_date(day=None):
    """הפרשה של השבת הקרובה, לפי לוח ארץ ישראל."""
    try:
        from pyluach import dates, parshios
        d = dates.GregorianDate.from_pydate(day or datetime.date.today())
        s = d.shabbos()
        p = parshios.getparsha_string(s, israel=True, hebrew=True)
        if p:
            first = p.split(",")[0].strip()
            return ALIAS.get(first, first)
    except Exception:  # noqa: BLE001
        pass
    return None


def likely_parsha(words, day=None):
    """לקובץ אין שם פרשה וגם לא נאמרה: פרשת השבוע (או הבאה), רק אם הסרטון מדבר על משהו מתוכה."""
    day = day or datetime.date.today()
    for d in (0, 7):
        p = parsha_by_date(day + datetime.timedelta(days=d))
        if p and any(p in knowledge.WHERE.get(k[0], ()) for k, _, _ in knowledge.find(words, p)):
            return p
    return None


def is_holiday(p):
    return p in HOLIDAYS


def tag(s):
    return "#" + re.sub(r"[^\wא-ת]+", "", s.strip().replace(" ", "_"))


SAYS = {norm(w) for w in "מסביר מסבירה אומר אומרת אומרים אמר אמרה ענה ענתה עונה שואל שאל כותב כתב מלמד לימד מלמדת".split()}


def quotes(l, nx):
    """"הרבי מסביר" בשורה משלו, ואחריו הדברים עצמם: בתיאור הכתוב נחוצות נקודתיים."""
    if not nx or not 2 <= len(l["words"]) <= 5 or norm(l["words"][-1]["t"]) not in SAYS:
        return False
    mid = [norm(w["t"]) for w in l["words"][:-1]]
    if "זה" in mid or any(w[:1] == "ש" and w != "שמ" for w in mid[1:]):          # "זה מה שהוא אמר"
        return False
    return norm(nx["words"][0]["t"])[:1] != "ש" and norm(nx["words"][0]["t"]) not in {norm(w) for w in "את לנו לי לך לו לה להם לכם על בדיוק כך ככה זה".split()}


def paused(l, nx, last):
    """התמלול לא שם פיסוק, אבל הדובר עצר, והשורה הבאה עומדת בפני עצמה: בכתב צריך פסיק."""
    if not nx or nx["a"] - l["b"] < 0.9 or last.rstrip('"\'”')[-1:] in ".,:?!…":
        return False
    ws = [w["t"] for w in l["words"]]
    first = norm(nx["words"][0]["t"])
    return first[:1] != "ש" and glue_costs(ws + [w["t"] for w in nx["words"]], None)[len(ws) - 1] < 2


def mark(l):
    """סימן הסיום של השורה: מה שכתוב בה עכשיו, ואם אין – מה ששמע התמלול. התמלול הקטן כמעט לא שומע סימנים."""
    ends = (t.rstrip('"\'”')[-1:] for t in (l["words"][-1]["t"] if l["words"] else "", l["src"][-1]["t"] if l.get("src") else ""))
    return next((c for c in ends if c and c in ".?!…"), "")


def sentences_of(doc):
    """המשפטים שנשארו בסרטון, עם הפיסוק המקורי."""
    out, cur, L = [], [], live(doc)
    for l, nx in zip(L, L[1:] + [None]):
        cta = is_cta([w["t"] for w in l["words"]])
        if cur and cta:                           # "שתפו את זה עם..." לא נדבק למשפט שלפניו
            out.append(" ".join(cur).rstrip(",") + ".")
            cur = []
        for w in l["words"]:
            cur.append(w["t"])
        last_src = l["src"][-1]["t"] if l.get("src") else ""
        if cur and cur[-1][-1:] not in ".?!…:" and last_src[-1:] not in ".?!…" and quotes(l, nx):
            cur[-1] = cur[-1].rstrip(",") + ":"
        elif cur and cur[-1][-1:] not in ".,:?!…" and (last_src.endswith(",") or paused(l, nx, last_src)):
            cur[-1] += ","                    # על המסך אין פסיק בסוף שורה; בתיאור הכתוב הוא נחוץ
        end = mark(l)
        if end or not l.get("src"):
            t = " ".join(cur)
            out.append(t if t[-1:] in ".?!…" else t + (end if end != "…" else "..."))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return [s for s in out if not is_cta(s.split())]


def hook(doc, limit=46):
    """משפט הפתיחה לשער: המשפט הראשון, ואם הוא ארוך – היחידה הראשונה שלו שעומדת בפני עצמה."""
    L = live(doc)
    if not L:
        return []
    out, n = [], 0
    for l in L[:4]:
        t = " ".join(w["t"] for w in l["words"])
        if out and n + len(t) > limit:
            break
        out.append(l)
        n += len(t) + 1
        if mark(l) or not l.get("src"):
            break
    words = []
    for l in out:
        ws = [dict(t=w["t"], h=w.get("h", 0), g=w.get("g", 0)) for w in l["words"]]
        src = l["src"][-1]["t"] if l.get("src") else ""
        if l is not out[-1] and src.endswith(",") and not ws[-1]["t"].endswith(","):
            ws[-1]["t"] += ","
        words += ws
    if words:
        words[-1]["t"] = re.sub(r"[.,;:]+$", "", words[-1]["t"])
        if not mark(out[-1]) and out[-1].get("src"):
            words[-1]["t"] += "..."                 # המשפט ממשיך בסרטון
        # לא יותר משתי הדגשות בשער
        hs = [w for w in words if w["h"]]
        for w in hs[:-2]:
            w["h"] = 0
    return words


GENERIC_Q = ["מתי זה קרה לכם?", "איפה זה פוגש אתכם השבוע?", "מה אתם לוקחים מזה לשבוע הקרוב?"]


def question(doc, parsha=None, seed=0):
    """שאלה פתוחה לתגובות, לפי הנושא שחוזר הכי הרבה בסרטון."""
    score = {}
    for l in live(doc):
        ws = [w["t"] for w in l["words"]]
        if is_cta(ws):
            continue
        for sc, k in scenes.raised(" ".join(ws))[:3]:
            q = scenes.Q_OF.get(k)
            if q:
                score[q] = score.get(q, 0) + (2 if sc >= 6 else 0.8)
        for k, _, _ in knowledge.find(ws, parsha)[:1]:
            q = scenes.Q_OF.get(k[0])
            if q:
                score[q] = score.get(q, 0) + 1
    best = max(score, key=score.get, default=None)          # בתיקו – הנושא שעלה ראשון
    return best if best and score[best] > 2 else GENERIC_Q[seed % len(GENERIC_Q)]


def build(doc, parsha=None, seed=0):
    """טיוטת הטקסטים, מהמילים שנאמרו בסרטון."""
    S = sentences_of(doc)
    head = " ".join(w["t"] for w in hook(doc)) or (S[0] if S else "")
    # בתיאור הכתוב מופיע משפט הפתיחה השלם; אם הוא ארוך מאוד – נקטע בשלוש נקודות ולא בנקודה
    full = S[0] if S and norm(S[0]).startswith(norm(head)) else head
    cut = len(norm(full)) > len(norm(head)) + 2
    if cut:
        head_line = full if len(full) <= 115 else head.rstrip(".,") + "..."
    else:
        head_line = head if head[-1:] in "?!" else head.rstrip(".") + "."
    ask = question(doc, parsha, seed)
    # הרעיון המרכזי: משפט באורך נוח מהחצי השני, רצוי עם מילת מפתח
    body = [s for s in S[1:] if 18 <= len(s) <= 120 and not s.endswith("?")]
    odd = {norm(w["t"]) for l in live(doc) for w in l["words"] if w.get("sus") and not w.get("ok") and not w.get("u")}
    body = [s for s in body if not odd & {norm(x) for x in s.split()}] or body          # משפט עם מילה בספק לא נכנס לתיאור אם יש אחר
    key = max(body[len(body) // 3:] or body, key=lambda s: min(len(s), 80) + 25 * bool(re.search("הרבי|אלוקים|תורה|השם|נשמה|אור|כוח", s)), default="")
    ids = []
    for l in live(doc):
        for k, _, _ in knowledge.find([w["t"] for w in l["words"]], parsha)[:1]:
            if k[0] in TAGS and TAGS[k[0]] not in ids and k[2] >= 3:
                ids.append(TAGS[k[0]])
    if len(ids) < 2 and any(norm(w["t"]) in ("נשמה", "הנשמה", "חסידות", "החסידות", "לנשמה") for l in live(doc) for w in l["words"]):
        ids.append("חסידות")
    fixed = brand.get("tags")
    room = 2 if fixed == brand.TAGS else max(0, 5 - len(fixed) - bool(parsha))          # האשטגים שהמשתמש קבע נכנסים כולם
    tags = fixed[:1]
    if parsha:
        tags.append(tag(parsha if is_holiday(parsha) else "פרשת " + parsha))
    tags += ["#" + t for t in ids[:room]] + fixed[1:]
    tags = list(dict.fromkeys(tags))[:5 if fixed == brand.TAGS else 7]
    where = (parsha if is_holiday(parsha) else "פרשת " + parsha) if parsha else ""
    title = head.rstrip(".") + ("..." if cut else "")
    yt = "%s | %s" % (title, where) if where and len(title) + len(where) + 3 <= 60 else title[:60]
    end = brand.get("ending")
    insta = "\n".join(x for x in (head_line, key, "", ask, "", end or None, "" if end else None, " ".join(tags)) if x is not None).replace("\n\n\n", "\n\n")
    tiktok = "%s %s" % (head_line, " ".join(tags[:3]))
    short = "חצי דקה" if sum(l["b"] - l["a"] for l in live(doc)) < 40 else "מחשבה קצרה"
    wa = "%s\n%s" % (head_line, "%s על %s שהולכת איתי השבוע 🙂" % (short, where) if where else short + " שהולכת איתי השבוע 🙂") + ("\n" + end if end else "")
    return {"instagram": insta.strip(), "tiktok": tiktok.strip(), "youtube": yt.strip(), "whatsapp": wa.strip()}


def to_file(t, name):
    """קובץ הטקסט שנשמר ליד הסרטון."""
    bar = "—" * 28
    return "\r\n".join([
        name, "", bar, "אינסטגרם ופייסבוק", bar, t["instagram"].replace("\n", "\r\n"), "",
        bar, "טיקטוק", bar, t["tiktok"].replace("\n", "\r\n"), "",
        bar, "יוטיוב שורטס – כותרת", bar, t["youtube"], "",
        bar, "וואטסאפ", bar, t["whatsapp"].replace("\n", "\r\n"), ""])
