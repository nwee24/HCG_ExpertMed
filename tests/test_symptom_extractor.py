"""Kiểm thử bộ trích xuất triệu chứng SymptomExtractor (Bước d)."""

import json
from pathlib import Path

import pytest

from app.schemas import SymptomsFile
from app.symptom_extractor import SymptomExtractor

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "extractor_symptoms.json"


@pytest.fixture()
def extractor() -> SymptomExtractor:
    """Tạo SymptomExtractor từ danh mục triệu chứng giả trong tests/fixtures."""
    data = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    sym_file = SymptomsFile.model_validate(data)
    return SymptomExtractor(sym_file.symptoms)


def test_negation_with_comma_clause_split(extractor: SymptomExtractor):
    res = extractor.extract("tôi không bị sốt, không ho")
    assert res == {"sot": -1.0, "ho": -1.0}


def test_negation_stops_at_nhung(extractor: SymptomExtractor):
    res = extractor.extract("tôi không sốt nhưng ho")
    assert res == {"sot": -1.0, "ho": 1.0}


@pytest.mark.parametrize("phrase", ["không ngủ được", "khó ngủ", "khong ngu duoc"])
def test_insomnia_exceptions_are_positive(extractor: SymptomExtractor, phrase: str):
    res = extractor.extract(phrase)
    assert res == {"mat_ngu": 1.0}


def test_out_of_scope_phrase_returns_empty(extractor: SymptomExtractor):
    assert extractor.extract("tôi đang đói") == {}


def test_giat_minh_does_not_trigger_co_giat(extractor: SymptomExtractor):
    res = extractor.extract("tôi hay giật mình")
    assert "co_giat" not in res
    assert res == {}


def test_accentless_input_matches_symptom(extractor: SymptomExtractor):
    assert extractor.extract("toi bi dau dau") == {"dau_dau": 1.0}


def test_do_is_not_treated_as_negation(extractor: SymptomExtractor):
    assert extractor.extract("tôi đỡ sốt") == {"sot": 1.0}


def test_accented_input_does_not_fall_back_to_ascii_matching(extractor: SymptomExtractor):
    res = extractor.extract("họ nói chuyện")
    assert "ho" not in res
    assert res == {}


def test_sot_ruot_idiom_ignored(extractor: SymptomExtractor):
    res = extractor.extract("tôi sốt ruột")
    assert "sot" not in res
    assert res == {}


def test_double_negation_chua_het_vs_het(extractor: SymptomExtractor):
    assert extractor.extract("chưa hết sốt") == {"sot": 1.0}
    assert extractor.extract("hết sốt") == {"sot": -1.0}


def test_va_keeps_same_clause_negation(extractor: SymptomExtractor):
    assert extractor.extract("không sốt và ho") == {"sot": -1.0, "ho": -1.0}


def test_comma_breaks_clause_so_second_symptom_positive(extractor: SymptomExtractor):
    assert extractor.extract("không sốt, đau đầu") == {"sot": -1.0, "dau_dau": 1.0}


def test_negation_on_long_synonym_sot_cao(extractor: SymptomExtractor):
    res = extractor.extract("không bị sốt cao")
    assert res == {"sot": -1.0}


def test_edge_inputs_uppercase_punctuation_empty_and_very_long(extractor: SymptomExtractor):
    assert extractor.extract("") == {}
    assert extractor.extract("   ,,, ... !!!   ") == {}
    assert extractor.extract("TÔI   KHÔNG BỊ   SỐT cao,,,   NHƯNG   ĐAU ĐẦU!!!") == {
        "sot": -1.0,
        "dau_dau": 1.0,
    }

    long_text = ("bình thường " * 900) + "tôi bị ho"
    assert len(long_text) > 10000
    assert extractor.extract(long_text) == {"ho": 1.0}


def test_later_clause_overrides_earlier_opposite_clause_for_same_symptom(
    extractor: SymptomExtractor,
):
    assert extractor.extract("không sốt nhưng hơi sốt") == {"sot": 1.0}
    assert extractor.extract("bị sốt nhưng giờ hết sốt") == {"sot": -1.0}


def test_word_boundary_prevents_substring_false_positives(extractor: SymptomExtractor):
    assert extractor.extract("học bài") == {}
    assert extractor.extract("nhỏ bé") == {}


def test_symptom_implies_propagates_positive_but_not_negative():
    from app.schemas import Symptom

    ext = SymptomExtractor(
        [
            Symptom(id="ho", name="Ho", synonyms=["ho"], question="Bạn có ho không?"),
            Symptom(
                id="ho_khan",
                name="Ho khan",
                synonyms=["ho khan"],
                question="Bạn có ho khan không?",
                implies=["ho"],
            ),
            Symptom(id="sot", name="Sốt", synonyms=["sốt"], question="Bạn có sốt không?"),
            Symptom(
                id="sot_cao_dot_ngot",
                name="Sốt cao đột ngột",
                synonyms=["sốt cao đột ngột"],
                question="Bạn có sốt cao đột ngột không?",
                implies=["sot"],
            ),
        ]
    )

    # Dương tính -> tự động kéo theo triệu chứng rộng hơn
    assert ext.extract("ho khan và sốt cao đột ngột") == {
        "ho_khan": 1.0,
        "ho": 1.0,
        "sot_cao_dot_ngot": 1.0,
        "sot": 1.0,
    }

    # Phủ định -> KHÔNG suy ra phủ định cho triệu chứng rộng hơn
    neg_res = ext.extract("không ho khan")
    assert neg_res == {"ho_khan": -1.0}
    assert "ho" not in neg_res
