def allows_diet(dish: dict, diet: str | None) -> bool:
    kind = dish["veg_type"]
    if diet == "jain":
        return kind == "veg" and dish["jain_friendly"] is True
    if diet == "eggetarian":
        return kind in {"veg", "egg"}
    if diet == "veg":
        return kind == "veg"
    return diet in {None, "nonveg"}


def eligible(dish: dict, customer: dict) -> bool:
    return restriction(dish, customer) is None


def restriction(dish: dict, customer: dict) -> str | None:
    conflicts = sorted(set(customer["allergens"]).intersection(dish["allergens"]))
    if conflicts:
        return "Contains a saved allergen: " + ", ".join(conflicts)
    if not allows_diet(dish, customer["diet"]):
        return "Does not match your saved diet."
    excluded = set(customer.get("chat_allergens", ())).intersection(dish["allergens"])
    if excluded:
        return "Contains an allergen excluded in this chat: " + ", ".join(
            sorted(excluded)
        )
    if not allows_diet(dish, customer.get("chat_diet")):
        return "Does not match the diet requested in this chat."
    return None
