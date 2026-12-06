# The Paragon TV reference

A frozen copy of the Kodi add-on's channel builder, preset timer and guide
(`resources/lib`, EPGWindow.py for the guide), its
default settings and the Kodi stand-ins its own tests use, taken from
`ARYEZ/script.paragontv` at 2.5.55 (commit cd18a06). Unchanged, apart from
line endings (ChannelList.py and EPGWindow.py were CRLF).

`tests/test_parity.py` runs it next to PR7-TV's engine on the same library and
checks that both write the same channels; `tests/test_schedule.py` runs its
preset timer next to PR7-TV's scheduler through simulated days; `tests/test_guide.py` runs its
guide (`tests/reference_epg.py` stands in for Kodi's window, buttons and player) next to PR7-TV's. When Paragon TV's builder changes on
purpose, copy the changed files in again and update the commit above.
