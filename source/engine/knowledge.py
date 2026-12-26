# -*- coding: utf-8 -*-
"""מאגר הדיוק: איך נראים באמת דברים מהתורה, מהמקדש ומהחגים.
כל מושג: מילות זיהוי, תיאור בעברית (מה רואים), הנחיה באנגלית ליצירת התמונה, ומה אסור שיופיע.
התיאורים כתובים כך שגם כלי ליצירת תמונות יבין אותם וגם חיפוש צילום אמיתי יעבוד."""
import people
from hebrew import PREFIX, norm

STYLE = ("Vertical 9:16 video, photorealistic, cinematic natural light, one single clear scene, slow gentle camera push-in, 5 seconds, "
         "modest dignified people, historically accurate setting. No text, no letters, no captions, no logos, no crosses, no halos, "
         "no churches, no angels with wings, no depiction of God.")

# (מזהה, ביטויים, עוצמה, תיאור בעברית, הנחיה באנגלית, אזהרה לדיוק). בסוגריים מרובעים: כיסוי הראש, שיוצא כשהאפשרות כבויה (people.py)
K = [
    # ---------- בית המקדש והמשכן ----------
    ("temple", ["בית המקדש", "בית מקדשנו", "בית מקדש", "המקדש", "במקדש", "למקדש", "לי מקדש", "לבנות מקדש", "מקדש ראשון", "מקדש שני", "הר הבית"], 10,
     "בית המקדש בירושלים כפי שמתואר במשנה: היכל גבוה ומלבני מאבן לבנה עם עיטורי זהב, חזית רחבה וגג שטוח, ולפניו מזבח אבן גדול עם כבש, באור בוקר.",
     "The Holy Temple (Beit HaMikdash) in ancient Jerusalem as described in the Mishnah: a tall rectangular sanctuary of white Jerusalem stone with gold ornament, "
     "wide flat facade, flat roof with a golden parapet, one very tall entrance opening with a golden vine above it, in front of it a huge square stone altar with a long ramp and rising smoke, "
     "wide stone courtyard, morning light over the hills of Jerusalem",
     "NOT a Greek or Roman temple: no triangular pediment, no rows of outer columns, no dome, no minaret, no church, no towers, no European hall"),
    ("destruction", ["חורבן", "חורבן הבית", "שנחרב", "להיחרב", "נחרב", "תשעה באב"], 10,
     "בית המקדש בירושלים עולה באש בלילה: היכל אבן לבנה גבוה ומלבני עם עיטורי זהב, להבות ועשן סביבו, מרחוק ובלי אנשים.",
     "The Holy Temple in ancient Jerusalem burning at night seen from a distance: a tall rectangular white stone sanctuary with gold ornament and a flat roof, flames and smoke rising, sorrowful atmosphere, no people",
     "NOT a Greek or Roman temple: no pediment, no outer columns, no dome, no church"),
    ("tabernacle", ["המשכן", "משכן", "אוהל מועד", "קרשי המשכן", "יריעות המשכן"], 10,
     "המשכן במדבר: אוהל מוארך של קרשים מצופים זהב ומעליו יריעות, בתוך חצר מוקפת קלעי שש לבנים, ולפניו מזבח נחושת. מסביב מדבר ואוהלי ישראל.",
     "The Tabernacle (Mishkan) in the Sinai desert: a long low rectangular tent sanctuary made of upright gold-plated boards covered with woven fabric and hide coverings, "
     "standing inside a rectangular courtyard fenced with white linen curtains on posts, a square copper altar with a ramp and a copper basin in the courtyard, Israelite tents all around, desert mountains, a pillar of soft cloud above",
     "NOT a stone building, no city, no dome, no pyramids"),
    ("menorah", ["מנורה", "המנורה", "קני המנורה", "מנורת הזהב"], 9,
     "מנורת הזהב של המקדש: שבעה קנים ישרים באלכסון, גביעים ופרחים, ושבע להבות שמן קטנות דולקות.",
     "The golden seven-branched Temple Menorah with seven oil lamps, straight diagonal branches according to Maimonides, small cups and flower ornaments, tall three-legged base, seven small steady oil flames, dark stone hall",
     "exactly seven branches, straight diagonal arms, oil flames and not wax candles"),
    ("ark", ["ארון הברית", "ארון העדות", "הכרובים", "כרובים"], 9,
     "ארון הברית: תיבת עץ מצופה זהב עם שני כרובי זהב על הכפורת, כנפיהם פרושות למעלה, ובדים ארוכים לנשיאה.",
     "The Ark of the Covenant: a rectangular gold-covered chest with two golden cherubim on the lid facing each other with wings spread upward, long gold-covered carrying poles, dark sacred chamber with soft light",
     "golden statuette cherubim only, no human angels"),
    ("tablets", ["לוחות הברית", "עשרת הדיברות", "עשרת הדברות", "הלוחות"], 9,
     "לוחות הברית: שני לוחות אבן ספיר מרובעים עם פינות ישרות, מוארים, על רקע הר סיני.",
     "The two Tablets of the Covenant: two square sapphire-blue stone tablets with straight square corners, softly glowing, on a rocky ledge of Mount Sinai with clouds",
     "square corners, NOT rounded tops, no Roman numerals, no readable letters"),
    ("altar", ["המזבח", "מזבח", "הקרבת קורבנות", "קורבנות", "קרבנות"], 7,
     "מזבח האבן הגדול בחצר המקדש: מרובע, עם כבש ארוך ואש בראשו.",
     "The large square stone altar in the courtyard of the ancient Jerusalem Temple, long stone ramp leading up, steady fire and smoke on top, white stone courtyard",
     "no animals being harmed, no blood, not a Greek altar"),
    ("kohen", ["כהן גדול", "הכהן הגדול", "כוהן גדול", "אהרון הכהן", "אהרן הכהן", "חושן", "בגדי כהונה"], 8,
     "הכהן הגדול בשמונה בגדים: מעיל תכלת, אפוד, חושן עם שתים-עשרה אבנים צבעוניות וציץ זהב על המצח.",
     "The High Priest (Kohen Gadol) of ancient Israel in his eight garments: long sky-blue robe with bells at the hem, woven colorful ephod, golden breastplate with twelve different gemstones in four rows of three, white linen turban with a golden plate on the forehead, full beard",
     "NOT a bishop or pope, no mitre hat with cross, no cross"),
    ("kotel", ["הכותל", "כותל", "הכותל המערבי"], 8,
     "הכותל המערבי: אבני הכותל הגדולות מקרוב, פתקים בין האבנים ואדם מתפלל.",
     "The Western Wall in Jerusalem: close view of the huge ancient stones with small folded notes in the cracks, a man in everyday clothes and a hat praying with his hand on the stones, early morning",
     "real Western Wall stones"),
    ("jerusalem", ["ירושלים"], 5,
     "ירושלים העתיקה: בתי אבן בהירה על ההרים באור זהוב של שקיעה.",
     "Ancient Jerusalem: pale stone houses and walls on the Judean hills in golden sunset light", "no domes, no minarets, no churches"),

    # ---------- משה, מצרים ויציאת מצרים ----------
    ("bush", ["הסנה", "סנה", "סנה בוער", "מי אנוכי", "מי אנכי", "מי אני שאלך", "אהיה עמך", "של נעליך"], 10,
     "משה הרועה עומד יחף במדבר מול סנה קטן שבוער באש ואינו נשרף, מקל רועים בידו והצאן מאחור.",
     "Moses as a humble shepherd [in a cloth turban] in the rocky Sinai desert at dusk, standing barefoot at a distance before a small thorn bush wrapped in bright fire while its branches and leaves stay fresh and whole, shepherd staff in hand, sheep behind him, awe on his face",
     "simple shepherd clothes, no crown, no palace, no Pharaoh, no figure inside the fire"),
    ("moses", ["משה רבינו", "משה רבנו", "משה"], 6,
     "משה רבינו: איש מכובד עם זקן, בגלימת צמר פשוטה ומטה בידו, במדבר סיני.",
     "Moses: a dignified bearded man in a simple woolen robe [and a cloth turban] holding a wooden staff, rocky Sinai desert, seen from a respectful distance", "no horns, no halo, no crown"),
    ("basket", ["התיבה ביאור", "תיבת גומא", "התינוק ביאור", "ביאור", "היאור"], 7,
     "תיבת גומא קטנה צפה בין קני הסוף על שפת היאור, אור בוקר רך על המים.",
     "A small papyrus basket sealed with pitch floating among the reeds at the edge of the Nile in ancient Egypt, soft morning light on the water", "ancient Egypt, no modern objects"),
    ("pharaoh", ["פרעה", "לפרעה", "ארמון פרעה"], 7,
     "משה ואהרן עומדים זקופים בארמון מצרי עתיק מול פרעה היושב על כיסאו.",
     "Moses and Aaron, two bearded Hebrew men in simple robes [and cloth turbans] with a wooden staff, standing upright before Pharaoh in a striped linen headcloth on his throne in an ancient Egyptian palace with painted columns, viewed from behind the two brothers",
     "ancient Egyptian palace, not a European king, no idols in focus"),
    ("slavery", ["השעבוד", "שעבוד", "עבדים", "עבדות", "סבלות", "חומר ולבנים", "חומר ובלבנים", "עבודת פרך"], 7,
     "בני ישראל עובדים בפרך במצרים: ידיים מכינות לבני חומר בשמש הלוהטת.",
     "Hebrew slaves [in cloth head wraps] in ancient Egypt making mud bricks under a burning sun, close view of tired hands shaping clay bricks, dust in the air", "ancient Egypt, dignified, no violence, no pyramids made of bricks"),
    ("plagues", ["מכות מצרים", "עשר המכות", "עשר מכות", "עשרת המכות", "המכות"], 7,
     "משה ואהרן עומדים מול ארמון פרעה, המטה מורם, ושמיים כבדים וקודרים נסגרים מעל מצרים.",
     "Two bearded Hebrew men in simple robes [and cloth turbans], one raising a wooden staff, standing before a huge ancient Egyptian palace gate while heavy dark storm clouds close over the city", "ancient Egypt, no single plague shown, dignified"),
    ("blood", ["מכת דם", "הדם", "דם"], 8,
     "מימי היאור הופכים לאדומים בזמן שאהרן מכה במים במטה, ומשה עומד לידו.",
     "The Nile river in ancient Egypt turning deep red as a bearded Hebrew man [in a cloth turban] touches the water with a wooden staff, his brother [in a cloth turban] standing beside him, astonished Egyptians in plain white linen clothes far behind", "ancient Egypt, red water only, no wounds"),
    ("lice", ["מכת כינים", "כינים"], 7, "עפר הארץ במצרים מתרומם כמו ענן רוחש סביב אנשים נבוכים.", "The dust of the ground in ancient Egypt rising like a living swarm around bewildered Egyptians in plain white linen clothes, seen from a distance", "ancient Egypt"),
    ("wild", ["מכת ערוב", "ערוב"], 7, "חיות טרף הולכות ברחוב של עיר מצרית עתיקה וריקה.", "Lions, wolves and bears walking through an empty street of an ancient Egyptian city", "ancient Egypt, no attack"),
    ("locust", ["מכת ארבה", "ארבה", "הארבה"], 8, "ענן ארבה ענק מכסה את השמיים מעל שדות מצרים.", "A gigantic cloud of locusts covering the sky above the green fields of ancient Egypt", "ancient Egypt"),
    ("darkplague", ["מכת חושך"], 9, "בית מצרי בחושך סמיך, ולידו בית עברי עם אור בחלון.", "Thick black darkness over an ancient Egyptian street while warm light shines from the window of one Hebrew house", "ancient Egypt"),
    ("boils", ["מכת שחין", "שחין"], 8, "משה זורק מלוא חופניים פיח אל השמיים, והאבק השחור מתפשט מעל מצרים.",
     "Moses, a dignified bearded Hebrew man in a simple robe [and a cloth turban], throwing two handfuls of black furnace soot toward the sky before an ancient Egyptian palace, the dark dust spreading in the wind", "ancient Egypt, no wounds or sick bodies shown"),
    ("cattle", ["מכת דבר"], 7, "שדה מרעה מצרי שקט וריק, ומעבר לגבול עדרי בני ישראל רועים בשלווה.", "An empty silent pasture in ancient Egypt, and in the distance the healthy flocks of the Hebrews grazing in the green land of Goshen", "ancient Egypt, no dead animals shown"),
    ("firstborn", ["מכת בכורות", "בכורות מצרים", "ליל חצות", "כחצות הלילה"], 9, "חצות הלילה במצרים: בית עברי עם סימן על המשקוף ואור חם בפנים, והרחוב חשוך ודומם.",
     "Midnight in ancient Egypt: a simple Hebrew house with a reddish mark on the doorposts and lintel, warm light and a family [with covered heads] eating matzah inside, the street outside dark and silent", "no figures of death, no bodies, dignified"),
    ("frogs", ["צפרדע", "צפרדעים", "מכת צפרדע", "מכת צפרדעים"], 8,
     "אלפי צפרדעים יוצאות מהיאור וממלאות את רחובות מצרים העתיקה.",
     "Thousands of frogs coming out of the Nile and filling a street of an ancient Egyptian city", "ancient Egypt, natural frogs"),
    ("hail", ["ברד", "מכת ברד", "אש בתוך הברד"], 9,
     "ברד כבד יורד על שדות מצרים, ובתוך כל גוש קרח בוערת להבה קטנה של אש.",
     "Heavy hail falling on the fields of ancient Egypt, each large ice stone has a small living flame of fire burning inside it, dark stormy sky, fire and ice together", "fire inside the ice, ancient Egypt"),
    ("staff", ["מטה משה", "מטה האלוקים", "המטה של משה"], 6,
     "מטה עץ פשוט ביד של משה, על רקע מדבר.", "Close view of a strong hand holding a simple wooden shepherd staff, desert background, warm light", "no serpent pole symbol"),
    ("exodus", ["יציאת מצרים", "יצאו ממצרים", "בצאתם ממצרים"], 8,
     "בני ישראל יוצאים ממצרים: המוני משפחות צועדות במדבר עם צרורות ומצות, ולפניהן עמוד ענן.",
     "The Exodus: a great multitude of Hebrew families [in turbans and head wraps] walking out of ancient Egypt into the desert carrying bundles and children, a pillar of cloud ahead of them, sunrise", "ancient clothing, no modern objects"),
    ("trapped", ["מול הים", "הים לפניהם", "הים מלפניהם", "הים מלפנים", "המצרים מאחור", "המצרים מאחוריהם", "המצרים רודפים", "מצרים נוסע אחריהם"], 8.4,
     "עם ישראל עומד על שפת הים, ומרחוק מתקרבות מרכבות המצרים.",
     "Families in simple ancient robes [and head wraps] crowded together on the shore of a wide stormy sea, seen from behind and above, and far away in the desert a long cloud of dust with ancient Egyptian horse chariots approaching, tense heavy sky",
     "ancient Egypt, the sea is whole and not split yet, no boats, no modern items"),
    ("moses_sea", ["משה מתפלל", "משה התפלל", "משה צועק", "משה צעק", "מה תצעק אליי", "מה תצעק אלי"], 8.6,
     "משה עומד על שפת הים וידיו נשואות לשמיים בתפילה.",
     "Moses: a dignified bearded man in a simple woolen robe [and a cloth turban], seen from behind, standing on the shore of a wide stormy sea with both hands raised to the sky in prayer, a wooden staff lying on the sand beside him, dramatic clouds",
     "the sea is whole and not split yet, no horns, no halo, no crown, no book"),
    ("nachshon", ["נחשון", "קפץ למים", "קפץ לים", "נכנס לים", "נכנס למים", "צווארו"], 9.2,
     "נחשון נכנס לבדו אל הים, והמים כבר מגיעים עד צווארו.",
     "One man in simple ancient Hebrew robes [and a cloth turban] walking alone into a deep stormy sea, seen from behind, only his [turbaned] head and shoulders above the water, waves around him, a ray of light breaking through heavy clouds",
     "the sea is whole and not split yet, one man only, no boat, no modern swimwear"),
    ("sea", ["קריעת ים סוף", "ים סוף", "הים נבקע", "נבקע הים", "בוקע את הים", "בקע את הים", "קרע את הים", "קורע את הים", "הים נקרע"], 9,
     "ים סוף נבקע: שתי חומות מים גבוהות ובני ישראל צועדים ביניהן על קרקע יבשה.",
     "The splitting of the Red Sea: two towering walls of blue sea water and a wide dry path of sand between them, the people of Israel [in robes and cloth turbans] walking on the dry sand, light at the far end", "dry path, ancient clothing"),
    ("sinai", ["הר סיני", "מתן תורה", "מעמד הר סיני", "תורה מסיני", "למשה מסיני", "סיני"], 9,
     "מעמד הר סיני: הר מדברי אפוף עשן, ענן וברקים, והעם כולו עומד למרגלותיו.",
     "The giving of the Torah at Mount Sinai: a desert mountain wrapped in smoke, cloud and lightning, a huge crowd of Israelites [in robes and head wraps] standing at its foot looking up", "no figure on the mountain, no face in the clouds"),
    ("midwives", ["שפרה ופועה", "המיילדות", "מיילדות"], 8, "שתי מיילדות עבריות מחזיקות תינוק עטוף, בבית קטן ומואר בנר, בלילה.",
     "Two modest Hebrew midwives with covered hair holding a wrapped newborn baby in a small mud-brick house lit by one oil lamp at night, ancient Egypt", "ancient Egypt, modest, no violence"),
    ("batya", ["בת פרעה", "בתיה"], 9, "בת פרעה מושיטה יד אל תיבה קטנה שבין קני הסוף ביאור.",
     "The daughter of Pharaoh in a white linen dress on the bank of the Nile, stretching out her hand toward a small papyrus basket among the reeds, morning light", "ancient Egypt, modest dress"),
    ("song", ["שירת הים", "אז ישיר", "מרים הנביאה"], 8, "נשות ישראל עם תופים על שפת הים אחרי קריעת ים סוף, מרחוק, בזריחה.",
     "Hebrew women in modest ancient robes and head coverings holding hand drums on the sea shore after the crossing, seen from a distance from behind, sunrise over the water", "modest clothing, covered hair"),
    ("amalek", ["עמלק", "מלחמת עמלק", "ידי משה"], 8, "משה יושב על אבן בראש גבעה וידיו מורמות, ואהרן וחור תומכים בהן משני הצדדים.",
     "Moses [in a cloth turban] sitting on a stone on top of a hill with both hands raised to heaven, Aaron and Hur [in cloth turbans] supporting his arms from both sides, desert valley below at sunset", "no battle gore, no halo"),
    ("jethro", ["יתרו", "חותן משה", "שרי אלפים"], 6, "משה יושב ושופט את העם, ותור ארוך של אנשים מחכה מולו מהבוקר עד הערב.",
     "Moses [in a cloth turban] sitting and judging the people in the desert camp, a very long line of Israelites [in robes and head wraps] waiting before him, an older man in Midianite robes [and a turban] watching with concern", "ancient desert camp"),
    ("halfshekel", ["מחצית השקל", "חצי שקל", "חצי השקל"], 9, "מחצית השקל: מטבע כסף עתיק על כף יד פתוחה, זוהר כמו אש קטנה.",
     "An ancient silver half shekel coin resting on an open palm, glowing with warm light like a small fire", "no portrait and no emperor on the coin, no readable letters"),
    ("incense", ["הקטורת", "קטורת", "מזבח הזהב"], 8, "מזבח הזהב הקטן בהיכל, ועשן הקטורת עולה ממנו ישר למעלה כמו עמוד.",
     "The small square golden incense altar inside the ancient Jerusalem sanctuary, one straight column of fragrant smoke rising from it", "small square golden altar with four corners raised, no church censer"),
    ("laver", ["הכיור", "כיור הנחושת", "מראות הצובאות"], 7, "כיור נחושת גדול ומבריק בחצר המשכן, ומים זכים זורמים ממנו.",
     "A large shining copper basin with taps in the courtyard of the desert Tabernacle, clear water flowing from it", "ancient copper basin, white linen courtyard curtains behind"),    ("manna", ["המן", "ירידת המן"], 7,
     "המן במדבר: גרגרים לבנים קטנים כמו טל מכסים את החול בבוקר, ומשפחות אוספות אותם לכדים.",
     "The manna in the desert: small white seeds like frost covering the sand at dawn, Israelite families [in robes and head wraps] gathering it into clay jars", "ancient desert camp"),
    ("calf", ["עגל הזהב", "העגל", "חטא העגל"], 6,
     "לוחות אבן שבורים למרגלות הר סיני, אבק ואור קשה.", "Broken square stone tablets lying at the foot of a desert mountain, dust and harsh light", "no idol in the picture, square tablets"),
    ("cloud", ["ענני הכבוד", "עמוד הענן", "עמוד האש"], 7,
     "עמוד ענן גבוה מוביל את מחנה ישראל במדבר.", "A tall pillar of soft cloud leading the camp of Israel through the desert, rows of tents", "no face in the cloud"),

    # ---------- בראשית והאבות ----------
    ("creation", ["בריאת העולם", "בראשית ברא", "ששת ימי בראשית", "ויהי אור", "יהי אור"], 7,
     "אור ראשון פורץ מעל מים וחושך.", "First light breaking over dark endless water, creation of the world, mist and glowing horizon", "no figures"),
    ("eden", ["גן עדן", "עץ הדעת", "אדם הראשון", "אדם וחוה"], 7,
     "גן עדן: עצי פרי עשירים, נהר שקט ואור רך בין העלים.", "The Garden of Eden: rich fruit trees, a calm river and soft light through the leaves, peaceful animals", "no people, no nudity, no snake with apple cliche"),
    ("noah", ["תיבת נח", "נח", "המבול", "מבול"], 7,
     "תיבת נח: תיבת עץ ענקית ומלבנית על מי המבול, גשם כבד ואור רחוק באופק.",
     "Noah's Ark: a huge rectangular three-storey wooden ark, box shaped, floating on stormy flood water, heavy rain, a ray of light on the horizon", "box shaped ark, not a pointed ship"),
    ("rainbow", ["הקשת בענן", "קשת בענן"], 7, "קשת צבעונית בין עננים אחרי הגשם, מעל הרים.", "A natural rainbow between clouds after rain over green mountains", "natural rainbow"),
    ("babel", ["מגדל בבל"], 7, "מגדל בבל: מגדל מדורג מלבנים, אלפי בונים קטנים סביבו.", "The Tower of Babel: a huge unfinished stepped brick ziggurat in ancient Mesopotamia with many tiny builders", "mesopotamian"),
    ("abraham", ["אברהם אבינו", "אברהם", "אברם", "הכנסת אורחים", "באוהל אברהם"], 7,
     "אברהם אבינו, זקן עם זקן לבן, יושב בפתח אוהל פתוח במדבר ורץ לקבל אורחים.",
     "Abraham, an old man with a white beard in simple desert robes [and a cloth turban], running out of his large open tent to welcome three travelers [in desert head wraps] in the heat of the day, terebinth trees", "ancient Near East, ordinary travelers without wings"),
    ("stars", ["כוכבי השמים", "ספור הכוכבים", "וספור הכוכבים", "כוכבים"], 6,
     "שמי לילה מלאי כוכבים מעל מדבר שקט, ואדם עומד ומביט למעלה.", "A man in ancient robes [and a cloth turban] seen from behind, looking up at a sky full of stars above a quiet desert", "natural stars"),
    ("akeda", ["העקדה", "עקידת יצחק", "עקדת יצחק", "הר המוריה"], 7,
     "אברהם ויצחק הולכים יחד אל ההר, שניהם מהגב, עצים על כתפו של יצחק.", "Abraham and Isaac [in robes and cloth turbans] seen from behind walking together toward a mountain at dawn, the son carrying wood on his shoulder", "calm, no knife, no violence"),
    ("isaac", ["יצחק אבינו", "חפר בארות", "הבארות", "באר"], 5,
     "באר אבן עתיקה במדבר ומים צלולים נשאבים ממנה בדלי.", "An ancient stone well in the desert, clear water drawn up in a leather bucket", "ancient"),
    ("ladder", ["סולם יעקב", "חלום יעקב", "ויחלום", "סולם"], 8,
     "יעקב ישן במדבר על אבן, וסולם של אור עולה מהארץ אל השמים.", "Jacob [in a cloth turban] sleeping on the ground in the desert with a stone under his head, a tall ladder of light rising from the earth into the starry sky", "no winged angels, no figure at the top"),
    ("jacob", ["יעקב אבינו", "יעקב"], 5, "יעקב אבינו, זקן מכובד בגלימה פשוטה, ליד אוהל וצאן.", "Jacob, a dignified bearded man in simple ancient robes [and a cloth turban] beside a tent and a flock of sheep", "ancient Near East"),
    ("laban", ["אצל לבן", "לבן הארמי", "צאן לבן", "בבית לבן"], 8, "יעקב אבינו רועה את הצאן בשדה פתוח ביום חם, מקל רועים בידו.", "Jacob, a strong bearded man in simple ancient robes [and a cloth turban], tending a large flock of sheep in an open field under a hot sun, wooden shepherd staff in his hand", "ancient Near East"),
    ("prince", ["בן מלך", "בן המלך", "בנו של המלך"], 7, "בן מלך בבגדים קרועים ובלויים עומד מול שער הארמון של אביו.", "A young man in torn dusty clothes [and a worn cloth cap] standing before the high gate of his father's royal palace after years of wandering, seen from behind, warm evening light", "ancient palace, no crosses"),
    ("wrestle", ["ויאבק", "נאבק עם המלאך", "המאבק עם המלאך"], 7, "שתי דמויות נאבקות בלילה על גדת נחל, צלליות בלבד.", "Two silhouettes [in head wraps] wrestling at night on the bank of a stream, dawn beginning, seen from afar", "no wings"),
    ("rachel", ["רחל אמנו", "קבר רחל"], 6, "קבר רחל: מבנה אבן קטן עם כיפה ליד הדרך, עץ זית לידו.", "Rachel's Tomb: a small old stone building with a dome beside a road near Bethlehem, an olive tree beside it", "traditional building"),
    ("joseph_coat", ["כתונת הפסים", "כותונת הפסים", "כתונת פסים"], 7, "כתונת פסים צבעונית מוטלת על החול ליד בור מים יבש.", "A colorful striped woolen robe lying on the sand beside a dry stone pit in the wilderness", "ancient"),
    ("joseph_brothers", ["אני יוסף", "יוסף ובנימין", "נופלים זה על צווארו", "על צווארי בנימין", "ויפול על צווארי", "יוסף והאחים", "האחים של יוסף", "צווארו"], 9,
     "יוסף, משנה למלך מצרים בבגדי שש מצריים, מחבק בבכי את אחיו באולם מצרי עתיק.",
     "Joseph, viceroy of ancient Egypt in white linen Egyptian garments with a gold collar [and a linen headcloth], embracing his brother Benjamin who wears a simple Hebrew shepherd robe [and a cloth turban], both weeping, ancient Egyptian hall with painted columns",
     "Joseph is an Egyptian viceroy, NOT a European king, no crown with points"),
    ("joseph", ["יוסף הצדיק", "יוסף"], 6, "יוסף בבגדי שר מצרי, באולם מצרי עתיק, מביט בחלונות אל מחסני החיטה.",
     "Joseph as viceroy of ancient Egypt in white linen garments[, a linen headcloth] and a gold collar, overlooking huge grain stores", "ancient Egyptian, not a European king"),
    ("joseph_pharaoh", ["פרעה", "לפרעה", "חלומות פרעה", "חלום פרעה"], 7, "יוסף הצעיר עומד מול פרעה היושב על כיסאו בארמון מצרי עתיק, ופותר את חלומו.",
     "Young Joseph, a bearded Hebrew man in simple clean linen clothes [and a linen cap], standing calmly before Pharaoh in a striped linen headcloth on his throne in an ancient Egyptian palace with painted columns, speaking with one open hand", "ancient Egyptian palace, not a European king, no idols in focus"),
    ("pit", ["הבור", "לבור"], 5, "בור מים עמוק ויבש במדבר, מבט מלמעלה אל תחתיתו ואור נכנס.", "View down into a deep dry stone cistern in the wilderness, a ray of light entering", "no person harmed"),
    ("dream", ["שבע הפרות", "שבע פרות", "שיבולים", "שבע השיבולים"], 6, "שבע שיבולים מלאות זהובות ולידן שבע שיבולים דקות ושדופות.", "Seven full golden ears of grain beside seven thin withered ears, field in ancient Egypt", "natural"),
    ("wagons", ["העגלות", "עגלות"], 5, "עגלות עץ מצריות רתומות לשוורים בדרך מדברית.", "Ancient Egyptian wooden ox carts traveling on a desert road", "ancient"),
    ("goshen", ["ארץ גושן", "גושן"], 5, "ארץ גושן: מרעה ירוק ליד הנילוס, עדרי צאן ואוהלים.", "The land of Goshen: green pasture near the Nile with flocks of sheep and Hebrew tents", "ancient"),
    ("camp", ["מחנה ישראל", "דגלי המחנה", "דגלי השבטים", "מה טובו אוהליך", "בלעם"], 7, "מחנה ישראל במדבר מלמעלה: שורות אוהלים מסודרות סביב המשכן, ולכל שבט דגל משלו.",
     "View from a cliff over the camp of Israel in the desert: orderly rows of tents by tribes around the Tabernacle in the center, a colored banner for each tribe, sunrise", "tents, no buildings, no readable letters on the banners"),
    ("rock", ["מי מריבה", "הכה בסלע", "היכה בסלע", "מים מן הסלע", "מים מהסלע", "בארה של מרים"], 8, "מים פורצים מסלע במדבר, והעם עומד סביבו עם כדים.",
     "Clear water bursting out of a rock in the desert, thirsty Israelites [in robes and head wraps] gathering around with clay jars", "ancient clothing"),
    ("heifer", ["פרה אדומה", "הפרה האדומה"], 9, "פרה אדומה אחת, בצבע אחיד לגמרי, עומדת בשדה מול הרי ירושלים.",
     "One cow of a perfectly uniform red-brown color standing in a field facing the Judean hills, soft light", "uniform red-brown color, no yoke, no harm"),
    ("nebo", ["הר נבו", "ראש הפסגה"], 8, "משה עומד על ראש הר נבו, מהגב, ומביט אל ארץ ישראל שמעבר לירדן.",
     "Moses [in a cloth turban] seen from behind standing on the top of Mount Nebo, leaning on his staff and looking over the Jordan valley toward the Land of Israel at golden hour", "ancient landscape, no modern buildings"),
    ("shemitah", ["שמיטה", "השמיטה", "שנת השמיטה", "היובל"], 7, "שדה בשנת שמיטה: שער פתוח, עשבי בר בין השורות, ואיש לא עובד בו.",
     "An unworked field in the Land of Israel in the sabbatical year, an open wooden gate, wild plants between the old rows, peaceful evening light", "no tractors, no workers"),
    ("bikkurim", ["ביכורים", "הביכורים", "הפירות הראשונים", "ראשית פרי"], 8, "סל קש ובו ביכורים: חיטה, שעורה, ענבים, תאנים, רימונים, זיתים ותמרים, בידיים של איש שעולה לירושלים.",
     "A woven basket filled with wheat, barley, grapes, figs, pomegranates, olives and dates carried in the hands of a farmer in ancient robes [and a cloth turban] walking up toward Jerusalem", "only the seven species, ancient clothing"),
    ("lechlecha", ["לך לך", "מארצך וממולדתך", "מבית אביך"], 8, "אברהם ושרה יוצאים לדרך: גמלים, אוהלים ארוזים וצאן, והבית העתיק נשאר מאחור.",
     "Abraham [in a cloth turban] and Sarah with covered hair setting out on a long journey from ancient Mesopotamia with camels, packed tents and flocks, seen from behind, the old city left behind, sunrise ahead", "ancient Near East, modest"),
    ("ephraim", ["אפרים ומנשה", "המלאך הגואל", "שיכל את ידיו"], 9, "יעקב הזקן מניח ידיים מוצלבות על ראשי שני נכדיו, אפרים ומנשה, ויוסף עומד לידם.",
     "The elderly Jacob with a long white beard [and a cloth turban] sitting on his bed, laying his crossed hands on the heads of his two young grandsons Ephraim and Manasseh [in small cloth caps], Joseph in Egyptian linen [and a linen headcloth] standing beside him", "hands crossed over each other, no angels"),    ("spies", ["המרגלים", "מרגלים", "אשכול ענבים"], 7, "שני אנשים נושאים על מוט אשכול ענבים ענק.", "Two men in ancient robes [and cloth turbans] carrying an enormous cluster of grapes on a wooden pole between them, hills of the Land of Israel", "ancient"),
    ("korach", ["קורח", "ותפתח הארץ"], 6, "אדמת מדבר נבקעת לסדק עמוק, אבק עולה.", "Desert ground splitting open into a deep crack, dust rising, tents far away", "no people falling"),
    ("landisrael", ["ארץ ישראל", "ארץ זבת חלב ודבש", "שבעת המינים", "הארץ המובטחת"], 6, "נוף ארץ ישראל: טרסות, עצי זית וגפנים באור זהוב.", "Landscape of the Land of Israel: stone terraces, olive trees and vineyards in golden light", "natural"),

    # ---------- חגים ----------
    ("chanukah", ["נר חנוכה", "נרות חנוכה", "חנוכייה", "חנוכיה", "החנוכיה", "חנוכה", "פך השמן"], 8,
     "חנוכייה דולקת בפתח בית בלילה: שמונה נרות שמן בשורה אחת ישרה ושמש, והאור נופל על הרחוב החשוך.",
     "A Chanukah menorah lit at the doorway of a home at night: eight oil lights in one straight even row plus a separate helper light, warm light falling on the dark street outside",
     "eight lights at equal height plus one helper light, not a seven-branched menorah"),
    ("maccabees", ["המכבים", "מכבים", "החשמונאים", "חשמונאים", "יוונים", "היוונים"], 7, "קבוצה קטנה של לוחמים יהודים בהרי יהודה בזריחה.", "A small group of Jewish Maccabee fighters [in simple helmets and head wraps] with simple shields on the Judean hills at sunrise, seen from behind", "no crosses, no Roman legion symbols"),
    ("roshhashana", ["ראש השנה", "יום הדין"], 6, "שולחן ראש השנה: תפוח, צלוחית דבש ורימון פתוח על מפה לבנה.",
     "A Rosh Hashanah table: a red apple, a small glass bowl of honey with honey dripping from a spoon, and an open pomegranate on a white tablecloth, warm light", "natural, no text"),
    ("shofar", ["שופר", "השופר", "תקיעת שופר", "תקיעת השופר", "לתקוע בשופר"], 9, "יהודי עטוף בטלית תוקע בשופר בבית כנסת.", "A man in everyday clothes wrapped in a white prayer shawl drawn over his head, blowing a ram's horn shofar in a warm synagogue", "natural ram horn, synagogue without images"),
    ("yomkippur", ["יום כיפור", "יום הכיפורים", "כל נדרי", "תפילת נעילה", "נעילה"], 8, "מתפללים בטליתות לבנות לפני ארון קודש פתוח עם ספרי תורה לבנים.", "Men of all ages in white prayer shawls and white kippot standing before an open Torah ark with white-covered Torah scrolls, solemn synagogue at sunset", "no church elements"),
    ("species", ["ארבעת המינים", "ארבע מינים", "ארבעה מינים", "לולב", "אתרוג"], 9, "ידיים אוחזות את ארבעת המינים: לולב ישר עם הדסים וערבות, ואתרוג צהוב צמוד אליו.",
     "Close view of a man's hands holding the four species of Sukkot: one straight closed green palm frond bound with three myrtle branches and two willow branches, and a yellow etrog beside it, inside a green sukkah", "one closed palm frond, etrog is not a lemon in a bowl"),
    ("sukkah", ["סוכה", "בסוכה", "סוכות"], 8, "סוכה מקושטת עם סכך ירוק, ואור כוכבים בין הענפים; אתרוג ולולב על השולחן.", "A decorated sukkah at night with a roof of green branches, stars visible between them, a yellow etrog and a green lulav on the table", "leafy roof"),
    ("simchat", ["שמחת תורה", "הקפות"], 8, "גברים וילדים רוקדים בשמחה עם ספרי תורה.", "Joyful men and boys of all ages in festive everyday clothes and colourful knitted kippot dancing in a circle holding Torah scrolls in velvet covers", "men only, Torah scrolls in covers"),
    ("purim", ["פורים", "המגילה", "אסתר המלכה", "מרדכי היהודי", "מרדכי ואסתר", "מרדכי"], 7, "מגילת אסתר פתוחה על שולחן, רעשן ומשלוח מנות.", "An open handwritten Esther scroll on a wooden table with a wooden grogger and a basket of food gifts", "scroll parchment"),
    ("pesach", ["פסח", "ליל הסדר", "מצה", "ההגדה", "הגדה של פסח"], 7, "שולחן ליל הסדר: שלוש מצות עגולות עבודת יד, כוסות יין וקערה.", "A Passover Seder table with three round handmade shmura matzot, silver wine cups and a Seder plate, warm candle light", "round handmade matzah, no bread"),
    ("lag", ["לג בעומר", "רבי שמעון בר יוחאי", "מדורה"], 7, "מדורה גדולה בלילה וסביבה ילדים ומשפחות.", "A big bonfire at night with families and children [in caps and kippot] around it", "Lag BaOmer"),
    ("shavuot", ["חג השבועות", "בחג השבועות"], 6, "ספר תורה פתוח ולידו פרחים וירק.", "An open Torah scroll surrounded by flowers and greenery in a synagogue", "parchment"),

    # ---------- מצוות וחיי יהדות ----------
    ("shabbat", ["נרות שבת", "שולחן שבת", "ליל שבת", "קידוש", "שבת קודש", "חלות"], 8, "נרות שבת דולקים על שולחן ערוך עם שתי חלות מכוסות וגביע יין.", "Lit Shabbat candles on a white tablecloth with two covered challah loaves and a silver kiddush cup, warm home at dusk", "home setting"),
    ("tefillin", ["תפילין", "הנחת תפילין"], 8, "יד קשורה ברצועות תפילין שחורות, מקרוב.", "Close view of a man's arm wrapped with black leather tefillin straps, black cube box on the upper arm, soft morning light", "accurate black tefillin"),
    ("mezuzah", ["מזוזה"], 7, "יד נוגעת במזוזה שעל מזוזת הדלת.", "A hand touching a mezuzah fixed diagonally on the right side of a wooden doorpost", "slanted case"),
    ("tzedakah", ["צדקה", "קופת צדקה", "לתת צדקה"], 7, "מטבע נופל לקופת צדקה פשוטה.", "A child's hand dropping a coin into a simple tin charity box on a wooden table", "no text on the box"),
    ("torah", ["ספר תורה", "קריאת התורה"], 7, "ספר תורה פתוח ואצבע כסף מצביעה על השורות.", "An open Torah scroll with a silver pointer above the parchment, warm light", "handwritten parchment, unreadable"),
    ("learning", ["לימוד תורה", "גמרא", "ללמוד תורה", "חברותא"], 6, "שני אנשים לומדים יחד בספר פתוח ליד שולחן עץ.", "Two men in everyday clothes and knitted kippot studying together over an open large book at a wooden table with shelves of old books behind", "warm study hall"),
    ("prayer", ["תפילה", "להתפלל", "מתפלל", "מתפללים", "התפללתי", "בסידור", "מהסידור", "סידור תפילה", "פותח סידור", "פותחים סידור"], 6, "אדם עומד בתפילה עם סידור, אור בוקר מהחלון.", "A man in everyday clothes and a small knitted kippah standing in quiet prayer holding a prayer book, morning light from a window", "synagogue or home, no church"),
    ("tzitzit", ["ציצית", "ציציות", "פתיל תכלת"], 8, "ציציות לבנות בכנף הבגד, מקרוב, נעות קלות ברוח.",
     "Close view of white wool tzitzit strings with knots and windings hanging from the corner of a four-cornered garment, moving gently in the wind", "white wool strings, no other fringes"),
    ("shema", ["קריאת שמע", "שמע ישראל"], 7, "אבא וילד יושבים על המיטה לפני השינה, הידיים על העיניים, ואומרים שמע.",
     "A father and his young son in small knitted kippot sitting on a bed at bedtime with their right hands covering their eyes, saying Shema, warm lamp light", "right hand covers the eyes, both wear kippot"),
    ("priestly", ["ברכת כהנים", "הכהנים מברכים", "יברכך"], 8, "כהנים עטופים כולם בטליתות גדולות מברכים את הקהל בבית כנסת.",
     "Kohanim completely covered by large white prayer shawls over their heads and hands, standing before the Torah ark and blessing the congregation", "faces and hands covered by the prayer shawls"),
    ("kosher", ["כשרות", "חלב ובשר", "בשר בחלב", "מאכלות כשרים"], 6, "מטבח ביתי עם שני כיורים ושתי ערכות סירים נפרדות.",
     "A clean home kitchen with two separate sinks and two separate sets of pots, one red and one blue, warm daylight", "home kitchen"),
    ("omer", ["ספירת העומר", "קורבן העומר"], 7, "שיבולי שעורה זהובות נעות ברוח באור ערב.", "Golden ears of barley moving in the wind in evening light, Land of Israel", "natural"),
    ("tubishvat", ["טו בשבט", "ראש השנה לאילנות"], 8, "עץ שקד פורח בלבן ובוורוד בחורף הישראלי.", "An almond tree in full white and pink blossom in the Israeli winter, soft sunlight", "natural"),    ("mikveh", ["במקווה", "למקווה", "המקווה", "מקווה טהרה"], 5, "מים צלולים ושקטים במקווה אבן.", "Still clear water in a simple stone ritual bath with steps, no people", "no people"),
    ("wedding", ["חתונה", "חופה"], 6, "חופה תחת כיפת השמיים, אורות רכים בערב.", "A Jewish wedding canopy under the evening sky with soft lights, seen from a distance", "modest"),

    # ---------- הרבי וחסידות ----------
    ("rebbe", ["הרבי", "הרבי מליובאוויטש", "הרבי מלובביץ", "לרבי", "מהרבי", "רבי מסביר", "רבי אומר"], 7,
     "צילום או סרטון אמיתי של הרבי. לא תמונה מומצאת.", "", "REAL"),
    ("besht", ["הבעל שם טוב", "בעל שם טוב", "הבעשט"], 6, "יער בקרפטים בשעת בוקר: ערפל, שביל בין עצים גבוהים, ועגלת עץ עם סוס אחד.",
     "A misty Carpathian forest at dawn, a dirt path between tall trees and one simple wooden cart with a single horse, eighteenth century", "no portrait, no modern objects, no churches"),
    ("tanya", ["ספר התניא", "התניא", "בעל התניא", "אדמור הזקן"], 7, "ספר ישן פתוח ליד נר דולק על שולחן עץ, ודף אחד מתהפך לאט.",
     "An old Hebrew holy book lying open beside a burning candle on a wooden table, one page turning slowly", "letters not readable"),    ("farbrengen", ["התוועדות", "התוועדויות", "ניגון", "ניגונים", "חסידים"], 6, "חסידים יושבים סביב שולחן ארוך ושרים ניגון.", "Hasidic men in black hats sitting around a long wooden table singing together with closed eyes, warm light", "men only"),
    ("shaliach", ["השלוחים", "שליח של הרבי", "שלוחי הרבי", "שלוחים של הרבי"], 6, "חסיד עם כובע ומזוודה יוצא לדרך בבוקר.", "A Hasidic man in a black hat and coat with a small suitcase setting out on a road at sunrise, seen from behind", "modest"),
    ("mashiach", ["משיח", "גאולה", "הגאולה", "ימות המשיח"], 5, "זריחה גדולה מעל הרי ירושלים, האור מתפשט על האבנים.", "A great sunrise over the hills of Jerusalem, golden light spreading across ancient stones", "no figure on a donkey, no temple unless accurate"),
]

