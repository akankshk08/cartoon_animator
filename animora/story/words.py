"""The vocabulary the story reader understands: places, moods, actions and objects, in English, Hindi and Kannada."""
from __future__ import annotations
import re, unicodedata

PLACES = {
    "cave": r"caves?|cavern|tunnel|mine|den|गुफा|ಗುಹೆ", "ruins": r"ruins?|temple|castle|palace|fort|pyramid|tomb|खंडहर|मंदिर|किला|ದೇವಸ್ಥಾನ|ಕೋಟೆ", "snowfield": r"snowfield|snowy|glacier|arctic|ice|icy|mountains?|peak|summit|हिमालय|ಹಿಮಾಲಯ",
    "school": r"school|class(?:room)?|playground|स्कूल|कक्षा|ಶಾಲೆ|ತರಗತಿ",
    "pond": r"pond|lake|river|stream|creek|waterfall|swamp|kere|तालाब|झील|नदी|ಕೆರೆ|ನದಿ", "forest": r"forest|woods?|jungle|valley|जंगल|वन|ಕಾಡು|ಅರಣ್ಯ",
    "street": r"street|road|city|town|village|market|alley|shop|सड़क|गली|बाज़ार|गाँव|ಬೀದಿ|ರಸ್ತೆ|ಮಾರುಕಟ್ಟೆ|ಹಳ್ಳಿ",
    "room": r"room|house|home|kitchen|bedroom|office|indoors?|hall|घर|कमरा|रसोई|ಮನೆ|ಕೋಣೆ|ಅಡುಗೆಮನೆ",
    "beach": r"beach|sea|ocean|shore|island|समुद्र|ಸಮುದ್ರ|ಕಡಲ", "meadow": r"meadow|field|hill|garden|park|farm|grass|lawn|मैदान|बगीचा|पहाड़ी|ತೋಟ|ಬೆಟ್ಟ|ಹೊಲ|ಮೈದಾನ"}
TIMES = {"morning": r"morning|dawn|sunrise|सुबह|ಬೆಳಿಗ್ಗೆ|ಮುಂಜಾನೆ", "sunset": r"sunset|evening|dusk|शाम|ಸಂಜೆ", "night": r"night|midnight|रात|ರಾತ್ರಿ", "day": r"day|noon|afternoon|दिन|दोपहर|ಹಗಲು|ಮಧ್ಯಾಹ್ನ"}
WEATHERS = {"rain": r"rain\w*|storm\w*|बारिश|ಮಳೆ", "snow": r"snow\w*|बर्फ|ಹಿಮ", "windy": r"wind\w*|breez\w*|हवा|ಗಾಳಿ"}
FEELINGS = {"laughing": r"laugh\w*|giggl\w*|chuckl\w*|हंस\w*|ನಗು\w*", "sarcastic": r"sarcas\w*|dry\w*|deadpan|ironic\w*|smirk\w*", "excited": r"excite\w*|thrill\w*|shout\w*|cheer\w*|उत्साह\w*|ಉತ್ಸಾಹ\w*",
            "happy": r"happ\w*|glad\w*|smil\w*|joy\w*|warm\w*|proud\w*|relie\w*|kind\w*|gentl\w*|खुश\w*|ಸಂತೋಷ\w*|ಖುಷಿ\w*", "sad": r"sad\w*|cry\w*|tear\w*|sob\w*|disappoint\w*|quiet\w*|sorry|ashamed|उदास|दुखी|ದುಃಖ\w*|ಬೇಸರ\w*",
            "angry": r"ang(?:ry|er|rily)|furious\w*|annoy\w*|yell\w*|grump\w*|irritat\w*|growl\w*|गुस्स\w*|ಕೋಪ\w*", "afraid": r"afraid|scare\w*|fear\w*|nervous\w*|terrif\w*|whisper\w*|worri\w*|trembl\w*|डर\w*|ಭಯ\w*|ಹೆದರ\w*",
            "surprised": r"surpris\w*|shock\w*|amaz\w*|gasp\w*|astonish\w*|हैरान|ಆಶ್ಚರ್ಯ\w*", "confused": r"confus\w*|puzzl\w*|unsure|uncertain\w*|ಗೊಂದಲ\w*"}
