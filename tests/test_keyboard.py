"""Kodi's on-screen keyboard (ui/keyboard.py): GUIDialogKeyboardGeneric's keys on skin.paragon's buttons."""

from pr7tv.ui.keyboard import Keyboard


def keys(keyboard):
    return {key["id"]: key for key in keyboard.view()["keys"]}


def test_the_keys_and_where_they_are():
    k = Keyboard("Scene name", "Movie")
    shown = keys(k)
    assert k.focus == 300 and shown[300]["focused"] and shown[300]["label"] == "enter"
    assert [shown[i]["label"] for i in (100, 109, 120, 140, 4149, 160, 4167, 4168, 4169)] == \
        ["1", "0", "q", "a", ":", "z", ".", "/", "@"]
    assert shown[4110]["label"] == "" and 4171 not in shown                # an empty key; 4171 hidden
    assert shown[400]["x"] == 251 and shown[400]["y"] == 279                # (230 + 21, 255 + 24)
    assert shown[100]["x"] == 251 + 52 and shown[8]["width"] == 102
    assert shown[305]["x"] == 251 + 102 + 4 + 11 * 52                       # 4171 hidden: BCK moves left
    assert shown[32]["x"] == 251 + 189 and shown[32]["width"] == 400


def test_typing_with_the_remote():
    k = Keyboard("Name", "")
    k.up()                                                    # Done -> FWD (306)
    assert k.focus == 306
    k.up(); k.up(); k.up()                                    # IP, .com, Backspace
    assert k.focus == 8
    k.down(); k.down(); k.left(); k.left()                    # .com, IP, then left along row 3
    assert k.focus == 4150
    k = Keyboard("Name", "")
    k.down()                                                  # Done -> row 1, its first button (Esc)
    assert k.focus == 400
    k.right(); k.down()                                       # 1 -> q
    assert k.focus == 120
    k.choose()
    for _ in range(9):
        k.left()
    assert k.focus == 302                                     # stops at the row's end: Shift
    k.choose(); k.right(); k.choose()                         # Shift, then Q, then lower case again
    k.choose()
    assert k.text == "qQq" and not k.shift
    k.left(); k.down(); k.choose()                            # Caps Lock stays
    k.right(); k.choose(); k.choose()
    assert k.text == "qQqAA"
    k.focus = 8
    k.choose()
    assert k.text == "qQqA"
    k.focus = 304
    k.choose()                                                # Symbols
    assert keys(k)[100]["label"] == ")" and keys(k)[4149]["label"] == "|"
    k.focus = 300
    assert k.choose() and k.done == "qQqA" and not k.open


def test_a_real_keyboard_and_the_cursor():
    k = Keyboard("Colour", "FF00", hidden=True)
    k.type("88")
    assert k.text == "FF0088" and k.view()["text"] == "******"
    k.focus = 305
    k.choose(); k.choose()
    k.backspace()
    assert k.text == "FF088" and k.cursor == 3
    k.focus = 4302                                            # ".com": no action in the skin, none here
    k.choose()
    assert k.text == "FF088"
    k.focus = 400
    assert k.choose() and k.done is None                      # Esc