BY_ID = {k[0]: k for k in K}
_PHR = [(k, [(p, [norm(x) for x in p.split()]) for p in k[1]]) for k in K]

JOSEPH = {"וישב", "מקץ", "ויגש", "ויחי"}
MOSES = {"שמות", "וארא", "בא", "בשלח", "פסח"}
PLAGUES = {"וארא", "בא", "פסח"}
SEA = {"בשלח", "פסח"}
MISHKAN = {"תרומה", "תצוה", "כי תשא", "ויקהל", "פקודי"}
OFFERINGS = MISHKAN | {"ויקרא", "צו", "שמיני", "אחרי מות", "פינחס", "נשא", "יום כיפור"}
TORAH_GIVEN = {"יתרו", "משפטים", "כי תשא", "במדבר", "נשא", "בהר", "בחוקותי", "ואתחנן", "שבועות"}
# מילה שיש לה גם משמעות אחרת נחשבת רק בפרשה שבה היא באמת הדבר עצמו ("המן" בפורים הוא לא המן במדבר)
ONLY = {("manna", "המן"): {"בשלח", "בהעלותך", "עקב"}, ("noah", "נח"): {"נח"}, ("blood", "דם"): {"וארא"}, ("blood", "הדם"): {"וארא"}, ("basket", "ביאור"): {"שמות"}, ("basket", "היאור"): {"שמות"},
        ("isaac", "באר"): {"תולדות"}, ("pit", "הבור"): JOSEPH, ("pit", "לבור"): JOSEPH, ("wagons", "עגלות"): {"ויגש"}, ("wagons", "העגלות"): {"ויגש"}, ("ladder", "סולם"): {"ויצא"},
        # "המים הגיעו עד לצווארו" הוא נחשון, ו"נפל על צווארו" הוא יוסף ובנימין
        ("joseph_brothers", "צווארו"): {"ויגש"}, ("nachshon", "צווארו"): SEA, ("nachshon", "קפץ למים"): SEA, ("nachshon", "קפץ לים"): SEA, ("nachshon", "נכנס לים"): SEA, ("nachshon", "נכנס למים"): SEA,
        ("trapped", "מול הים"): SEA, ("trapped", "המצרים מאחור"): SEA, ("moses_sea", "משה מתפלל"): SEA, ("moses_sea", "משה התפלל"): SEA, ("moses_sea", "משה צועק"): SEA, ("moses_sea", "משה צעק"): SEA,
        # שמות של אנשים, וחפצים שיש גם בכל בית
        ("abraham", "אברהם"): {"נח", "לך לך", "וירא", "חיי שרה", "תולדות"}, ("jacob", "יעקב"): {"תולדות", "ויצא", "וישלח"} | JOSEPH, ("joseph", "יוסף"): JOSEPH | {"שמות"}, ("purim", "מרדכי"): {"פורים"},
        ("noah", "מבול"): {"נח"}, ("stars", "כוכבים"): {"לך לך"}, ("hail", "ברד"): PLAGUES, ("lice", "כינים"): PLAGUES, ("frogs", "צפרדע"): PLAGUES, ("plagues", "המכות"): MOSES,
        ("sinai", "סיני"): TORAH_GIVEN, ("menorah", "מנורה"): MISHKAN | JOSEPH | {"בהעלותך", "אמור", "חנוכה"}, ("menorah", "המנורה"): MISHKAN | JOSEPH | {"בהעלותך", "אמור", "חנוכה"},
        ("altar", "קורבנות"): OFFERINGS, ("altar", "קרבנות"): OFFERINGS, ("laver", "הכיור"): MISHKAN, ("yomkippur", "נעילה"): {"יום כיפור", "ראש השנה", "נצבים", "וילך", "האזינו"},
        ("shemitah", "היובל"): {"בהר", "בחוקותי"}, ("spies", "מרגלים"): {"שלח", "דברים"}}
