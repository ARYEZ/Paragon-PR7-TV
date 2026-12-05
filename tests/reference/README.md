# The Paragon TV reference

A frozen copy of the Kodi add-on's channel builder (`resources/lib`), its
default settings and the Kodi stand-ins its own tests use, taken from
`ARYEZ/script.paragontv` at 2.5.55 (commit cd18a06). Unchanged, apart from
line endings (ChannelList.py was CRLF).

`tests/test_parity.py` runs it next to PR7-TV's engine on the same library and
checks that both write the same channels. When Paragon TV's builder changes on
purpose, copy the changed files in again and update the commit above.
