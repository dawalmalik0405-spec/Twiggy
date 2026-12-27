"""Roman Hindi commands. Only full, unambiguous phrases may authorize a write."""

import re

HINDI = re.compile(
    r"\b(?:bhai|yaar|mujhe|mere|mera|meri|mujhko|chahiye|andar|dikhao|batao|kuch|kya|khana|khaun|khau|hai|hain|karna|karo|kar do|manga|mangao|haan|haaan|hanji|nahi|nhi|mat|abhi|nashta|naashta|pehla|dusra|doosra|teekha|jaldi|bina|dikha|lagao|daalo|kitna|pahuncha|pahucha)\b"
)
NUMBERS = {"ek": "1", "do": "2", "teen": "3", "chaar": "4", "paanch": "5"}
CHOICES = {
    "pehla": "first",
    "pehli": "first",
    "dusra": "second",
    "doosra": "second",
    "dusri": "second",
    "teesra": "third",
    "ye": "it",
    "isko": "it",
    "yeh": "it",
}
YES = r"(?:haan|han|hanji|haan ji|haaan|ji haan)"
ALLERGEN = r"(?:peanuts?|moongfali|mungfali|soy|dairy|gluten|eggs?|anda|ande|tree nuts?|shellfish)"


def translate(text: str, pending: str | None) -> tuple[str, bool]:
    command = " ".join(text.casefold().split()).strip(" .!,")
    if re.fullmatch(YES, command):
        return "yes", True
    if not HINDI.search(command) and not re.search(
        r"\b(?:mithai|mitha|meetha|meethe|mithe)\b", command
    ):
        return text, False
    command = re.sub(r"^(?:bhai|yaar|please)[, ]+", "", command).removesuffix(" please")
    if re.fullmatch(
        r"(?:nahi|nhi|nahin|rehne do|mat karo|order mat karo|cancel mat karo)", command
    ):
        return "no", True
    if re.fullmatch(YES + r"[, ]+(?:order )?(?:place|confirm) kar(?: do|o)", command):
        return ("yes" if pending == "place" else "checkout"), True
    if re.fullmatch(YES + r"[, ]+(?:order )?cancel kar(?: do|o)", command):
        return ("yes" if pending == "cancel" else "cancel my order"), True
    if re.search(r"\b(?:mat|nahi|nhi)\b", command) and not re.search(
        ALLERGEN + r" (?:nahi|nhi)", command
    ):
        return "no" if pending else "stop request", True
    command = command.rstrip("?")
    if re.fullmatch(
        r"(?:(?:mere|mera) )?(?:jo (?:bhi )?)?cart (?:mein|me|mai|main) "
        r"(?:jo (?:bhi )?)?(?:hai|hain|ha|h)(?: (?:use|usse|usko|wo|woh|sab|sabka))? "
        r"order (?:kar do|karo|kardo)",
        command.replace(",", ""),
    ):
        return "checkout", True
    if re.fullmatch(
        r"(?:(?:mera|mere|meri) )?(?:order (?:kaha[n]? (?:tak )?(?:aaya|pahuncha|pahucha|hai)|ka status(?: kya hai| batao)?|track karo)|track kar do)",
        command,
    ):
        return "track my order", True
    if re.fullmatch(r"(?:(?:mera|ye) )?(?:order )?cancel (?:kar do|karo)", command):
        return "cancel my order", True
    if re.fullmatch(
        r"(?:(?:mera|ye) )?(?:order (?:place )?|checkout )(?:kar do|karo)", command
    ):
        return "checkout", True
    if re.fullmatch(
        r"(?:(?:mera|mere) )?cart (?:dikhao|dikha do|mein kya hai|me kya hai)", command
    ):
        return "view cart", True
    count = re.fullmatch(
        r"(?:(?:iski|uski|isko|ise) )?(?:quantity )?(ek|do|teen|chaar|paanch|\d{1,2}) (?:kar do|karo)",
        command,
    )
    if count:
        return "make it " + NUMBERS.get(count[1], count[1]), True
    choice = re.fullmatch(
        r"(pehla|pehli|dusra|doosra|dusri|teesra|ye|yeh|isko|d\d{4})(?: wala| wali)?(?: cart (?:me|mein))? (add|order|daalo|manga)(?: kar do| karo| do)?",
        command,
    )
    if choice:
        verb = "order" if choice[2] in {"order", "manga"} else "add"
        return verb + " " + CHOICES.get(choice[1], choice[1]), True
    swap = re.fullmatch(
        r"([\w ]{1,45}) ki jagah (?:kuch )?kam (?:spicy|teekha)(?: add)? (?:karo|kar do)",
        command,
    )
    if swap:
        return f"swap {swap[1]} for milder", True
    if re.fullmatch(r"(?:abhi|aaj) kya (?:khau[n]?|mangau[n]?|khana chahiye)", command):
        return "suggest food right now", True

    # Keep prices, time units and allergy exclusions explicit for the shared parser.
    command = re.sub(
        r"(?:₹\s*|rs\.?\s*)?(\d[\d,]*\d|\d)\s*(?:rupees?|rs\.?|rupaye)?\s*(?:ke andar|tak)\b",
        r"up to ₹\1",
        command,
    )
    command = re.sub(
        r"(\d+)\s*(?:min|mins|minute|minutes) (?:me|mein)(?: aa jaye| mil jaye)?",
        r"within \1 minutes",
        command,
    )
    command = re.sub(r"\b(?:moongfali|mungfali)\b", "peanut", command)
    command = re.sub(r"\b(?:anda|ande)\b", "egg", command)
    command = re.sub(
        rf"\b({ALLERGEN}) (?:se allergy hai|(?:nahi|nhi)(?: hone chahiye| chahiye| hona chahiye| ho)?|ke bina)\b",
        r"without \1",
        command,
    )
    command = re.sub(rf"\bbina ({ALLERGEN})\b", r"without \1", command)
    if re.fullmatch(r"(?:(?:mujhe|mujhko) )?without " + ALLERGEN, command):
        return command.removeprefix("mujhe ").removeprefix("mujhko "), True
    order = bool(re.search(r"\b(?:manga do|mangao|order kar do|order karo)\b", command))
    for pattern, word in [
        (r"(?:mein|mai|me|main) (?:kya|kya kya)(?: available)? (?:hai|hain|ha|h)", ""),
        (r"(?:mithai|mitha|meetha|meethe|mithe)", "desserts"),
        ("kuch", "something"),
        ("teekha|tikha", "spicy"),
        ("jaldi", "quick"),
        ("nashta|naashta", "breakfast"),
        ("khana", "food"),
        ("abhi", "right now"),
        (
            "mujhe|mujhko|dikhao|dikha do|batao|chahiye|aur|manga do|mangao|order kar do|order karo|suggest karo|ke liye",
            "",
        ),
    ]:
        command = re.sub(rf"\b(?:{pattern})\b", word, command)
    # Translated discovery text cannot become an approval or an edit.
    return ("order " if order else "find ") + " ".join(command.split()), True


