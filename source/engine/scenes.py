# -*- coding: utf-8 -*-
"""מאגר סצנות מהחיים: רגעים קטנים ומוחשיים שאפשר לצלם או ליצור, לכל רעיון שחוזר בסרטונים.
סצנה עולה רק כשנאמרו המילים שלה. משפט שאין לו סצנה מתאימה פשוט נשאר על הדובר – עדיף בלי תמונה מתמונה כללית."""
import re

import people
from hebrew import FINALS, norm

STYLE = ("Vertical 9:16 video, photorealistic, cinematic natural light, one single clear scene, slow gentle camera movement, 5 seconds, ordinary present-day life in Israel, "
         "modest everyday clothing, natural faces and hands. No text, no letters, no captions, no logos, no crosses.")

# (מזהה, על מה זה, מה רואים, הנחיה באנגלית). האנשים הם מהציבור הכללי. בסוגריים מרובעים: כיסוי הראש, שיוצא כשהאפשרות כבויה (people.py)
S = [
    # ---------- המאבק הפנימי ----------
    ("struggle", "להילחם בעצמך, מאבק פנימי, להפסיד לעצמך", "אדם יושב לבד על קצה המיטה לפני הזריחה, ראשו בין ידיו.",
     "A man [in a small knitted kippah] sitting alone on the edge of his bed before dawn with his head in his hands, blue early light from the window"),
    ("pulled", "הרגל רע, משהו שמושך למטה, להיגרר", "אדם שוכב בחושך וממשיך לגלול בטלפון, האור הקר על פניו.",
     "A man [in a small knitted kippah] lying in the dark late at night still scrolling on his phone, cold screen light on his tired face, a child's drawing on the wall behind him"),
    ("tempt", "פיתוי, להתאפק, תאווה", "יד נשלחת אל קופסת עוגיות בלילה, ונעצרת באוויר.", "A hand reaching for a jar of cookies in a dark kitchen at night and stopping in mid air"),
    ("tired", "עייפות, שחיקה, אין כוח", "אדם נשען על דלת הבית אחרי יום ארוך, תיק בידו, עיניים עצומות.", "A man [in a flat cap] leaning against his front door after a long day, bag still in his hand, eyes closed, warm light from inside the home"),
    ("stuck", "תקוע במקום, שום דבר לא זז", "אדם עומד לבד בתחנה בגשם, והאנשים חולפים סביבו במהירות.", "A man [in a rain jacket with the hood up] standing still at a bus stop in the rain while people [in hats and hoods] rush past him"),
    ("anger", "כעס, עצבים, להתפרץ", "סיר רותח ועולה על גדותיו, ויד מנמיכה את האש ברגע האחרון.", "A pot boiling over on a kitchen stove, a hand turning the flame down at the last moment"),
    ("pause", "לעצור רגע, לנשום, להירגע", "נהג עוצר בצד הדרך, מכבה את המנוע ויושב רגע בשקט.", "A driver [in a cap] pulls over at the side of a quiet road, turns off the engine and sits in silence for a moment with a deep breath"),
    ("load", "עומס, לחץ, טרדות, בלאגן", "מטבח בבוקר עמוס: ילקוטים, כריכים, טלפון מצלצל, ואבא אחד באמצע הכול.", "A chaotic family kitchen in the morning, school bags, half made sandwiches, a ringing phone, and one father [in a small knitted kippah] in the middle of it all"),
    ("fear", "פחד, חשש, היסוס", "אדם עומד עם יד על ידית של דלת סגורה ולא פותח אותה.", "Close view of a man's hand resting on the handle of a closed door, hesitating to open it"),
    ("unable", "אני לא מסוגל, זה גדול עליי, חוסר ביטחון", "אדם עומד בתחתית של קיר טיפוס גבוה, מביט למעלה, ומניח יד על האחיזה הראשונה.",
     "A man in everyday clothes [and a climbing helmet] standing at the bottom of a tall climbing wall, looking up at it, then placing his hand on the first hold"),
    ("guilt", "אשמה, חרטה, טעות", "אדם יושב ברכב חונה מול הבית ולא יוצא, מביט בחלון המואר.", "A man [in a wool hat] sitting in a parked car in front of his home at night, looking at the lit window and staying in his seat"),
    ("mask", "להעמיד פנים, מה שבחוץ לא מה שבפנים", "אדם מסדר חיוך מול המראה במעלית, והחיוך יורד כשהדלת נסגרת.", "A man [in a flat cap] in an elevator practicing a smile in the mirror, the smile fading as the doors close"),
    ("ego", "אגו, גאווה, לשחרר שליטה", "אדם מניח מידו חבל שמשך בכוח, והיד נרגעת.", "Close view of a hand that was pulling a rope hard finally letting go, the fingers relaxing"),

    # ---------- אור, חום, התחלה טובה ----------
    ("onelight", "להתחיל מהטוב, להדליק את הטוב, להוסיף אור", "יד מדליקה נר אחד בחדר חשוך, והחדר מתגלה סביבו.", "A hand lighting one single candle in a dark room, and the room slowly revealing itself in warm light"),
    ("dawnroom", "החושך נסוג, הקושי מתפוגג", "תריס נפתח לאט בחדר חשוך, ואור הבוקר שוטף את הקיר.", "A window shutter slowly opening in a dark room and morning light washing across the wall"),
    ("passlight", "להדליק מישהו אחר, להעביר הלאה", "נר מדליק נר אחר, מיד ליד, בשורה של אנשים.", "One candle lighting another from hand to hand along a row of people [in hats and knitted kippot] in the dark"),
    ("streetwindow", "להאיר החוצה, למי שעובר ברחוב", "אדם ברחוב קר וחשוך נעצר מול חלון מואר אחד.", "A man [in a warm wool hat] walking in a cold dark street stops and looks at one warmly lit window"),
    ("warmhands", "חום, חיות, התלהבות, לחמם את הלב", "ידיים קפואות מתחממות סביב כוס תה מהבילה בבוקר קר.", "Cold hands warming around a steaming glass of tea on a cold morning"),
    ("ember", "ניצוץ שלא כבה, כוח שעוד קיים בפנים", "גחלת כמעט כבויה, נשיפה קלה, והיא נדלקת מחדש.", "A nearly dead ember glowing again into a flame after a gentle breath"),
    ("coldbench", "קר ורחוק, אדישות, ריחוק", "אדם יושב לבד על ספסל בגן ריק בחורף, צווארון מורם.", "A man [in a warm wool hat] sitting alone on a bench in an empty winter park, collar raised, bare trees"),
    ("guardflame", "הנשמה, לשמור על מה שיקר", "להבה קטנה ברוח, וכף יד מגינה עליה.", "A small flame flickering in the wind and a hand cupped around it, protecting it"),

    # ---------- קושי, מאמץ, צמיחה ----------
    ("rockstep", "מכשול שהופך להזדמנות, הקושי מרים אותך", "אדם עומד מול סלע שחוסם את השביל, מטפס עליו ורואה משם את כל הנוף.", "A hiker [in a sun hat] facing a big rock blocking the trail, climbing on top of it and discovering a wide view from there"),
    ("falls", "ליפול ולקום, לא להישבר", "ילד נופל מהאופניים, מנער את הברכיים ועולה שוב.", "A boy [in a bicycle helmet] falls off his bicycle, brushes the dust off his knees and gets back on"),
    ("plant", "תהליך, סבלנות, לגדול לאט", "ידיים שותלות שתיל קטן ומשקות אותו.", "Hands planting a small seedling in dark soil and watering it gently"),
    ("crackflower", "תקווה, משהו טוב בתוך מציאות קשה", "פרח קטן צומח מתוך סדק במדרכה.", "A small flower growing out of a crack in a city sidewalk, people's shoes passing by"),
    ("baker", "עבודה קשה, מאמץ, השתדלות", "אופה לש בצק לפנות בוקר, קמח על הידיים.", "A baker [in a white baker's cap] kneading dough before dawn, flour on his hands, a warm oven behind him"),
    ("firststep", "צעד קטן, להתחיל בקטן", "נעל אחת עולה על המדרגה הראשונה של גרם מדרגות ארוך.", "Close view of one shoe stepping onto the first step of a very long outdoor staircase at sunrise"),
    ("leavehome", "לצאת מאזור הנוחות, לעזוב הרגלים, לך לך", "אדם מכבה את האור בבית, מרים מזוודה ויוצא מהדלת אל הבוקר.", "A man [in a cap] turns off the light at home, lifts a suitcase and walks out of the door into the morning"),
    ("newpage", "התחלה חדשה, הזדמנות שנייה", "מחברת חדשה נפתחת, ויד מתחילה לכתוב בה.", "A new blank notebook being opened and a hand beginning to write on the first page, writing not readable"),
    ("startline", "ניסיון, אתגר, רגע לפני", "רץ כורע על קו הזינוק בבוקר מוקדם, ונושם.", "A runner [in a running cap] crouching at a starting line in early morning light, breathing, focused"),
    ("dustyshoes", "לדעת ולא לעשות, לדחות", "נעלי ריצה חדשות עומדות ליד הדלת עם אבק עליהן, ויד מרימה אותן.", "New running shoes standing by the door covered with dust, and a hand finally picking them up"),
    ("bigstones", "סדר נכון, מה קודם למה, סדר עדיפויות", "ידיים ממלאות צנצנת: קודם האבנים הגדולות, ורק אחר כך החול.", "Hands filling a glass jar, first the big stones and only then the sand, everything fits"),
    ("repair", "לתקן, לבנות מחדש", "ידיים מתקנות כיסא עץ שבור בסדנה, בסבלנות.", "Hands patiently repairing a broken wooden chair in a small workshop"),
    ("broken", "שבר, כאב, לב שבור", "קערת חרס שבורה על השולחן, וידיים מצמידות את החלקים.", "A broken clay bowl on a table and hands carefully joining the pieces together"),
    ("prepare", "הכנה, להתכונן כמו שצריך", "נגר מודד ומסמן קרש לפני שהוא חותך.", "A carpenter [in a work cap] carefully measuring and marking a wooden board before cutting it"),
    ("oldtree", "שורשים, פירות, חינוך לאורך זמן", "עץ זית עתיק עם שורשים עבים, ויד קוטפת ממנו פרי.", "An ancient olive tree with thick roots in the ground and a hand picking its fruit"),
    ("storm", "סערה, תקופה קשה, גלים", "סירה קטנה בגלים גבוהים, ואדם אוחז בה חזק במשוט.", "A small boat in high waves, a man [in a wool cap] holding the oar firmly, light breaking on the horizon"),
    ("finish", "לנצח, להגיע, להתמיד עד הסוף", "רץ מותש מגיע לקו הסיום כשחבר תומך בו.", "An exhausted runner [in a running cap] reaching the finish line supported by a friend [in a cap]"),
    ("build", "לקום ולבנות", "ידיים מניחות אבן על אבן ובונות קיר חדש באור בוקר.", "Hands laying stone upon stone, building a new wall in warm morning light"),
    ("carry", "כוח שלא ידעת שיש לך, לשאת משא", "אדם מרים שק כבד על הכתף ועולה איתו במדרגות.", "A man [in a work cap] lifting a heavy sack onto his shoulder and climbing the stairs with it"),

    # ---------- משפחה, זוגיות, חברים ----------
    ("distance", "ריב, מרחק בין בני זוג, שתיקה בבית", "בעל ואישה יושבים בשני קצוות של שולחן, ושתי כוסות קפה מתקררות ביניהם.", "A husband [in a small knitted kippah] and a modestly dressed wife sitting at two far ends of a kitchen table, two cups of coffee getting cold between them"),
    ("peace", "לפייס, לבקש סליחה, שלום בית", "אדם מניח בשקט כוס תה חמה ליד מי שיושב בגבו אליו.", "A man [in a small knitted kippah] quietly placing a hot cup of tea next to someone who sits with her back to him in the kitchen, modest"),
    ("kneel", "להקשיב, לרדת לגובה של השני", "אבא יורד על ברך לגובה של הילד שלו ומקשיב לו.", "A father [in a cap] going down on one knee to the eye level of his son [in a small cap] and listening to him"),
    ("teacher", "ביקורת, להעיר למישהו, חינוך בעדינות", "מורה מתכופף ליד תלמיד, מצביע בעדינות במחברת ומחייך.", "A teacher [in a small knitted kippah] bending beside a pupil [in a kippah], gently pointing at the notebook with a small smile"),
    ("grandpa", "אהבה בלי תנאי, לקבל אותך כמו שאתה", "סבא פותח את הדלת והנכד רץ לתוך חיבוק.", "A grandfather [in a flat cap] opening the front door and his grandson [in a small cap] running into his arms"),
    ("question", "שאלה של ילד, סקרנות", "ילד יושב ליד סבא ושואל אותו שאלה, וסבא מחייך לפני שהוא עונה.", "A boy [in a small cap] sitting beside his grandfather [in a flat cap] asking a question, the grandfather smiling before he answers"),
    ("table", "משפחה ביחד, בית יהודי", "משפחה סביב שולחן שבת, צלחת עוברת מיד ליד.", "A family around a Shabbat table, the father and the boys in kippot, a dish passed from hand to hand, candles in the background, modest festive clothes"),
    ("shoulder", "חבר אמיתי, לא להישאר לבד", "שני חברים על ספסל בערב, ואחד מניח יד על הכתף של השני.", "Two friends [in casual caps] sitting on a bench in the evening, one placing a hand on the other's shoulder"),
    ("lifttogether", "ביחד מצליחים, כוח של צוות", "כמה שכנים מרימים יחד ארון כבד במדרגות.", "Several neighbors [in caps and kippot] lifting a heavy wardrobe together up a staircase"),
    ("different", "שונים זה מזה ובכל זאת אחד, אחדות", "חייל, סבתא, סטודנט וחסיד מצטופפים יחד תחת סככה אחת בגשם.", "A soldier [in a beret], a grandmother, a student [in a baseball cap] and a Hasidic man in a black hat standing close together under one small shelter in the rain, smiling"),
    ("airport", "געגוע, פגישה אחרי שנים", "שני אחים נפגשים באולם הנוסעים ורצים זה לזה.", "Two brothers [in casual caps] meeting in an airport arrivals hall and running into an embrace"),
    ("babyhand", "חיים חדשים, תמימות", "יד קטנה של תינוק אוחזת באצבע של אבא.", "A newborn baby's tiny hand holding his father's finger"),
    ("fatherjump", "אמונה, ביטחון בהשם, לסמוך", "ילד קופץ ממדרגה גבוהה ישר לזרועות של אבא.", "A little boy [in a small cap] jumping from a high step straight into the open arms of his father [in a cap]"),
    ("lostchild", "לזעוק לעזרה, אבא הצילו", "ילד שהלך לאיבוד בשוק רואה פתאום את אבא ורץ אליו.", "A lost boy [in a cap] in a crowded market [full of people in hats and caps] suddenly seeing his father [in a flat cap] and running to him"),
    ("album", "זיכרון, לזכור מאיפה באת", "סבתא ונכד מביטים יחד באלבום תמונות ישן.", "A grandmother and her grandson [in a small knitted kippah] looking together at an old family photo album"),
    ("oldpiano", "אף פעם לא מאוחר, להשתנות בכל גיל", "איש מבוגר יושב בפעם הראשונה ליד פסנתר ומנגן בהיסוס, והנכדה מראה לו.", "An elderly man [in a flat cap] sitting at a piano for the first time and playing hesitantly while his young granddaughter shows him"),

    # ---------- לתת, לעזור, שליחות ----------
    ("groceries", "לעזור למישהו, להרים אדם אחר", "אדם לוקח את הסלים מידיו של שכן מבוגר ועולה איתו במדרגות.", "A young man [in a baseball cap] taking heavy grocery bags from an elderly neighbor [in a flat cap] and climbing the stairs beside him"),
    ("sitwith", "לשים לב למי שלבד, להיות עם הכאב של השני", "אדם מתיישב בשקט ליד מישהו שיושב לבד.", "A man [in a cap] quietly sitting down next to another man [in a wool hat] who sits alone on a public bench"),
    ("doorbag", "לתת בסתר, נתינה", "ידיים מניחות סיר חם ליד דלת של שכן, דופקות והולכות.", "Hands leaving a warm pot of food at a neighbor's door, knocking and walking away"),
    ("cashier", "מילה טובה, חיוך שמשנה יום", "קופאית עייפה מרימה עיניים ומחייכת כשלקוח אומר לה תודה.", "A tired supermarket cashier looking up and smiling as a customer [in a cap] thanks her"),
    ("stairlight", "להאיר את המקום שלך, השליחות שלך כאן", "חדר מדרגות חשוך, ודייר אחד מחליף את הנורה ומאיר לכולם.", "A dark apartment staircase and one resident [in a cap] on a small ladder changing the bulb, light filling the stairs for everyone"),
    ("newplace", "הגעת לכאן לא במקרה, מקום חדש", "אדם עם ארגז בידיים עומד בפתח של דירה חדשה, ושכן יוצא לברך אותו.", "A man [in a cap] holding a moving box at the door of a new apartment and a neighbor [in a small knitted kippah] coming out to greet him"),
    ("hospital", "מחלה, להיות ליד מי שסובל", "אדם יושב ליד מיטת חולים ומחזיק יד.", "A man [in a small knitted kippah] sitting beside a hospital bed holding the hand of a patient [in a soft cap], soft daylight"),
    ("opendoor", "לפתוח דלת, להכניס אורחים", "דלת בית נפתחת בלילה גשום, ואור חם נשפך אל האורח.", "A home door opening on a rainy night, warm light spilling out toward the guest [in a rain jacket with the hood up]"),

    # ---------- עבודה, כסף, שגרה ----------
    ("lateoffice", "עבודה עד מאוחר, קריירה", "עובד אחרון במשרד חשוך, רק המסך מאיר עליו.", "The last worker [wearing a small knitted kippah] in a dark office at night lit only by his screen, chairs empty around him"),
    ("clockwatch", "להעביר שעות, לחכות שייגמר", "עובד מביט בשעון שעל הקיר ומחכה שהיום ייגמר.", "An office worker [in a small knitted kippah] leaning back and staring at the wall clock, waiting for the day to end"),
    ("bills", "פרנסה, דאגות כסף", "אדם מול ערימת חשבונות ומחשבון על שולחן המטבח בלילה.", "A man [in a small knitted kippah] at a kitchen table at night with a pile of bills and a calculator, rubbing his forehead"),
    ("craft", "לעשות את העבודה באמת, יושר, אחריות", "שען או נגר מתקן פרט קטן שאיש לא יראה, בריכוז מלא.", "A craftsman [in a work cap] working with full focus on a tiny hidden detail that nobody will see"),
    ("wages", "הפועל, שכר, לדאוג למי שעובד", "פועל מקבל את שכרו בסוף יום עבודה, והשמש שוקעת מאחוריו.", "A tired laborer [in a work cap] receiving his wages from his employer [in a sun hat] at the end of the work day, both smiling with respect, sunset behind them"),
    ("shop", "עסק, מסחר, קדושה בתוך השגרה", "בעל חנות קטנה מרים את התריס בבוקר, נוגע במזוזה ומחייך.", "A shop owner [in a flat cap] raising the metal shutter of his small shop in the morning, touching the mezuzah on the doorpost and smiling"),
    ("jam", "פקק, עיכוב, כשמשהו משתבש", "פקק בבוקר, נהג דופק על ההגה, ואז עוצר ונושם.", "Morning traffic jam, a driver [in a cap] hitting the steering wheel in frustration, then stopping and taking a breath"),
    ("missedtrain", "למהר, אין זמן", "אדם רץ עם תיק ברציף, והדלתות של הרכבת נסגרות לפניו.", "A man [in a cap] running with a bag along a platform as the train doors close in front of him"),
    ("bread", "אוכל, לברך, לעצור לפני שאוכלים", "אדם מחזיק פרוסת לחם, עוצם עיניים רגע ורק אז אוכל.", "A man in a small knitted kippah holding a slice of fresh bread, closing his eyes for a moment before eating"),
    ("wake", "לקום בבוקר, מודה אני, יום חדש", "אדם מתיישב במיטה עם אור ראשון, וליד המיטה נטלה וקערה.", "A man [in a small knitted kippah] sitting up in bed at first light, a two-handled washing cup and basin standing beside the bed"),
    ("screens", "כל אחד לבד, מסכים, ניתוק", "משפחה בסלון, כל אחד שקוע בטלפון שלו.", "A family in the living room, [the father and the son in knitted kippot,] each one absorbed in a separate phone, nobody looking up"),
    ("phonedown", "להיות נוכח, להתנתק מהטלפון", "אבא מניח את הטלפון הפוך על השולחן ומסתובב אל הילד.", "A father [in a small knitted kippah] putting his phone face down on the table and turning to his young son [in a small kippah]"),
    ("fence", "קנאה, להשוות את עצמך לאחרים", "אדם מציץ מעל הגדר אל הגינה הירוקה של השכן.", "A man [in a sun hat] peeking over a fence at his neighbor's greener garden while his own plants wait for water"),
    ("keyboard", "לעבור ממחשבה למעשה, ללחוץ על הכפתור", "אצבע מהססת מעל מקש אחד, לוחצת, והמסך נדלק.", "A finger hesitating above a single key, pressing it, and the screen lighting up"),
    ("tidy", "לעשות סדר, לנקות את הרעש", "אדם מפנה שולחן מלא בניירות, ומשאיר עליו רק ספר אחד.", "A man [in a small knitted kippah] clearing a desk full of papers until only one book is left on it"),

    # ---------- אמונה, תפילה, משמעות ----------
    ("leaf", "השגחה פרטית, שום דבר לא במקרה", "עלה נושר מהעץ, מתגלגל ברוח, ונוחת בדיוק מעל תולעת קטנה ומצל עליה.", "A single leaf falling from a tree, rolling in the wind and landing exactly over a tiny worm, giving it shade"),
    ("field", "לדבר עם השם, תפילה מהלב", "אדם עומד לבד בשדה בשקיעה ומתפלל, מהגב.", "A man in everyday clothes and a knitted kippah standing alone in a field at sunset praying, seen from behind"),
    ("trainprayer", "שקט בתוך הרעש, רגע של קדושה", "אדם אומר תהילים בשקט ברכבת צפופה.", "A man in everyday clothes and a cap quietly reading a small Psalms book on a crowded train [among passengers in hats and caps] while everyone around him rushes"),
    ("balcony", "להודות, לראות את הטוב", "אדם עומד במרפסת בבוקר, מביט בשמש העולה ומחייך לעצמו.", "A man [in a small knitted kippah] standing on an apartment balcony in the morning, looking at the rising sun and smiling to himself"),
    ("wayhome", "תשובה, לחזור הביתה", "אדם עם תרמיל עולה בשביל אל בית מואר, והדלת נפתחת לפניו.", "A man in a casual jacket with a backpack [and a cap] walking up a path toward a lit house at dusk as the door opens for him"),
    ("dance", "שמחה, לרקוד", "רגליים רוקדות במעגל, יד ביד, מקרוב.", "Close view of men's feet in everyday shoes dancing in a circle at a joyful celebration"),
    ("fork", "בחירה, החלטה", "אדם עומד בפיצול של שביל, מביט לשני הצדדים ובוחר.", "A man [in a sun hat] standing at a fork in a forest path, looking both ways and choosing one"),
    ("glasses", "להסתכל אחרת, לראות את המציאות נכון", "אדם מנקה משקפיים מלוכלכים ומרכיב אותם, והרחוב המטושטש מתחדד.", "A man [in a flat cap] cleaning his dirty glasses and putting them on, the blurred street becoming sharp and clear"),
    ("treasure", "לגלות מה שמסתתר בפנים, אוצר", "יד מנקה אבק מתיבת עץ ישנה, והעץ מבריק מתחתיו.", "A hand wiping thick dust off an old wooden box and revealing beautiful shining wood underneath"),
    ("studychild", "לימוד תורה, להעביר לדור הבא", "אבא וילד לומדים יחד מספר פתוח ליד מנורת שולחן.", "A father and son in everyday clothes and knitted kippot studying together from an open old book beside a table lamp"),
    ("deed", "מהראש אל הלב ואל המעשה", "אדם סוגר ספר, קם מהשולחן והולך לשטוף את הכלים במטבח.", "A man [in a small knitted kippah] closing a book, getting up from the desk and going to wash the dishes in the kitchen"),
    ("note", "מילה אחת כתובה, מסר אישי", "אדם מוצא בתיק שלו פתק קטן שמישהו השאיר לו, ומחייך.", "A man [in a cap] finding a small folded handwritten note in his bag and smiling, writing not readable"),
    ("roadtrip", "דרך ארוכה, מסע", "רכב נוסע בכביש מדברי בזריחה, מבט מהמושב הקדמי.", "View from the front seat of a car driving on a desert road toward the sunrise"),
    ("waiting", "לחכות, ציפייה, סבלנות", "אדם מחכה ברציף ומביט אל הכיוון שממנו תבוא הרכבת.", "A man [in a cap] waiting on an empty platform looking toward the direction the train will come from"),
    ("mirror", "להסתכל על עצמך ביושר", "אדם עומד מול מראה ומביט לעצמו בעיניים.", "View over the shoulder of a man in everyday clothes [and a small knitted kippah] standing in front of a mirror and looking himself in the eyes, soft morning light"),
    ("gift", "מתנה, מה שמסתתר בתוך העטיפה", "ידיים קטנות פותחות לאט עטיפה של מתנה.", "A child's hands slowly unwrapping a gift, soft window light"),
    ("key", "מפתח, משהו נפתח", "מפתח מסתובב במנעול ישן, והדלת נפתחת אל האור.", "Close view of a key turning in an old lock and the door opening toward the light"),
    ("flat", "תקר, תקלה בדרך", "רכב עצור בצד הדרך, ואדם מחליף גלגל.", "A car stopped at the side of an Israeli road in the morning, a man [in a cap] kneeling and changing a tire"),
    ("tear", "בכי, דמעות", "דמעה אחת יורדת על לחי של אדם מבוגר, מקרוב.", "Close view of a single tear on the cheek of an older man [in a flat cap], soft side light, dignified"),
    ("soldier", "חיילים, ביטחון, מסירות", "חייל בזריחה, עטוף בטלית, מתפלל ליד הרכב הצבאי, מהגב.", "An Israeli soldier wrapped in a prayer shawl drawn over his head praying at sunrise beside an army vehicle, seen from behind"),
]
BY_ID = {s[0]: s for s in S}