# "רבי יוסף", "הרב משה": אדם אחר בשם הזה. ו"קידוש השם" הוא לא כוס של קידוש
TITLED = {norm(w) for w in "רבי הרב רב ר מרן סבא דוד מר אדון".split()}
NAMES = {"moses", "abraham", "isaac", "jacob", "joseph", "noah", "purim"}
NEXT = {"joseph": {norm("יצחק")}, "shabbat": {norm(w) for w in "השם ה שם שמו החודש לבנה הלבנה".split()}}
PEOPLE = NAMES | {"moses_sea", "nachshon", "joseph_brothers", "joseph_pharaoh", "rachel", "jethro"}
# ובכיוון ההפוך: פרעה של יוסף הוא לא פרעה של משה
NOT_IN = {"pharaoh": JOSEPH, "slavery": JOSEPH}
ONLY_IN = {"joseph_pharaoh": JOSEPH}
# באילו פרשות המושג הוא נושא הפרשה עצמה. כך מזהים פרשה גם כשלקובץ אין שם: פרשת השבוע לפי התאריך, רק אם הסרטון באמת מדבר עליה
TORAH = {"creation eden": "בראשית", "noah rainbow babel": "נח", "lechlecha stars": "לך לך", "abraham": "לך לך|וירא|חיי שרה", "akeda": "וירא", "isaac": "וירא|חיי שרה|תולדות",
         "ladder rachel laban": "ויצא|וישלח", "jacob": "תולדות|ויצא|וישלח|ויגש|ויחי", "wrestle": "וישלח", "joseph_coat pit": "וישב", "joseph": "וישב|מקץ|ויגש|ויחי", "dream joseph_pharaoh": "מקץ",
         "joseph_brothers wagons goshen": "ויגש|ויחי", "ephraim": "ויחי", "bush basket midwives batya": "שמות", "moses pharaoh slavery": "שמות|וארא|בא|בשלח", "staff": "שמות|וארא",
         "plagues": "וארא|בא", "blood frogs lice wild cattle boils hail": "וארא", "locust darkplague firstborn exodus": "בא", "sea trapped moses_sea nachshon song manna amalek": "בשלח", "jethro": "יתרו", "sinai": "יתרו|ואתחנן",
         "tabernacle ark menorah altar kohen": "תרומה|תצוה|כי תשא|ויקהל|פקודי|ויקרא|צו|שמיני", "halfshekel incense laver calf tablets": "כי תשא|תצוה|ויקהל", "shemitah": "בהר", "camp": "במדבר",
         "priestly": "נשא", "spies": "שלח", "korach": "קורח", "heifer rock": "חוקת", "nebo": "ואתחנן|וזאת הברכה", "shema tefillin mezuzah": "ואתחנן|עקב", "bikkurim": "כי תבוא"}