def localize(reply: str) -> str:
    """Translate fixed response labels only. Preserve server totals, IDs and warnings."""
    labels = {
        "Picks for ": "Abhi ke suggestions · ",
        "Allergy exclusions: ": "Is chat mein ye avoid karunga: ",
        "Contains an allergen excluded in this chat: ": "Is dish mein ye hai, isliye add nahi kiya: ",
        "Contains a saved allergen: ": "Aapki allergy ki wajah se add nahi kiya: ",
        "Does not match the diet requested in this chat.": "Yeh dish aapki chat wali diet se match nahi karti.",
        "Does not match your saved diet.": "Yeh dish aapki saved diet se match nahi karti.",
        "Matching dishes in ": "Yeh options mile hain, ",
        "Order preview": "Order ka preview",
        "Second approval": "Dobara confirmation",
        "Cart updated.": "Cart update ho gaya.",
        "Order placed.": "Order place ho gaya.",
        "Stopped. No further changes were made.": "Theek hai, aur koi change nahi kiya.",
        "Which order ID should I use?": "Order ID kya hai?",
        "Which dish do you mean? Please use its dish ID.": "Kaunsi dish? Dish ID batao.",
        "What kind of food are you in the mood for?": "Kya khaane ka mann hai?",
        "There's no pending approval. Ask for a new preview to order.": "Abhi koi confirmation pending nahi hai. Pehle order ka preview dekho.",
        "Add dishes before checkout.": "Pehle cart mein koi dish add karo.",
        "Which one would you like? Say ‘add the second one’ or use a dish ID.": "Kaunsa chahiye? ‘Dusra wala add karo’ ya dish ID bolo.",
        "Remaining budget ": "Bacha hua budget ",
    }
    lines = []
    for line in reply.splitlines():
        for prefix, translation in labels.items():
            if line.startswith(prefix):
                line = translation + line[len(prefix) :]
                break
        if line.endswith("Reply yes or no."):
            line = line.removesuffix("Reply yes or no.").replace(
                "Place this order?", "Order place kar doon?"
            )
            line += "Haan ya nahi bolo."
        if line.startswith("No dishes in "):
            line = "In filters ke saath koi dish nahi mili. Koi aur dish try karein?"
        lines.append(line)
    return "\n".join(lines)
