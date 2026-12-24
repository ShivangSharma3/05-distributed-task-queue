import re
from collections import Counter


def execute(task, text):
    if task == "slug":
        return re.sub(r"[\W_]+", "-", text.lower()).strip("-")
    if task == "unique-lines":
        return "\n".join(dict.fromkeys(text.splitlines()))
    if task == "analyze":
        words = re.findall(r"\w+", text.lower())
        top = ", ".join(f"{word} ({n})" for word, n in Counter(words).most_common(5))
        return f"{len(words)} words · {len(text)} characters\nTop words: {top or 'None'}"
    raise ValueError("Unknown task")
