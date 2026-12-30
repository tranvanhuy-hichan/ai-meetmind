LANGUAGES: dict[str, str] = {
    "vi": "Vietnamese",
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
    "zh": "Chinese",
    "fr": "French",
    "de": "German",
    "es": "Spanish",
    "th": "Thai",
}

_VI_CHARS = set("àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ")


def language_name(code: str) -> str:
    return LANGUAGES.get(code, code)


def guess_lang(text: str) -> str:
    letters = [character for character in text.lower() if character.isalpha()]
    if not letters:
        return "en"

    vietnamese_count = 0
    for letter in letters:
        if letter in _VI_CHARS:
            vietnamese_count += 1

    if vietnamese_count / len(letters) > 0.04:
        return "vi"
    return "en"
