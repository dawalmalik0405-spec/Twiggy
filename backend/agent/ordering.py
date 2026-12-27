"""User-directed commerce actions. The model never supplies approval tokens."""

import re
from collections.abc import Callable
from dataclasses import dataclass

from .mcp_client import TwiggyClient
from .meals import PRICE, price_limit, remember_constraints

NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
ORDINALS = {"first": 0, "second": 1, "third": 2, "1st": 0, "2nd": 1, "3rd": 2}
COUNT = r"(?:\d{1,2}|one|two|three|four|five)"
DISH = r"d\d{4}"
REF = rf"(?:{DISH}|it|that|this|(?:the )?(?:first|second|third|1st|2nd|3rd)(?: one| dish| option)?)"


def requests_checkout(command: str) -> bool:
    """Recognize requests to review the current cart, never consent to pay."""
    text = re.sub(
        r"^(?:(?:ok(?:ay)?|please|go ahead(?: and)?|(?:can|could|would) you)[, ]+)+",
        "",
        command.rstrip("?!.,"),
    )
    text = re.sub(r"(?:[, ]+(?:now|please|for me))+$", "", text)
    if re.fullmatch(
        r"(?:check ?out|preview|(?:check ?out|preview|place|confirm|review|submit)"
        r" (?:(?:my|the|this|these|an?) )?(?:orders?|cart|cart items))",
        text,
    ):
        return True
    # Keep named dishes, quantities, exclusions and cancellation outside this path.
    if re.fullmatch(
        r"order(?: (?:the|my|this|these) (?:cart(?: items)?|food|items?|dishes|meal))?",
        text,
    ):
        return True
    return bool(
        re.fullmatch(
            r"order(?: me)? (?:(?:the|my|this|these|a) )?"
            r"(?:food|things?|items?|dishes|meal|everything|what(?:'s| is)?|whatever) "
            r"(?:that )?(?:are |is |i(?:'ve| have)? (?:put|putted|added|selected) )?"
            r"(?:in|into|to|from) (?:(?:the|my|this) )?cart",
            text,
        )
    )


def number(word: str) -> int:
    return NUMBERS[word] if word in NUMBERS else int(word)


def summary(data: dict) -> str:
    lines = [
        f"{i['quantity']} × {i['name']} ({i['id']}) — ₹{i['line_total']}"
        for i in data["items"]
    ]
    lines.append(f"Total ₹{data['total']}")
    if data.get("eta_minutes") is not None:
        lines.append(f"ETA {data['eta_minutes']} min")
    lines.extend(data.get("warnings", []))
    return "\n".join(lines)


@dataclass
class Pending:
    kind: str
    args: dict
    checkout: bool = False


