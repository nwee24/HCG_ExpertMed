"""Kiểm thử bao phủ từ đồng nghĩa cho toàn bộ 83 triệu chứng (có dấu, không dấu, phủ định)."""

import unicodedata
from pathlib import Path

from app.inference_engine import apply_extracted_symptoms, conclude, forward_chain
from app.knowledge_loader import load_and_validate
from app.symptom_extractor import SymptomExtractor
from app.working_memory import WorkingMemory

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"


def _strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def test_every_symptom_has_at_least_five_synonyms_covered_in_positive_accentless_and_negative():
    kb, res = load_and_validate(KNOWLEDGE_DIR, strict=True)
    assert res.errors == []
    extractor = SymptomExtractor(kb.symptoms.values())

    for sym in kb.symptoms.values():
        assert len(sym.synonyms) >= 5, f"{sym.id} chỉ có {len(sym.synonyms)} synonyms"
        matched_examples = 0

        for idx, phrase in enumerate(sym.synonyms[:5]):
            # 1) Câu khẳng định có dấu
            pos_res = extractor.extract(f"tôi bị {phrase}")
            assert pos_res.get(sym.id) == 1.0, (
                f"[{sym.id}] câu có dấu 'tôi bị {phrase}' -> {pos_res}"
            )

            # 2) Câu không dấu (luân phiên xen kẽ để bảo đảm phủ cả hai dạng)
            plain_phrase = _strip_accents(phrase)
            accentless_res = extractor.extract(f"toi bi {plain_phrase}")
            assert accentless_res.get(sym.id) == 1.0, (
                f"[{sym.id}] câu không dấu 'toi bi {plain_phrase}' -> {accentless_res}"
            )
            matched_examples += 1

        assert matched_examples >= 5

        # 3) Câu phủ định tương ứng -> CF -1.0 (tránh cụm tự thân chứa 'không')
        neg_phrase = next(
            (p for p in sym.synonyms if "không" not in p.lower() and p != "khó ngủ"),
            sym.synonyms[0],
        )
        neg_sentence = (
            "hiện tại tôi hết " + neg_phrase
            if "không" in neg_phrase.lower() or neg_phrase == "khó ngủ"
            else "tôi không bị " + neg_phrase
        )
        neg_res = extractor.extract(neg_sentence)
        assert neg_res.get(sym.id) == -1.0, (
            f"[{sym.id}] câu phủ định '{neg_sentence}' -> {neg_res}"
        )


def test_flu_bug_sentence_now_ranks_cum_mua_first():
    kb, _ = load_and_validate(KNOWLEDGE_DIR, strict=True)
    extractor = SymptomExtractor(kb.symptoms.values())
    text = "tôi bị sốt cao đột ngột, đau nhức người, ho khan"
    extracted = extractor.extract(text)

    assert extracted["sot_cao_dot_ngot"] == 1.0
    assert extracted["dau_nhuc_co_the"] == 1.0
    assert extracted["ho_khan"] == 1.0

    wm = WorkingMemory()
    apply_extracted_symptoms(wm, extracted, symptoms=kb.symptoms)
    fc = forward_chain(
        wm, kb.rules, kb.red_flags, include_draft=True, threshold=kb.config.premise_cf_threshold
    )
    conc = conclude(fc, kb.config)
    assert conc.diseases[0].fact_id == "cum_mua"
    assert conc.diseases[0].cf >= 0.6
