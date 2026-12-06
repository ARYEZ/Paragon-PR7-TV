// The sidebar: Paragon TV's script.paragontv.Sidebar.xml at its 1920x1080 positions. It only draws;
// Sidebar (sidebar.py) decides what, as `view`. The menu's words are in the background picture; the
// focused row is ptvButtonFocus.png with its name in black. Slides in and out over 0.3 s (the window's
// WindowOpen / WindowClose: 400 px, cubic; Kodi eases out).
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080

    property var view: ({ open: false })
    property string media: ""
    property string fontFamily: "Bebas Neue"

    function art(name) { return root.media ? root.media + name : "" }

    component Label: KodiLabel { family: root.fontFamily }

    Item {
        id: panel
        width: 1920
        height: 1080
        x: root.view.open ? 0 : -400
        visible: root.view.open || x > -400
        Behavior on x { NumberAnimation { duration: 300; easing.type: Easing.OutCubic } }

        // no width or height: the whole window (the picture is 1900x1200, stretched)
        Image { anchors.fill: parent; source: root.art("SIDEBAR BG.png") }

        // System.Time
        Label {
            x: 167; y: 75; width: 255; height: 180; font: 46; align: Text.AlignHCenter; valign: Text.AlignVCenter
            text: root.view.clock || ""
        }
        // VideoPlayer / MusicPlayer.TimeRemaining(hh:mm:ss), while something plays
        Label {
            x: 160; y: 830; width: 255; height: 180; font: 46; align: Text.AlignHCenter; valign: Text.AlignVCenter
            text: root.view.time_left || ""
        }

        // the menu list: rows 72 high from (162, 216); only the focused row is drawn
        Item {
            x: 162; y: 216 + 72 * (root.view.selected || 0); width: 259; height: 72
            Image { anchors.fill: parent; source: root.art("ptvButtonFocus.png") }
            Label {
                x: 0; y: 0; width: 259; height: 72; font: 38; color: "black"
                align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.label || ""
            }
        }
    }
}
