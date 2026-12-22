"""Build the retrieval text without modifying the original scenario."""

# SK2_RAG_CONTINUATION_HANDOFF.md, section 3, Cooperation construct mapping.
CONSTRUCTS = {
    # SK1 terms are descriptive translations of the three educational objectives.
    "SK1": {
        "C1": "social perspective taking",
        "C2": "tolerance of diverse beliefs",
        "C3": "active listening and respectful disagreement",
    },
    "SK2": {
        "C1": "positive interdependence in cooperative learning",
        "C2": "individual accountability in cooperative learning",
        "C3": "promotive interaction in cooperative learning",
    },
}


def retrieval_record(record: dict) -> dict:
    result = record.copy()
    age, marker, _ = record["query"].partition("\n\nRetrieval Objective:")
    if not marker or not age.startswith("Target Age Group:"):
        raise ValueError("Expected the frozen age and retrieval objective format.")
    result["query"] = age
    term = CONSTRUCTS[record["skill_id"]][record["component_id"]]
    result["component_name"] = f"{record['component_name']} ({term})"
    return result


def format_query(record: dict) -> str:
    return (
        f"Component: {record['component_name']}\n\n"
        f"Learning Objective: {record['learning_objective']}\n\n"
        f"Assessment Objective: {record['assessment_objective']}\n\n"
        f"Difficulty Level: {record['difficulty_level']}\n\n"
        f"{record['query']}"
    )


def build_query(record: dict) -> str:
    return format_query(retrieval_record(record))
