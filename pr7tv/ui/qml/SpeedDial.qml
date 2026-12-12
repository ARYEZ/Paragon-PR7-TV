// The speed dial: Paragon TV's script.paragontv.SpeedDial.xml at its 1920x1080 positions (worked out
// by Kodi's rules: the slots' groups sit inside groups shifted to (30, 292) and (1510, -170)). It only
// draws; SpeedDial (speeddial.py) decides what, as `view`. A slot's picture fills 370x217 and is cropped
// (aspectratio "scale"); the focused slot's frame is drawn over it at (-4, -4), 385x230.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: !!view.open

    property var view: ({ open: false })
    property string media: ""

    function file(path) { return path ? "file://" + path : "" }
    function art(name) { return root.media ? root.media + name : "" }

    // the slots, shows then channels: their top left corners and frames
    readonly property var slotX: [30, 30, 30, 1510, 1510, 1510, 1510]
    readonly property var slotY: [292, 565, 838, 20, 293, 565, 840]
    readonly property var frames: ["focusshow.png", "focusshow.png", "focusshow.png",
                                   "focuschan1.png", "focuschan2.png", "focuschan3.png", "focuschan4.png"]

    Image { anchors.fill: parent; source: root.art("SPEED DIAL BG.png") }

    Repeater {
        model: 7
        Item {
            x: root.slotX[index]; y: root.slotY[index]
            // kept while the window is closed, so opening it again has nothing to load (the owner, 2026-12-12: an
            // odd pause opening the speed dial); decoded off the drawing thread, at the size it's drawn
            property string picture: ""
            property string wanted: !root.view.open ? picture
                : index < 3 ? (root.view.shows ? root.view.shows[index] : "")
                : (root.view.channels ? root.view.channels[index - 3] : "")
            onWantedChanged: picture = wanted
            Component.onCompleted: picture = wanted
            Image {
                width: 370; height: 217
                fillMode: Image.PreserveAspectCrop; clip: true
                asynchronous: true
                sourceSize: Qt.size(370, 217)
                source: root.file(parent.picture)
                visible: parent.picture !== ""
            }
            Image {
                x: -4; y: -4; width: 385; height: 230
                source: root.art(root.frames[index])
                visible: root.view.focus === index
            }
        }
    }
}
