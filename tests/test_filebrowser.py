"""On Demand's file browser (ui/filebrowser.py) moves as Kodi's CGUIDialogFileBrowser."""

from pr7tv.ui.filebrowser import FileBrowser


def _tree(tmp_path):
    tv = tmp_path / "TELEVISION"
    for path in ("Show 10/a.mkv", "Show 9/b.MP4", "Show 9/notes.txt", "Show 9/.hidden.mkv", "z.avi", "A.ts"):
        (tv / path).parent.mkdir(parents=True, exist_ok=True)
        (tv / path).write_bytes(b"")
    (tmp_path / "MOVIES").mkdir(exist_ok=True)
    return [("TELEVISION", str(tv), "nfs://h/TELEVISION"), ("MOVIES", str(tmp_path / "MOVIES"), "nfs://h/MOVIES/")]


def test_sources_folders_and_files(tmp_path):
    browser = FileBrowser(_tree(tmp_path))
    assert browser.view()["labels"] == ["MOVIES", "TELEVISION"]          # the sources, by name
    browser.down()
    assert browser.choose() is None
    # inside a source: "..", folders first, then the files the mask lets through, by name (numbers by value)
    assert browser.view()["labels"] == ["..", "Show 9", "Show 10", "A.ts", "z.avi"]
    browser.down()
    browser.choose()
    assert browser.view()["labels"] == ["..", "b.MP4"]                  # no .txt, no hidden file
    browser.back()                                                    # Backspace: up, on the folder
    assert browser.view()["labels"][browser.list.selected] == "Show 9"
    browser.list.select_item(0)
    browser.choose()                                                  # ".." from the source's folder: the root
    assert browser.view()["labels"] == ["MOVIES", "TELEVISION"] and browser.list.selected == 1
    browser.choose()
    for _ in range(3):
        browser.down()
    assert browser.choose() == "nfs://h/TELEVISION/A.ts" and not browser.open


def test_the_buttons(tmp_path):
    browser = FileBrowser(_tree(tmp_path))
    browser.down()
    browser.choose()
    assert not browser.save_enabled()                                 # a folder is focused: Save is off
    browser.left()
    assert browser.focus == "cancel"
    browser.left()
    assert browser.focus == "list"
    browser.up()                                                      # Up wraps round
    assert browser.view()["labels"][browser.list.selected] == "z.avi" and browser.save_enabled()
    browser.down()                                                    # Down off the end: the buttons
    assert browser.focus == "save"
    assert browser.choose() == "nfs://h/TELEVISION/z.avi"
    other = FileBrowser(_tree(tmp_path))
    other.left()
    assert other.focus == "cancel" and other.choose() is None and not other.open
    root = FileBrowser(_tree(tmp_path))
    root.back()                                                       # Backspace at the root closes
    assert not root.open
