# Architecture

## Design goals

- Keep Spotify account changes behind an explicit user confirmation.
- Preserve the source order of tracks within each setlist.
- Separate setlist discovery, schedule ordering, Spotify matching, and playlist writing.
- Make external integrations replaceable and independently testable.

## Request lifecycle

```text
User request
    |
    v
Intent / event identification
    |
    +--> General playlist request
    |        |
    |        v
    |    Track search
    |
    +--> Concert or festival request
             |
             v
         Setlist discovery
             |
             +--> Concert: preserve setlist order
             |
             +--> Festival: order artists by verified timetable
    |
    v
Spotify track matching
    |
    v
Preview (matched tracks + missing/ambiguous tracks)
    |
    v
Explicit user approval
    |
    v
Create private playlist and add tracks in batches
    |
    v
Result (playlist URL + skipped tracks)
```

## Planned modules

### Spotify integration

- `spotify/auth.py`: OAuth authorization URL, callback handling, token refresh.
- `spotify/client.py`: typed wrappers for search, playlist creation, and adding playlist items.
- Use the current Spotify Web API endpoint and scope requirements at implementation time. Spotify API policies and endpoint behavior can change.

### Setlist integration

- `setlist/setlist_fm.py`: search concert/setlist data from setlist.fm.
- `setlist/festival_schedule.py`: represent and order festival performances using a verified schedule source.
- `setlist/parser.py`: normalize song titles, artists, and original order.
- `setlist/matcher.py`: find Spotify candidates and score title/artist/version similarity.

### Playlist service

- `services/playlist_builder.py`: build a preview, validate approval, create the playlist, and add matched tracks while preserving order.

## Festival ordering policy

Initial default: chronological order by each act's scheduled start time, across stages. Each act's own songs retain the order reported by its setlist.

Overlapping performances must be handled explicitly. A later implementation should allow the user to choose a stage-specific ordering or select which simultaneous acts to include. The schedule source and its timezone must be retained with the preview.

## Missing and ambiguous tracks

- Missing Spotify tracks are skipped by default and listed in the final report.
- Ambiguous matches should be surfaced in the preview rather than silently choosing a low-confidence candidate.
- Live, remastered, acoustic, and studio versions should not be treated as interchangeable without checking the request and source metadata.

## Security and privacy

- Secrets and OAuth tokens must be stored outside source control.
- Request only the Spotify OAuth scopes needed for the requested operation.
- Create private playlists by default.
- Never write to a user's Spotify account before explicit approval.
