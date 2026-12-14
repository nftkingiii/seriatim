"""News ontology: the types analysts ask about, with synonyms for grounding."""

SCHEMA = {
    "version": "3",
    "entities": [
        {"name": "Person", "synonyms": ["executive", "founder", "official", "player", "athlete", "who"]},
        {"name": "Organization", "synonyms": ["company", "firm", "employer", "startup", "team", "club", "agency", "regulator"]},
        {"name": "Product", "synonyms": ["device", "app", "model", "service", "game"]},
        {"name": "Event", "synonyms": ["deal", "lawsuit", "trial", "match", "launch", "acquisition"]},
        {"name": "Location", "synonyms": ["country", "city", "state"]},
        {"name": "Outlet", "synonyms": ["publication", "newspaper", "source", "reported by", "news outlet"]},
        {"name": "Sector", "synonyms": ["industry", "market", "sector"]},
    ],
    "relations": [
        {"type": "CEO_OF", "from": {"types": ["Person"]}, "to": {"types": ["Organization"], "max_count": 1}},
        {"type": "WORKS_AT", "from": {"types": ["Person"]}, "to": {"types": ["Organization"]}},
        {"type": "FOUNDED", "from": {"types": ["Person", "Organization"]}, "to": {"types": ["Organization", "Product"]}},
        {"type": "ACQUIRED", "from": {"types": ["Organization"]}, "to": {"types": ["Organization", "Product"]}},
        {"type": "INVESTED_IN", "from": {"types": ["Person", "Organization"]}, "to": {"types": ["Organization"]}},
        {"type": "SUED", "from": {"types": ["Person", "Organization"]}, "to": {"types": ["Person", "Organization"]}},
        {"type": "PARTNERED_WITH", "from": {"types": ["Organization"]}, "to": {"types": ["Organization"]}},
        {"type": "MADE", "from": {"types": ["Organization", "Person"]}, "to": {"types": ["Product"]}},
        {"type": "PLAYS_FOR", "from": {"types": ["Person"]}, "to": {"types": ["Organization"]}},
        {"type": "INVOLVED_IN", "from": {"types": ["Person", "Organization"]}, "to": {"types": ["Event"]}},
        {"type": "LOCATED_IN", "from": {"types": ["Organization", "Event", "Person"]}, "to": {"types": ["Location"]}},
        {"type": "IN_SECTOR", "from": {"types": ["Organization"]}, "to": {"types": ["Sector"]}},
        {"type": "COACHES", "from": {"types": ["Person"]}, "to": {"types": ["Organization"], "max_count": 1}},
        {"type": "DEFEATED", "from": {"types": ["Person", "Organization"]}, "to": {"types": ["Person", "Organization"]}},
    ],
}


# Written only by Seriatim's own article facts (outlet, author, date), never by the LLM.
METADATA_TYPES = {"entities": ["Article"], "relations": ["PUBLISHED", "WROTE"]}

INSTRUCTIONS = {
    "entities": (
        "News articles. Extract only named people, organizations, products, events, places, outlets and sectors "
        "that matter to what the article reports. Skip generic nouns, list items, prices and deal roundups. "
        "Do not add descriptions or properties. At most 25 entities per text."
    ),
    "relations": (
        "Extract only relations the text states as fact between named entities, using the given relation types "
        "in the direction they are defined. Skip speculation and opinion. At most 20 relations per text."
    ),
}
