"""Resolve the saved initiative order for the editor and player export."""


def initiative_order(state):
    eligible = {
        token["id"]: token for token in state["tokens"]
        if token.get("kind") != "object" and not token.get("out_of_combat")
        and token.get("initiative") is not None
    }
    ordered = []
    for token_id in state["combat"].get("order", []):
        if token_id in eligible:
            ordered.append(eligible.pop(token_id))
    ordered.extend(sorted(eligible.values(), key=lambda token: -token["initiative"]))
    return ordered


