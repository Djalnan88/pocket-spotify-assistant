from server.setlist.routes import _as_setlist_list, _belongs_to_festival, _normalise_name


def test_festival_match_uses_festival_metadata():
    item = {
        "venue": {"name": "Olympic Park"},
        "festival": {"name": "Pentaport Rock Festival"},
    }
    assert _belongs_to_festival(item, "Pentaport")


def test_festival_match_can_use_venue_name():
    item = {
        "venue": {"name": "Incheon Pentaport Rock Festival"},
        "festival": None,
    }
    assert _belongs_to_festival(item, "Pentaport")


def test_festival_match_rejects_unrelated_venue():
    item = {
        "venue": {"name": "Olympic Park"},
        "festival": {"name": "Summer Sonic"},
    }
    assert not _belongs_to_festival(item, "Pentaport")


def test_festival_name_normalization_ignores_spaces_and_punctuation():
    assert _normalise_name("Pentaport Rock Festival!") == _normalise_name("Pentaport-Rock Festival")


def test_setlist_response_accepts_single_object_or_list():
    item = {"id": "abc"}
    assert _as_setlist_list(item) == [item]
    assert _as_setlist_list([item]) == [item]
    assert _as_setlist_list(None) == []
