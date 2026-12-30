"""The NAS watch (pr7tv.system.nas_watch): the server's shares taken off while it doesn't answer, so nothing waits on
it (the owner, 2026-12-30: Paragon Home stopped working with the NAS off), and put back when it answers."""

from pr7tv.system import nas_watch
from pr7tv.system.carry import fstab_with


def test_the_shares_are_read_from_the_boxs_fstab(tmp_path):
    fstab = tmp_path / "fstab"
    fstab.write_text(fstab_with("UUID=1 / ext4 defaults 0 1\n10.0.0.5:/x /elsewhere nfs defaults 0 0\n",
                                [("10.0.0.39:/mnt/user/TELEVISION", "/mnt/pr7tv/TELEVISION"),
                                 ("10.0.0.39:/mnt/user/MOVIES", "/mnt/pr7tv/MOVIES"),
                                 ("10.0.0.40:/mnt/user/MUSIC", "/mnt/pr7tv/MUSIC")]))
    assert nas_watch.mounts(str(fstab)) == [("10.0.0.39", "/mnt/pr7tv/TELEVISION"), ("10.0.0.39", "/mnt/pr7tv/MOVIES"),
                                            ("10.0.0.40", "/mnt/pr7tv/MUSIC")]       # not the box's own lines
    assert nas_watch.mounts(str(tmp_path / "none")) == []


def test_a_refused_knock_is_a_server_that_is_there():
    import socket
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    listener.close()                                   # nothing listening: refused at once
    assert nas_watch.knock("127.0.0.1", port, timeout=1.0)


def test_a_server_that_stops_answering_has_its_shares_taken_off_and_put_back():
    answering = {"10.0.0.39": True, "10.0.0.40": True}
    ran, said = [], []

    def run(command, **kwargs):
        ran.append(command)
        class Done:
            stdout = ("%s.%s\n" % (command[-1].strip("/").replace("/", "-"), command[2].split("=")[1])).encode() \
                if command[0] == "systemd-escape" else b""
            returncode = 0
        return Done()

    watch = nas_watch.NasWatch([("10.0.0.39", "/mnt/pr7tv/TELEVISION"), ("10.0.0.39", "/mnt/pr7tv/MOVIES"),
                                ("10.0.0.40", "/mnt/pr7tv/MUSIC")],
                               run=run, knock=lambda server: answering[server], notify=said.append)
    assert watch.check() == [] and not ran
    answering["10.0.0.39"] = False
    assert watch.check() == [] and not ran               # one miss: a blink, not a server that's gone
    assert watch.check() == ["10.0.0.39"] and watch.is_down("10.0.0.39") and not watch.is_down("10.0.0.40")
    acted = [command for command in ran if command[0] != "systemd-escape"]
    assert acted == [["umount", "-f", "-l", "/mnt/pr7tv/TELEVISION"],
                     ["systemctl", "stop", "--no-block", "mnt-pr7tv-TELEVISION.automount", "mnt-pr7tv-TELEVISION.mount"],
                     ["umount", "-f", "-l", "/mnt/pr7tv/MOVIES"],
                     ["systemctl", "stop", "--no-block", "mnt-pr7tv-MOVIES.automount", "mnt-pr7tv-MOVIES.mount"]]
    assert said == ["The server 10.0.0.39 isn't answering: channels that play from it are off until it's back"]
    ran.clear()
    assert watch.check() == [] and not ran               # once, not every round
    answering["10.0.0.39"] = True
    assert watch.check() == ["10.0.0.39"] and not watch.down
    assert [c for c in ran if c[0] != "systemd-escape"] == [
        ["systemctl", "start", "--no-block", "mnt-pr7tv-TELEVISION.automount"],
        ["systemctl", "start", "--no-block", "mnt-pr7tv-MOVIES.automount"]]
    assert said[-1] == "The server 10.0.0.39 is back"


def test_at_the_start_one_miss_is_enough_and_nothing_to_watch_starts_nothing():
    ran = []
    watch = nas_watch.NasWatch([("10.0.0.39", "/mnt/pr7tv/TELEVISION")],
                               run=lambda command, **kwargs: ran.append(command) or type("D", (), {"stdout": b""})(),
                               knock=lambda server: False)
    watch.start()
    try:
        assert watch.is_down("10.0.0.39")                # before the app has touched the shares
        assert ["umount", "-f", "-l", "/mnt/pr7tv/TELEVISION"] in ran
        # (systemd-escape gave nothing here: the name is made the same way)
        assert ["systemctl", "stop", "--no-block", "mnt-pr7tv-TELEVISION.automount", "mnt-pr7tv-TELEVISION.mount"] in ran
    finally:
        watch.stop()
    assert nas_watch.NasWatch([]).start()._thread is None


def test_a_library_scan_keeps_what_it_had_from_a_share_that_is_off(tmp_path):
    """The shares off leave empty folders: the 3 am scan must keep their shows, not drop them."""
    from pr7tv.engine.library import EPISODES, LibraryItem
    from pr7tv.engine.nfo import Mount
    from pr7tv.engine.station import Station
    off = tmp_path / "TELEVISION"
    off.mkdir()
    had = [LibraryItem(kind=EPISODES, file="nfs://10.0.0.39/mnt/user/TELEVISION/Show/1x01.mkv", title="Pilot")]
    scanner = lambda mount, errors: []
    assert Station._scan_mount(Mount(str(off), "nfs://10.0.0.39/mnt/user/TELEVISION"), scanner, had) == had
