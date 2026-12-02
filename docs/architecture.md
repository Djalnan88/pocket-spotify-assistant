# Architecture

## Design goals

- Keep Spotify account changes behind an explicit user confirmation.
- Preserve the source order of tracks within each selected setlist.
- Separate setlist discovery, Spotify matching, and playlist writing.
- Keep external integrations replaceable and independently testable.

## Request lifecycle

```text
Artist and optional year
        |
        v
Search setlist.fm concert records
        |
        v
User selects one performance
        |
        v
Fetch selected setlist and preserve song order
        |
        v
Match songs against Spotify
        |
        v
Preview (matched tracks + missing/ambiguous tracks)
        |
        v
User selects tracks and explicitly approves
        |
        v
Create private playlist and add tracks
        |
        v
Result (playlist URL + skipped tracks)
```

## Main modules

### Spotify integration

- `spotify/auth.py`: OAuth authorization URL, callback handling, token refresh.
- `spotify/client.py`: wrappers for search, playlist creation, and adding playlist items.
- Use current Spotify Web API endpoint and scope requirements at implementation time.

### Setlist integration

- `setlist/client.py`: setlist.fm API requests.
- `setlist/parser.py`: normalize setlist metadata and preserve original song order.
- `setlist/matcher.py`: find Spotify candidates and score title, artist, and version similarity.

### Playlist service

- `services/playlist_builder.py`: build a preview, validate approval, create the playlist, and add matched tracks while preserving order.

## Matching policy

- High-confidence matches are selected by default.
- Ambiguous matches are shown for review and are not automatically included.
- Missing Spotify tracks are listed and skipped.
- Live, remastered, acoustic, and studio versions should not be treated as interchangeable without checking source metadata.

## Security and privacy

- Secrets and OAuth tokens must be stored outside source control.
- Request only the Spotify OAuth scopes needed for the requested operation.
- Create private playlists by default.
- Never write to a user's Spotify account before explicit approval.
