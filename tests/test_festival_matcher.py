from server.setlist.festival_matcher import (
    festival_search_names,
    normalize_name,
    score_festival_match,
)


def test_normalize_ignores_spacing_and_punctuation():
    assert normalize_name("Pentaport Rock Festival!") == normalize_name("Pentaport-Rock Festival")


def test_known_korean_alias_finds_english_festival_metadata():
    item = {"festival": {"name": "Incheon Pentaport Rock Festival"}}
    assert score_festival_match(item, "펜타포트") >= 0.9


def test_known_english_alias_finds_korean_festival_metadata():
    item = {"festival": {"name": "서울 재즈 페스티벌"}}
    assert score_festival_match(item, "Seoul Jazz Festival") >= 0.9


def test_venue_can_match_only_when_it_explicitly_contains_festival_name():
    item = {"festival": None, "venue": {"name": "Incheon Pentaport Rock Festival"}}
    assert score_festival_match(item, "Pentaport") >= 0.9


def test_unrelated_festival_is_rejected():
    item = {"festival": {"name": "Summer Sonic"}, "venue": {"name": "Makuhari Messe"}}
    assert score_festival_match(item, "Pentaport") == 0.0


def test_short_generic_overlap_is_not_accepted():
    item = {"festival": {"name": "Summer Festival"}, "venue": {"name": "City Park"}}
    assert score_festival_match(item, "Summer") == 0.0


def test_search_names_include_known_aliases():
    names = festival_search_names("펜타포트")
    assert "Pentaport Rock Festival" in names
    assert names[0] == "펜타포트"


def test_stage_name_does_not_prove_festival_membership():
    item = {"festival": None, "venue": {"name": "Monster Energy Stage"}}
    assert score_festival_match(item, "펜타포트") == 0.0
