from server.setlist.routes import parse_timetable_text


def test_parse_timetable_sorts_by_start_time():
    entries, rejected = parse_timetable_text(
        "20:30 | Main | Artist C\n18:00 | Side | Artist A\n19:15 | Main | Artist B"
    )
    assert [entry["artist"] for entry in entries] == ["Artist A", "Artist B", "Artist C"]
    assert rejected == []


def test_parse_timetable_reports_invalid_lines():
    entries, rejected = parse_timetable_text(
        "18:00 | Main | Artist A\n25:00 | Main | Artist B\nnot a schedule"
    )
    assert len(entries) == 1
    assert len(rejected) == 2
    assert rejected[0]["reason"] == "Invalid 24-hour time"


def test_parse_timetable_accepts_tabs():
    entries, rejected = parse_timetable_text("18:00\tMain Stage\tArtist A")
    assert entries == [{"time": "18:00", "stage": "Main Stage", "artist": "Artist A"}]
    assert rejected == []