def prompt_for(s):
    return "%s. %s" % (people.dress(s[3]).rstrip("."), STYLE)


# המילים של כל סצנה. לפני || – ביטויים שאומרים בדיוק את הרעיון; אחרי || – מילים כלליות יותר, שנכנסות רק כשאין הצעה טובה מהן.
# ~ = כל סיומת קצרה, = לפני מילה: בלי אותיות שימוש ("=סדר" ולא "בסדר").
KEYS = {
    "struggle": "נלחם~ בעצמ~|להילחם בעצמ~|נגד עצמ~|מאבק פנימי|נאבק~ עם עצמ~|היצר|יצר הרע",
    "pulled": "מושכ~ אות~|מושך אותך|נגרר~|להיגרר|התמכר~|הרגל~ רע~",
    "tempt": "תאוות|התאוות|תאווה|פיתוי~|להתאפק|מתאפק~|מתפת~",
    "tired": "עייפ~|שחוק~|שחיק~|אין לי כוח|אין לך כוח|מותש~|יום קשה",
    "stuck": "=תקוע|=תקועה|=תקועים|נתקע~|להיתקע|לא זז|לא מתקדמ~",
    "anger": "כעס|לכעוס|כועס~|עצבים|עצבני~|מתעצבנ~|להתעצבן|מתפרצ~|להתפרץ|להתרגז|מעצבנ~",
    "pause": "לעצור רגע|לעצור לרגע|עוצרים לרגע|עוצר לרגע|תעצור לרגע|תעצרו רגע|לנשום|נשימה עמוקה|להירגע|נרגעת|נרגע|לנוח|מנוחה||לעצור|תעצור|תעצרו|עוצרים",
    "load": "לחצים|הלחצים|לחצי החיים|לחוצ~|טרדות|טרוד~|עומס~|בלאגן|מרוץ החיים|לחצים של היום||לחץ|דאגות|דאגה",
    "fear": "פחד|מפחד~|לפחד|פחדים|חשש~|חושש~|להסס|מהסס~",
    "unable": "לא מסוגל~|=לא בשבילי|גדול עליי|גדול עלי|קטן עליי|קטן עלי|לא בנוי לזה|להאמין בעצמ~|מאמינ~ בעצמ~|ביטחון עצמי||מסוגל~|=לא יכול|=לא יכולה|=לא יכולים",
    "guilt": "אשמה|חרטה|להתחרט|מתחרט~|רגשות אשם|טעיתי||הטעות שלנו|הטעות",
    "mask": "להעמיד פנים|מעמיד~ פנים|מסכה|מסכות|כלפי חוץ",
    "ego": "אגו|גאווה|גאוותן|ענווה|לשחרר|להשתחרר|תשתחרר~|להרפות|ביטול עצמי",
    "onelight": "להדליק את האור|להדליק את הטוב|להדליק אור|מדליקים אור|להתחיל מהטוב|מתחילים מהטוב|להוסיף אור|להוסיף טוב|מעט אור|נר אחד|אור קטן||=אור|האור|=נר|=הנר|להבה|להדליק",
    "dawnroom": "לסגת|נסוג~|לגרש את החושך|להתגבר על החושך|החושך עדיין|הופך את החושך||חושך|החושך",
    "passlight": "האור של מישהו|להאיר למישהו|להאיר לאחרים|להאיר לשני|להעביר את האור|להדליק מישהו|להדליק את השני",
    "streetwindow": "שעובר ברחוב|עוברים ברחוב|מסתכל מהחלון|להאיר החוצה|להאיר את הרחוב|מוציאים אותו החוצה|יוצא החוצה||ברחוב|החוצה|מבחוץ",
    "warmhands": "חום וחיות|התלהבות|חמימות|מחממ~|לחמם||=חום|=החום",
    "ember": "ניצוצ~|ניצוץ|גחלת|גחלים|לא כבה|עדיין בוער",
    "coldbench": "קר ורחוק|קרירות|אדיש~|אדישות|ריחוק|להתרחק|מתרחק~||=קור|=הקור|=קר|=קרים|=הקר",
    "guardflame": "נשמה|נשמתך|נשמתו|נשמתנו|נשמות||מה שיקר",
    "rockstep": "מכשול|מכשולים|קושי|קשיים|אתגר|אתגרים||הזדמנות|בעיה|בעיות",
    "falls": "ליפול ולקום|נופלים וקמים|נפילה|נפילות|להתרומם|שבע ייפול|קם שוב|נפלתם|נפלת||ליפול|לקום מחדש",
    "plant": "לצמוח|צומח~|צמיחה|להצמיח|לאט לאט|תהליך|סבלנות|סבלני~|לזרוע|זורע~|נבט||לגדול|גדילה",
    "crackflower": "תקווה|למרות הכל|ייאוש|להתייאש|מתייאש~|לא לוותר",
    "baker": "עבודה קשה|מאמץ|מאמצים|להתאמץ|מתאמצ~|השתדלות|להשתדל|עמל|יגיעה",
    "firststep": "צעד קטן|צעד אחד|צעד ראשון|הצעד הראשון|צעדים קטנים|להתחיל בקטן|אל תחכה|אל תחכו|להרגיש מוכן|פשוט תתחיל~|פשוט להתחיל||=צעד|=תתחיל|=תתחילו",
    "leavehome": "אזור הנוחות|לצאת מאזור|לצאת מהנוחות|הרגלים||הרגל שלך|=הרגל",
    "newpage": "התחלה חדשה|להתחיל מחדש|מתחיל~ מחדש|מתחילים מחדש|דף חדש|הזדמנות שנייה",
    "startline": "ניסיונות|עומד בניסיון|לעמוד בניסיון|מבחן||ניסיון",
    "dustyshoes": "יודעים מה נכון|יודע מה נכון|כבר יודע את זה|כבר יודעים את זה|לדחות|דוחה|דוחים|דחיינות",
    "bigstones": "לפני הכל|סדר עדיפויות|סדרי עדיפויות|מה קודם|הסדר הנכון|אלא הסדר||קודם כל|=הסדר|=סדר",
    "repair": "לתקן|תיקון|מתקנ~|לשקם",
    "build": "לבנות מחדש|קמים ובונים|בונים מחדש|להקים מחדש||לבנות|בונים",
    "wages": "=פועל|=הפועל|=פועלים|=הפועלים|שכר עבודה|לשלם לעובד",
    "broken": "לב שבור|שבורים|שבורה|שבור|נשבר~|להישבר|כאב לב|לב כואב||כאב|כואב",
    "prepare": "להתכונן|הכנה|להיערך|מתכוננ~|תתכוננ~",
    "oldtree": "שורשים|שורש|עץ השדה|=עצים||=עץ|פירות|=הפרי",
    "storm": "סערה|סערות|=גלים|=הגלים|ים סוער",
    "finish": "לנצח|ניצחון|מנצח~|להתמיד|התמדה|קו הסיום||להצליח|הצלחה",
    "carry": "יש לך כוח|כוחות הנפש|פוטנציאל|לשאת|בכל כוחי|בכל הכוח|מאזן הכוחות|כוח פנימי||כוחות|=כוח|הכוח",
    "distance": "בן זוג|בת זוג|בן הזוג|בת הזוג|זוגיות|ריב|לריב|מריבה|מריבות|ויכוח~|להתווכח|מתווכח~|בעל ואישה",
    "peace": "שלום בית|להתפייס|לפייס|לסלוח|סולח~|לבקש סליחה|סליחה|להשלים עם",
    "kneel": "להקשיב|מקשיב~|הקשיבו|הקשבה|בגובה העיניים||=לילד",
    "teacher": "ביקורת|להעיר למישהו|מעירים למישהו|תוכחה|להוכיח|בעדינות|שהוא טועה|תגידו טעית|להגיד טעית||תרמזו|רומז~|=לעובד",
    "grandpa": "כמו שאתה|כמו שאת|כמו שהוא|לאהוב|אהבה|אוהב~ אות~|ללא תנאי|בלי תנאי|חיבוק|מתחבק~|לחבק||באהבה|אוהב~",
    "question": "ילד שאל|ילד אחד שאל|הילד שאל|הנכד שאל|שאל את סבא|שאלה של ילד||=סבא|הסבא",
    "table": "סביב השולחן|כל המשפחה|ארוחת ערב|אמא ואבא|כיבוד הורים||המשפחה|=משפחה|הורים",
    "shoulder": "חבר אמיתי|חבר טוב|תופס חבר|להישאר לבד|תישאר לבד|שיחה אמיתית|חברות אמיתית||=לבד|=חבר|=חברים",
    "lifttogether": "ביחד|עבודת צוות|=צוות|בצוות|במערכה|כוח משותף||=יחד",
    "different": "אחדות|אחידות|שונים זה מזה|שונים לחלוטין|כל כך שונים|לחשוב את אותו דבר||שונים|=שונה",
    "airport": "געגוע~|להתגעגע|מתגעגע~|לא התראו|שנים רבות|אחרי שנים|נפגשים אחרי",
    "babyhand": "תינוק|תינוקות|נולד|נולדה|לידה",
    "fatherjump": "אמונה|להאמין|מאמינ~|לבטוח|לסמוך|סומכ~|ביטחון בה||ביטחון",
    "lostchild": "הצילני|הצילו|לזעוק|זעקה|זועק~|צעק מעומק הלב|צעקת הנשמה|לצעוק מעומק||צעקה|צעק|לצעוק",
    "album": "זיכרונות|מדור לדור|מאיפה באת|לזכור מאיפה|הבית שגדלת||לזכור|זיכרון|לשכוח|ששכח|שכח",
    "oldpiano": "בגיל שלי|מאוחר מדי|ככה אני|כבר לא משתנים|צריך להשתנות|להשתנות",
    "groceries": "לעזור|עוזר~|תעזור~|עזרה|להרים מישהו|להרים את השני|מרים~ את השני",
    "sitwith": "צרות של|צרה של|כאב של|הצער של|להיות לידו|להיות שם בשבילו|מי שלבד",
    "doorbag": "נתינה|חסד|גמילות חסדים|לתת בסתר|מתן בסתר|מעשה טוב|לתת לאחר",
    "cashier": "מילה טובה|חיוך|לחייך|מחייכ~|להגיד תודה|לומר תודה|לפרגן|מחמאה",
    "stairlight": "שליחות|השליחות|התפקיד שלך|התפקיד שלכם|מקום שאתה נמצא|איפה שאתה נמצא|המקום שלך|להאיר את המקום|להאיר את הסביבה||תפקיד|להאיר",
    "newplace": "מקום חדש|בית חדש|דירה חדשה|=לשכונה|שכן חדש|הגעתם למקום|הגעת למקום",
    "hospital": "=חולה|מחלה|חולים|רפואה שלמה|להחלים|להתרפא",
    "opendoor": "אורח|אורחים|לפתוח את הדלת|לפתוח דלת|הדלת נפתחת",
    "lateoffice": "קריירה|מהמשרד|במשרד|מקום העבודה|שעות נוספות||עבודה|לעבוד",
    "clockwatch": "להעביר שעות|להעביר את הזמן|להעביר את היום|לשרוף זמן",
    "bills": "פרנסה|חשבונות|משכנתא|חובות|מיליון שקל|דאגות כסף||כסף|=שקל",
    "craft": "משכורת|לעבוד באמת|חובה של כל עובד|מעסיק|ביושר|=יושר|אחריות||=עובד|=עובדים",
    "shop": "עסק|עסקים|ביזנס|מסחר|חנות|שגרה",
    "jam": "פקק|פקקים|עיכוב|עיכובים|משתבש|השתבש|להשתבש|תקלה",
    "missedtrain": "למהר|ממהר~|אין זמן|אין לי זמן|לרוץ אחרי|להספיק",
    "bread": "=לחם|=הלחם|=אוכל|=האוכל|לאכול|אוכלים|לברך|מברך|מברכים|מאכל|=הבטן|קלוריות|ברכת המזון",
    "wake": "לקום בבוקר|מודה אני|מתעורר~|להתעורר|קם בבוקר||=בבוקר|=הבוקר|מחר בבוקר",
    "screens": "=מסכים|=המסכים|מול המסך|למסך|טלפון|טלפונים|וואטסאפ|גולל~||=מסך|=המסך",
    "phonedown": "להתנתק|להיות נוכח|נוכחות|זמן איכות|להניח את הטלפון|לשים את הטלפון",
    "fence": "קנאה|מקנא~|לקנא|להשוות|משווה|משווים|הדשא של השכן",
    "keyboard": "לחיצה|מקלדת|מחשב||בפועל|למעשה",
    "tidy": "לעשות סדר|לסדר את|לנקות|=רעש|=הרעש|=ברעש",
    "leaf": "השגחה פרטית|השגחה|לא במקרה|לא מקרי|אין מקרה|לא קרה סתם|שום דבר לא סתם||=במקרה",
    "field": "מעומק הלב|לדבר עם השם|לדבר עם אלוקים|מילים שלך לאלוקים",
    "trainprayer": "שקט אמיתי|שקט פנימי|שקט בראש|לשקט הנפשי|השקט הנפשי|שקט נפשי|רגע של שקט||=שקט|=השקט|=לשקט",
    "balcony": "להודות|הודיה|אומרים תודה|לראות את הטוב|הכרת הטוב|הכרת תודה",
    "wayhome": "לחזור בתשובה|לעשות תשובה|עשרת ימי תשובה|תעשו תשובה|חוזרים הביתה|לחזור הביתה|חוזר הביתה|שחוזרים הביתה|בעל תשובה||=תשובה|=התשובה|=והתשובה|לחזור",
    "dance": "לרקוד|רוקד~|ריקוד|ריקודים|ברגליים|שמחה|לשמוח|שמחים||=שמח",
    "fork": "בחירה|לבחור|בוחר~|להחליט|החלטה|החלטות|מחליט~|פרשת דרכים|אין ברירה|ברכה וקללה",
    "glasses": "להסתכל אחרת|לראות אחרת|נקודת מבט|זווית אחרת|מבט חדש|משקפיים||שמתם לב|מפספס~|להסתכל",
    "treasure": "אוצר|אוצרות|מסתתר~|נסתר|פנימיות|מה שבפנים|לגלות את|לגלות||מבפנים",
    "studychild": "לדור הבא|ללמד את הילד~|לחנך|חינוך|חינוך הילדים||ללמוד|לומד~|לימוד",
    "deed": "מהראש ללב|מהראש אל הלב|ללב ולמעשה|לצבור ידע|ממחשבה למעשה|מהמחשבה למעשה||ידע",
    "note": "מכתב|מכתבים|פתק",
    "roadtrip": "=מסע|=המסע|לנסוע|נסיעה|דרך ארוכה|יוצאים לדרך|לצאת לדרך||=הדרך",
    "waiting": "לחכות|מחכה|מחכים|ציפייה|להמתין|ממתינ~",
    "mirror": "מול המראה|במראה|להסתכל במראה",
    "gift": "מתנה|מתנות|עטיפה|צלופן",
    "key": "=מפתח|=המפתח",
    "flat": "פנצר|פנצרים|תקר|להחליף גלגל",
    "tear": "דמעות|דמעה|=בכי|=הבכי|לבכות|=בוכה|=בוכים|=ובוכים|=בכה",
    "soldier": "=חייל|=חיילים|החיילים|לוחמים|מילואים",
}


