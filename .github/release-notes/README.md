# Release summaries

`<version>.md` (`0.11.0.md`, no `v`): what a user notices in that version, in a few
lines. `release-please.yml` puts it above release-please's list on the GitHub release and
on its pre-releases (`scripts/prerelease.py notes`), which is what Home Assistant shows
when it offers the update, and what PlayGuard reads. Without the file, the list alone.

Write it in a pull request while `chore(main): release X.Y.Z` is open (its title gives
the version) and merge it before that one. Start with a `### ` heading, then a sentence
or two and a few bullets: an icon, a few words in bold, what changes for the user. Say
what they have to do last, if anything. English only, like the changelog.
