from tokenization_lab.core.normalization import NormalizedText, normalize_text


def test_composition_and_case_expansion() -> None:
    assert normalize_text("Е\u0308İX") == NormalizedText(
        "ёi\u0307x", ((0, 2), (2, 3), (2, 3), (3, 4))
    )
    assert normalize_text("Е\u0308İX", lowercase=False) == NormalizedText(
        "ЁİX", ((0, 2), (2, 3), (3, 4))
    )


def test_reordered_combining_marks_and_repeated_components() -> None:
    assert normalize_text("e\u0327\u0301 e\u0301") == NormalizedText(
        "ȩ\u0301 é", ((0, 2), (2, 3), (3, 4), (4, 6))
    )
    assert normalize_text("e\u0301\u0327") == NormalizedText(
        "ȩ\u0301", ((0, 3), (1, 2))
    )


def test_stress_preserves_russian_letters_and_case() -> None:
    source = "Ё\u0301Й Е\u0308\u0301И\u0306 Е\u0301И"
    spans = ((0, 2), (2, 3), (3, 4), (4, 7), (7, 9), (9, 10), (10, 12), (12, 13))
    assert normalize_text(source) == NormalizedText("ёй ёй еи", spans)
    assert normalize_text(source, lowercase=False) == NormalizedText("ЁЙ ЁЙ ЕИ", spans)


def test_stress_before_other_marks_and_latin_accents() -> None:
    source = "е\u0301\u0308 и\u0301\u0306 café cafe\u0301"
    result = normalize_text(source)
    assert result.text == "ё й café café"
    assert result.spans[:3] == ((0, 3), (3, 4), (4, 7))
    assert result.spans[-1] == (16, 18)


def test_stress_extends_the_base_letter_not_the_intervening_mark() -> None:
    assert normalize_text("а\u0323\u0301!") == NormalizedText(
        "а\u0323!", ((0, 3), (1, 2), (3, 4))
    )


def test_stress_span_survives_nfc_composition() -> None:
    assert normalize_text("Е\u0308\u0323\u0301!") == NormalizedText(
        "ё\u0323!", ((0, 4), (2, 3), (4, 5))
    )


def test_alternate_and_repeated_stress_marks() -> None:
    assert normalize_text("и\u0341 а\u0301\u0301!") == NormalizedText(
        "и а!", ((0, 2), (2, 3), (3, 6), (6, 7))
    )
