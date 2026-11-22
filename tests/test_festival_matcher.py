from server.setlist.festival_matcher import (
    festival_search_names,
    normalize_name,
    score_festival_match,
)


def test_normalize_ignores_spacing_and_punctuation():
    assert normalize_name("Pentaport Rock Festival!") == normalize_name("Pentaport-Rock Festival")


def test_known_korean_alias_finds_english_festival_metadata():
    item = {"festival": {"name": "Incheon Pentaport Rock Festival"}, "venue": {"name": "Songdo Moonlight Festival Park"}}
    assert score_festival_match(item, "펜타포트") >= 0.9


def test_known_english_alias_finds_korean_festival_metadata():
    item = {"festival": {"name": "서울 재즈 페스티벌"}, "venue": {"name": "올림픽공원"}}
    assert score_festival_match(item, "Seoul Jazz Festival") >= 0.9


def test_venue_name_can_identify_festival_when_metadata_missing():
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



def test_pentaport_2026_stage_names_identify_festival():
    monster_energy = {"festival": None, "venue": {"name": "Monster Energy Stage"}}
    kb_kookmin = {"festival": None, "venue": {"name": "KB Kookmin Card Stage"}}
    assert score_festival_match(monster_energy, "펜타포트") >= 0.9
    assert score_festival_match(kb_kookmin, "펜타포트") >= 0.9


def test_page_title_identifies_pentaport_without_stage_alias():
    from server.setlist.festival_matcher import score_festival_match

    item = {
        "festival": None,
        "venue": {"name": "Monster Energy Stage"},
        "_page_title": "Sultan of the Disco at Pentaport Rock Festival 2026 Setlists",
    }
    assert score_festival_match(item, "펜타포트") >= 0.9


def test_page_title_extracts_event_name_without_year():
    from server.setlist.festival_matcher import score_festival_match

    item = {
        "venue": {"name": "Main Stage"},
        "_page_title": "Silica Gel at Pentaport Rock Festival | setlist.fm",
    }
    assert score_festival_match(item, "Pentaport") >= 0.9