class Ordering:
    def __init__(self, client: TwiggyClient):
        self.client = client
        self.context: dict = {}
        self.pending: Pending | None = None
        self.trace: Callable[[str], None] | None = None
        self.address = ""

    def food_limits(self) -> dict:
        return {k: self.context[k] for k in ("diet", "allergens") if k in self.context}

    async def call(self, name: str, **args) -> dict:
        if name in {"add_to_cart", "preview_order", "get_menu"}:
            args.update(self.food_limits())
        if self.trace:
            self.trace(name)
        return await self.client.invoke(name, args)

    def resolve(self, ref: str, items: list | None = None) -> str | None:
        if re.fullmatch(DISH, ref):
            return ref.upper()
        choices = (
            [i["id"] for i in items]
            if items is not None
            else self.context.get("options", [])
        )
        for key, index in ORDINALS.items():
            if key in ref.split():
                return choices[index] if len(choices) > index else None
        if len(choices) == 1:
            return choices[0]
        return None

    def review(self, data: dict) -> str:
        if "code" in data:
            return data["message"]
        limit = self.context.get("max_total")
        if limit is not None and data["total"] > limit:
            self.pending = Pending("raise_limit", {"max_total": data["total"]})
            return f"This cart costs ₹{data['total']}, above your ₹{limit} limit. Raise the limit and see a new preview? Reply yes or no."
        self.pending = Pending("place", {"confirmation_id": data["confirmation_id"]})
        self.address = data["address"]
        title = "Second approval" if data["stage"] == "second" else "Order preview"
        question = (
            f"Confirm ₹{data['total']} again?"
            if data["stage"] == "second"
            else "Place this order?"
        )
        return (
            f"{title} · {data['restaurant']}\n{summary(data)}\nDeliver to {self.address}\n"
            f"Valid until {data['expires_at']}. {question} Reply yes or no."
        )

    async def edit(self, args: dict, checkout: bool) -> str:
        if "max_total" in self.context:
            args = {**args, "max_total": self.context["max_total"]}
        data = await self.call("add_to_cart", **args)
        if "code" in data:
            if data.get("approval_token"):
                self.pending = Pending(
                    "edit", {**args, "approval_token": data["approval_token"]}, checkout
                )
                return f"{data['message']} Proposed total ₹{data['proposed_total']}. Reply yes or no."
            return data["message"]
        self.context["cart_version"] = data["version"]
        if args.get("approval_token") and "max_total" in args:
            self.context["max_total"] = max(args["max_total"], data["total"])
        self.context["options"] = [i["id"] for i in data["items"]]
        if checkout:
            return self.review(
                await self.call("preview_order", version=data["version"])
            )
        return "Cart updated.\n" + summary(data)

    async def approve(self, pending: Pending) -> str:
        if pending.kind == "raise_limit":
            self.context.update(pending.args)
            return self.review(await self.call("preview_order"))
        if pending.kind == "edit":
            return await self.edit(pending.args, pending.checkout)
        if pending.kind == "select":
            return await self.change(
                "add", pending.args["dish_id"], 1, checkout=pending.checkout
            )
        if pending.kind == "cancel":
            data = await self.call("cancel_order", **pending.args)
            return (
                data["message"] if "code" in data else f"Order {data['id']} cancelled."
            )
        if pending.kind != "place":
            raise ValueError("Unknown approval type")
        data = await self.call("place_order", **pending.args)
        if "code" in data:
            return data["message"] + " Request a new preview before ordering."
        if data.get("stage") == "second":
            return self.review(data)
        self.context = {**self.food_limits(), "order_id": data["id"]}
        return f"Order placed. ID {data['id']} · ₹{data['total']} · ETA {data['eta_minutes']} min."

    async def change(
        self,
        action: str,
        ref: str,
        quantity: int = 1,
        *,
        replacement: str | None = None,
        checkout: bool = False,
    ) -> str:
        cart = await self.call("view_cart")
        if "code" in cart:
            return cart["message"]
        items = cart["items"]
        key = self.resolve(ref.lower(), None if action == "add" else items)
        if action == "replace" and not re.fullmatch(REF, ref):
            matches = [
                item["id"]
                for item in items
                if ref.casefold() in item["name"].casefold()
            ]
            key = matches[0] if len(matches) == 1 else None
        # An implicit reference after adding a dish should not add a second copy.
        if (
            checkout
            and ref in {"it", "this", "that"}
            and items
            and (key is None or any(i["id"] == key for i in items))
        ):
            return self.review(
                await self.call("preview_order", version=cart["version"])
            )
        if not key:
            return "Which dish do you mean? Please use its dish ID."
        line = next((i for i in items if i["id"] == key), None)
        if action != "add" and not line:
            return "That dish isn't in your cart. Which cart item should I change?"
        if action == "decrement":
            action = "remove" if line["quantity"] == 1 else "set"
            quantity = max(1, line["quantity"] - 1)
        if action == "replace":
            quantity = line["quantity"]
            if replacement == "milder":
                menu = await self.call("get_menu", restaurant_id=line["restaurant_id"])
                if "code" in menu:
                    return menu["message"]
                options = [
                    d
                    for d in menu["dishes"]
                    if not d["blocked_reason"]
                    and d["spice_level"] < line["spice_level"]
                ]
                if not options:
                    return "No eligible milder dish was found at this restaurant."
                candidate = min(options, key=lambda d: (d["price"], d["id"]))
                self.pending = Pending(
                    "edit",
                    {
                        "dish_id": key,
                        "action": "replace",
                        "replacement_dish_id": candidate["id"],
                        "quantity": quantity,
                        "version": cart["version"],
                    },
                )
                return f"Swap {line['name']} for {quantity} × {candidate['name']} at ₹{candidate['price']} each? Reply yes or no."
        if not 1 <= quantity <= 20:
            return "Choose a quantity from 1 to 20."
        args = {
            "dish_id": key,
            "action": action,
            "quantity": quantity,
            "version": cart["version"],
        }
        if replacement:
            args["replacement_dish_id"] = replacement.upper()
        return await self.edit(args, checkout)

    async def handle(
        self, text: str, trace: Callable[[str], None] | None
    ) -> str | None:
        self.trace = trace
        self.address = ""
        # Only a separate, unambiguous customer turn can consume a pending action.
        pending, self.pending = self.pending, None
        command = " ".join(text.lower().split()).rstrip(".!")
        if command in {"yes", "yes please", "confirm", "yes confirm"}:
            return (
                await self.approve(pending)
                if pending
                else "There's no pending approval. Ask for a new preview to order."
            )
        if pending and command in {"no", "stop", "cancel", "never mind", "nevermind"}:
            return "Stopped. No further changes were made."
        command = command.removeprefix("please ").removesuffix(" please")
        remember_constraints(self.context, command)
        if command == "stop request" or command == "no":
            return "Stopped. No further changes were made."
        if command.startswith("without ") and self.context.get("allergens"):
            return "Allergy exclusions: " + ", ".join(self.context["allergens"])
        limit = PRICE.search(command)
        if limit:
            self.context["max_total"] = price_limit(limit)
            if command.startswith("budget"):
                return f"I'll check this cart against ₹{self.context['max_total']} and your account budget."
            command = (
                command[: limit.start()].strip()
                if limit.end() == len(command)
                else command
            )
        if command == "reset budget":
            self.context.pop("max_total", None)
            return "The saved account budget still applies."
        if requests_checkout(command):
            return self.review(await self.call("preview_order"))
        match = re.fullmatch(
            r"(track|cancel)(?: (?:my|the|last|this|my last))?(?: order)?(?: #?([0-9a-f]{32}))?",
            command,
        )
        if match:
            operation, oid = match.groups()
            oid = oid or self.context.get("order_id")
            if not oid:
                return "Which order ID should I use?"
            data = await self.call("track_order", order_id=oid)
            if "code" in data:
                return data["message"]
            self.context["order_id"] = oid
            if operation == "cancel":
                if not data["can_cancel"]:
                    return f"Order {oid} can no longer be cancelled."
                self.pending = Pending("cancel", {"order_id": oid})
                return f"Cancel order {oid} from {data['restaurant']} for ₹{data['total']}? Reply yes or no."
            return f"Order {oid} · {data['status']}\n{summary(data)}"
        match = re.fullmatch(
            rf"(add|order) (?:({COUNT}) (?:x )?)?({REF})(?: to (?:my |the )?cart)?",
            command,
        )
        if match:
            verb, qty, ref = match.groups()
            return await self.change(
                "add", ref, number(qty or "1"), checkout=verb == "order"
            )
        match = re.fullmatch(
            rf"(?:make|set|change) ({REF})(?: quantity)? (?:to )?({COUNT})", command
        )
        if match:
            return await self.change("set", match[1], number(match[2]))
        if command == "remove one":
            return await self.change("decrement", "it")
        match = re.fullmatch(
            rf"remove (one )?({REF})(?: from (?:my |the )?cart)?", command
        )
        if match:
            return await self.change(
                "decrement" if match[1] else "remove", match[2] or "it"
            )
        match = re.fullmatch(
            rf"(?:swap|replace) ({REF}|[\w ]{{1,45}}) (?:with|for) ({DISH}|(?:something )?(?:less spicy|milder))",
            command,
        )
        if match:
            return await self.change(
                "replace",
                match[1],
                replacement=match[2] if re.fullmatch(DISH, match[2]) else "milder",
            )
        if re.fullmatch(
            r"(?:show |view |check |what's in |what is in )?(?:my |the )?cart", command
        ):
            cart = await self.call("view_cart")
            if "code" in cart:
                return cart["message"]
            self.context["options"] = [line["id"] for line in cart["items"]]
            return summary(cart) + f"\nRemaining budget ₹{cart['remaining']}"
        return None
