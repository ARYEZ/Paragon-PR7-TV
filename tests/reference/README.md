# The Paragon TV reference

A frozen copy of the Kodi add-on's channel builder and preset timer
(`resources/lib`), its
default settings and the Kodi stand-ins its own tests use, taken from
`ARYEZ/script.paragontv` at 2.5.55 (commit cd18a06). Unchanged, apart from
line endings (ChannelList.py was CRLF).

`tests/test_parity.py` runs it next to PR7-TV's engine on the same library and
checks that both write the same channels; `tests/test_schedule.py` runs its
preset timer next to PR7-TV's scheduler through simulated days. When Paragon TV's builder changes on
purpose, copy the changed files in again and update the commit above.