def _rx(p):
    exact = p.startswith("=")
    p = p.lstrip("=").translate(FINALS).replace("~", "[א-ת]{0,4}")
    return re.compile(r"(?<![א-ת])%s%s(?![א-ת])" % ("" if exact else "[ומשהבכל]{0,3}", p))


_RX = {k: [[_rx(p) for p in part.split("|") if p] for part in (v.split("||") + [""])[:2]] for k, v in KEYS.items()}


def raised(text, start_before=None):
    """הסצנות שהמילים מעלות: [(עוצמה, מזהה)] מהמדויקת לכללית. start_before – הביטוי חייב להתחיל לפני המילה הזו."""
    ws = [norm(w) for w in text.split()]
    t = " ".join(ws)
    lim = len(" ".join(ws[:start_before])) if start_before else len(t)
    out = []
    for k, levels in _RX.items():
        best = 0.0
        for base, rx in zip((6.4, 4.4), levels):
            for r in rx:
                m = r.search(t)
                if m and m.start() < max(1, lim):
                    best = max(best, base + 0.35 * m.group(0).count(" ") + 0.01 * len(m.group(0)))
            if best:
                break
        if best:
            out.append((round(best, 2), k))
    out.sort(key=lambda h: -h[0])
    return out


# שאלה לתגובות, לפי הנושא שחוזר הכי הרבה בסרטון
Q = [
    ("איזה הרגל אחד הייתם רוצים לשחרר?", "pulled leavehome tempt lechlecha"), ("מה עוזר לכם להירגע ברגע של כעס?", "anger"), ("מה הדבר הטוב הקטן שתדליקו היום?", "onelight passlight streetwindow warmhands chanukah menorah"),
    ("איזה קושי הפך אצלכם למתנה?", "rockstep storm falls gift broken"), ("מתי הרגשתם שמשהו לא קרה סתם?", "leaf newplace"), ("מי הכי שונה מכם ובכל זאת הכי קרוב?", "different sukkah species camp"),
    ("איפה בעבודה שלכם יש רגע של משמעות?", "shop craft lateoffice wages laban clockwatch bikkurim"), ("מה עוזר לכם להניח את הדאגות לרגע?", "bills load baker"), ("איך אתם אוהבים שמעירים לכם?", "teacher"),
    ("מי הכי יודע להקשיב לכם?", "kneel"), ("מה הילדים שלכם לימדו אתכם לאחרונה?", "studychild question babyhand"), ("איזה משפט הכי עוזר אחרי ויכוח?", "distance peace"),
    ("מה הצעד הקטן שתתחילו בו השבוע?", "firststep newpage startline prepare"), ("מה הייתם עושים אם לא הייתם מפחדים?", "fear"), ("מתי אמרתם \"אני לא מסוגל\", ובסוף הצלחתם?", "unable"), ("מי החבר שתמיד מרים אתכם?", "shoulder finish lifttogether"),
    ("מתי מישהו עזר לכם בדיוק בזמן?", "groceries"), ("איזה רגע רגיל ביום שלכם מרגיש מיוחד?", "bread wake"), ("על מה אתם מתפללים השבוע?", "field prayer lostchild kotel shofar shema prince"),
    ("על מה אתם אומרים תודה היום?", "balcony"), ("מה אתם כבר יודעים, ועוד לא התחלתם לעשות?", "dustyshoes deed keyboard tefillin"), ("מה שימח אתכם השבוע?", "dance simchat"),
    ("לאן הייתם רוצים לחזור?", "wayhome airport"), ("מה הרגע האהוב עליכם בשבת?", "shabbat table"), ("מה לקחתם מהבית שבו גדלתם?", "album oldtree"),
    ("במה אתם הכי מתאמנים בסבלנות?", "plant waiting jam missedtrain flat stuck build"), ("איזו בחירה קטנה שינתה לכם יום שלם?", "fork"), ("מה השליחות שלכם במקום שבו אתם נמצאים?", "stairlight shaliach key"),
    ("כמה זמן אתם מצליחים בלי הטלפון?", "screens phonedown"), ("מתי גיליתם בעצמכם כוח שלא הכרתם?", "carry ember treasure guardflame"), ("איזה דבר קטן עשיתם השבוע בשביל מישהו?", "doorbag tzedakah opendoor abraham"),
    ("איפה אתם נלחמים בעצמכם יותר מדי?", "struggle"), ("איזו מילה טובה אתם זוכרים עד היום?", "cashier note"), ("מה נותן לכם תקווה?", "mashiach dawnroom crackflower destruction"),
    ("מתי אתם הכי אתם?", "mask grandpa mirror"), ("מי צריך עכשיו שתהיו לידו?", "sitwith coldbench hospital"), ("מתי בכי דווקא עזר לכם?", "tear"),
    ("איפה אתם מוצאים רגע של שקט?", "pause trainprayer tidy"), ("מה שמתם קודם השבוע?", "bigstones"), ("מה שיניתם בעצמכם אחרי שחשבתם שכבר מאוחר?", "oldpiano repair"),
    ("במה אתם הכי צריכים להאמין עכשיו?", "fatherjump roadtrip"), ("מה הכי קשה לכם לשחרר?", "ego fence"), ("מה אתם עושים כשהסוללה הפנימית נגמרת?", "tired"),
    ("מה עזר לכם פעם להודות בטעות?", "guilt"), ("על מה אתם מסתכלים היום אחרת מפעם?", "glasses"),
]
Q_OF = {k: q for q, ids in Q for k in ids.split()}