"""News ontology: the types analysts ask about, with synonyms for grounding."""

SCHEMA = {
    "version": "2",
    "entities": [
        {"name": "Person", "synonyms": ["executive", "founder", "official", "player", "athlete", "who"]},
        {"name": "Organization", "synonyms": ["company", "firm", "employer", "startup", "team", "club", "agency", "regulator"]},
        {"name": "Product", "synonyms": ["device", "app", "model", "service", "game"]},
        {"name": "Event", "synonyms": ["deal", "lawsuit", "trial", "match", "launch", "acquisition"]},
        {"name": "Location", "synonyms": ["country", "city", "state"]},
        {"name": "Outlet", "synonyms": ["publication", "newspaper", "source", "reported by", "news outlet"]},
        {"name": "Sector", "synonyms": ["industry", "market", "sector"]},
        {"name": "Article", "synonyms": ["story", "report", "article"]},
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
        {"type": "PUBLISHED", "from": {"types": ["Outlet"]}, "to": {"types": ["Article"]}},
        {"type": "WROTE", "from": {"types": ["Person"]}, "to": {"types": ["Article"]}},
    ],
}