# how a line is said; read from the bracket after the name, like the mood
DELIVERY = {"whisper": r"whisper\w*|hush\w*|under (?:his|her|their) breath|फुसफुसा\w*|ಪಿಸು\w*", "shout": r"shout\w*|yell\w*|scream\w*|loud\w*|calls? out|चिल्ला\w*|ಕೂಗು\w*|ಕಿರುಚ\w*", "cry": r"cry\w*|sob\w*|tear\w*|weep\w*|रोते\w*|ಅಳು\w*",
            "laugh": r"laughing\w*|giggl\w*|chuckl\w*", "breathless": r"breathless\w*|panting|out of breath|gasping", "growl": r"growl\w*|snarl\w*|through (?:gritted|clenched) teeth"}
# order matters: the first match in a clause wins
VERBS = [("toss_up", r"toss\w* .*\bup\b|juggl\w*|toss\w* .*\bair\b"), ("high_five", r"high[- ]fiv\w*"), ("hug", r"hugs?|hugging|embrac\w*|cuddl\w*"), ("throw", r"throw\w*|toss\w*|hurl\w*|flings?"),
         ("shake_head", r"shak\w* (?:\w+ )?head"), ("facepalm", r"facepalm\w*|covers? (?:\w+ )?face|slaps? (?:\w+ )?forehead"),
         ("chase", r"chas\w*"), ("sneak", r"sneak\w*|tiptoe\w*|creeps?|creeping|stalks?|prowls?"), ("run", r"runs?|running|races?|racing|dash\w*|sprint\w*|gallop\w*|charges?|hurr\w*|rush\w*|flees?"), ("dodge", r"dodg\w*|ducks?|sidestep\w*|jumps? aside|leaps? aside"),
         ("jump", r"jump\w*|hops?|leaps?|bounc\w*|pounc\w*"), ("stumble", r"stumbl\w*|stagger\w*|wobbl\w*|loses? (?:\w+ )?balance"), ("fall", r"falls?|trips?|tumbl\w*|slips?|collaps\w*|crash\w*"),
         ("fly", r"fl(?:y|ies|ying)|soars?|glides?|swoops?"), ("climb", r"climb\w*"), ("push", r"push\w*|shov\w*|heav\w*|rolls?"), ("pull", r"pull\w*|drag\w*|tugs?|haul\w*"), ("eat", r"eats?|eating|munch\w*|bites?|chew\w*|gobbl\w*|tastes?|nibbl\w*"),
         ("grab", r"grab\w*|picks? (?:\w+ )*up|picks|catch\w*|takes?|snatch\w*|lifts?"), ("give", r"gives?|hands? (?=\w+ )|offers?|shares?|passes"), ("drop", r"drops?|puts? (?:\w+ )*down"),
         ("punch", r"punch\w*|hits?|strikes?|swats?|smack\w*|headbutt\w*|bops?"), ("dance", r"danc\w*|twirls?|spins?"), ("sit", r"sits?|sitting"), ("stand", r"stands?(?: up)?|gets? up"), ("wave", r"waves?|waving"),
         ("roar", r"roar\w*|growls?|howls?|hiss\w*|snarls?|bellows?|barks?"), ("cry", r"cr(?:y|ies|ying)|sobs?|sobbing|weeps?|weeping"), ("sniff", r"sniff\w*|smells?"),
         ("point", r"points?|pointing"), ("shrug", r"shrug\w*"), ("laugh", r"laugh\w*|giggl\w*|chuckl\w*"), ("gasp", r"gasp\w*|startl\w*"), ("cheer", r"cheer\w*|celebrat\w*"), ("nod", r"nods?|nodding|smiles?"),
         ("walk", r"walk\w*|strolls?|steps?|goes|comes|approach\w*|enters?|arriv\w*|wander\w*|slithers?|follows?|joins?|leaves|exits?"), ("turn", r"turns?"), ("look", r"looks?|stares?|glances?|watch\w*|sees|notices?|spots?|finds?|discovers?")]
