### Added
- `.github/npm-priority.txt` lists new npm packages to send ahead of the rest
  of npm's daily quota, in the order listed, each after its namespace's new
  skins package (#2004). It only reorders packages npm has never held.

### Fixed
- The proposal server removes a request's work folder before it answers, so a
  client never finds it still there (#2003).