WHERE = {}
for _ids, _p in TORAH.items():
    for _k in _ids.split():
        WHERE[_k] = set(_p.split("|"))
OTHER_REBBES = {norm(w) for w in "הרשב הריץ הרייץ הריצ המהרש האמצעי הזקן הצמח צמח".split()}
# "לרבי אברהם" הוא לא הרבי. (מנחם לא ברשימה: "הרבי מנחם מענדל")
OTHER_REBBES |= {norm(w) for w in "אברהם יצחק יעקב יוסף משה אהרן דוד שלמה שמעון עקיבא מאיר יהודה לוי חיים שניאור ישראל נחמן אלעזר אליעזר יהושע זושא אלימלך פנחס הלל דב יוחנן טרפון שמואל אליהו נתן ברוך שלום".split()}


def _match(words, phrase):
    """מיקום הביטוי ברשימת מילים מנורמלות (עם אותיות שימוש בתחילתו), או None."""
    L = len(phrase)
    for i in range(len(words) - L + 1):
        w, p = words[i], phrase[0]
        if w != p:
            pre = w[: len(w) - len(p)]
            if not (len(p) >= 2 and w.endswith(p) and 0 < len(pre) <= 2 and all(c in PREFIX for c in pre) and (len(p) >= 4 or L > 1)):
                continue
        if words[i + 1: i + L] == phrase[1:]:
            return i, i + L - 1
    return None