THINGS = {"apple": r"apples?", "egg": r"eggs?", "mango": r"mango\w*|fruit|oranges?", "chest": r"chest|treasure", "ball": r"ball", "barrel": r"barrel|drum", "box": r"box|crate|parcel|gift|present", "scroll": r"scroll|map|letter|note",
          "book": r"book|diary", "lantern": r"lantern|lamp|torch", "rock": r"rocks?|boulder|stone", "log": r"logs?|trunk", "stick": r"stick|branch|staff|sword|wand", "gem": r"gems?|crystal|diamond|jewel|ruby|emerald"}
SIZE = {"mango": .125, "ball": .16, "box": .28, "book": .12, "lantern": .13, "rock": .42, "log": .20, "barrel": .34, "apple": .075, "chest": .30, "egg": .13, "scroll": .09, "stick": .05, "gem": .10}
COLOUR = {"mango": "#F6A21E", "ball": "#E8484F", "box": "#B98548", "book": "#3E6FB5", "lantern": "#F3C64B", "rock": "#8D8A86", "log": "#8A5E3B", "barrel": "#A66A3A", "apple": "#D93A34", "chest": "#9A5B2C", "egg": "#F2E6CC", "scroll": "#E9D3A2", "stick": "#7A5532", "gem": "#3FC4D8"}
# Words that are not matched with English word ends: Hindi and Kannada write the ending onto the stem, and their vowel signs are not
# letters for \w. Each entry is (English, the rest); says() looks for either.
FALLING = (r"falls?|trips?|tumbl\w*|slips?|collaps\w*|crash\w*", "गिर(?:त[ाीे]|ा|ी|े|ीं|कर| (?:जा|पड़|ग)\\S*)(?![\u0900-\u097f])|फिसल\\S*|ठोकर खा\\S*|ಬೀಳು\\S*|ಬಿದ್ದ\\S*|ಜಾರಿ\\S*|ಜಾರುತ್ತ\\S*")
STUMBLING = (r"stumbl\w*|stagger\w*|wobbl\w*", "लड़खड़ा\\S*|डगमगा\\S*|ಎಡವ\\S*|ಮುಗ್ಗರಿ\\S*|ತತ್ತರಿ\\S*")
AGAIN = (r"again|twice|once more|another|a second", "फिर से|दोबारा|दुबारा|दो बार|एक और बार|ಮತ್ತೆ|ಮತ್ತೊಮ್ಮೆ|ಪುನಃ|ಎರಡು ಬಾರಿ|ಇನ್ನೊಮ್ಮೆ")
AND = "और|फिर|तथा|ಮತ್ತು|ನಂತರ|ಆಮೇಲೆ"
WITH = "से|को|के|की|का|पर|में"                      # after a name, these say that somebody else is acting on it
TOGETHER = (r"everybody|everyone|all together|together|all of us|all of you", "सब(?: लोग)?(?: |$|[,!।])|सभी|मिलकर|मिल के|एक साथ|ಎಲ್ಲರೂ|ಎಲ್ಲಾ|ಒಟ್ಟಿಗೆ|ಒಟ್ಟಾಗಿ|ಜೊತೆಯಾಗಿ")
ACROSS = (r"other side|far side|across|over there|beyond", "उस पार|दूसरी (?:ओर|तरफ)|के पार|ಆ ಬದಿ|ಆಚೆ|ಇನ್ನೊಂದು ಬದಿ|ಮತ್ತೊಂದು ಬದಿ")


def says(words: tuple[str, str], text: str):
    """The first place where one of the words stands, in any of the three languages, or None."""
    en, rest = words
    return re.search(rf"\b(?:{en})\b|(?<![\w\u0900-\u097f\u0c80-\u0cff])(?:{unicodedata.normalize('NFC', rest)})", unicodedata.normalize("NFC", text), re.I)
