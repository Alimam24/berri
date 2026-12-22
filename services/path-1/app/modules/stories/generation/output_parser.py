import json


class OutputParser:

    def parse(self, raw_response: str) -> dict:

        try:
            output = json.loads(raw_response)

            if not isinstance(output, dict):
                raise ValueError("Output must be a JSON object.")

            if set(output.keys()) != {"story", "question"}:
                raise ValueError(
                    "Output must contain exactly story and question."
                )

            for field in ("story", "question"):
                if not isinstance(output[field], str):
                    raise ValueError(
                        f"{field} must be a string."
                    )

                if not output[field].strip():
                    raise ValueError(
                        f"{field} must not be empty."
                    )

            return {
                "status": "success",
                "story": output["story"],
                "question": output["question"],
                "error": None
            }

        except (ValueError, TypeError) as error:

            return {
                "status": "parsing_error",
                "story": None,
                "question": None,
                "error": str(error)
            }