def find(words, parsha=None):
    """כל המושגים שמופיעים ברצף מילים: [(מושג, מילה ראשונה, מילה אחרונה)] מהחזק לחלש."""
    ns = [norm(w) for w in words]
    out = []
    for k, phrases in _PHR:
        if parsha in NOT_IN.get(k[0], ()) or (k[0] in ONLY_IN and parsha not in ONLY_IN[k[0]]):
            continue
        best = None
        for text, p in phrases:
            need = ONLY.get((k[0], text))
            if need and parsha not in need:
                continue
            m = _match(ns, p)
            # "הרבי הרש"ב", "הרבי הריי"צ" – רבי אחר מרבותינו: לא מציעים צילום של הרבי
            if m and k[0] == "rebbe" and m[1] + 1 < len(ns) and ns[m[1] + 1] in OTHER_REBBES:
                m = None
            if m and m[1] + 1 < len(ns) and ns[m[1] + 1] in NEXT.get(k[0], ()):
                m = None
            if m and k[0] in NAMES and len(p) == 1 and m[0] and (ns[m[0] - 1] in TITLED or ns[m[0] - 1][:1] in PREFIX and ns[m[0] - 1][1:] in TITLED):
                m = None
            if m and (best is None or m[1] - m[0] > best[1] - best[0]):
                best = m
        if best:
            out.append((k, best[0], best[1]))
    if any(k[0] in PEOPLE for k, _, _ in out):               # "ומשה מתפלל": לא אדם של היום עם סידור
        out = [x for x in out if x[0][0] != "prayer"]
    out.sort(key=lambda x: -(x[0][2] + 0.4 * (x[2] - x[1])))
    return out


def prompt_for(k, extra=""):
    """הנחיה מלאה באנגלית למושג מהמאגר."""
    if k[0] == "rebbe":
        return ""
    return "%s. Accuracy: %s. %s" % (people.dress(k[4] + ((", " + extra) if extra else "")).rstrip("."), k[5], STYLE)
