from server.setlist.nl_parser import parse_festival_request


def test_parse_korean_request_with_year_and_commas():
    result = parse_festival_request(
        "2026년 펜타포트에서 잔나비, 실리카겔, QWER 순서로 플레이리스트 만들어줘"
    )
    assert result["ok"] is True
    assert result["festival_name"] == "펜타포트"
    assert result["year"] == 2026
    assert result["artists"] == ["잔나비", "실리카겔", "QWER"]


def test_parse_korean_connective_artist_names_in_order():
    result = parse_festival_request(
        "펜타포트에서 잔나비랑 실리카겔 그리고 QWER 플레이리스트 만들어줘"
    )
    assert result["artists"] == ["잔나비", "실리카겔", "QWER"]


def test_parse_english_artist_separator():
    result = parse_festival_request(
        "Pentaport Festival에서 Jannabi, Silica Gel and QWER playlist 만들어줘"
    )
    assert result["festival_name"] == "Pentaport Festival"
    assert result["artists"] == ["Jannabi", "Silica Gel", "QWER"]


def test_parse_deduplicates_without_reordering():
    result = parse_festival_request(
        "펜타포트에서 잔나비, 실리카겔, 잔나비 플레이리스트 만들어줘"
    )
    assert result["artists"] == ["잔나비", "실리카겔"]


def test_parse_possessive_particle_before_playlist():
    result = parse_festival_request(
        "펜타포트에서 잔나비, 실리카겔의 플레이리스트 만들어줘"
    )
    assert result["artists"] == ["잔나비", "실리카겔"]


def test_missing_festival_marker_requests_clarification():
    result = parse_festival_request("잔나비랑 실리카겔 플레이리스트 만들어줘")
    assert result["ok"] is False
    assert "에서" in result["error"]


def test_empty_input_returns_error():
    result = parse_festival_request("   ")
    assert result["ok"] is False
