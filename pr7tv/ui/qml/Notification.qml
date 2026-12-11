// Kodi's notification as skin.paragon draws it (720p/DialogNotification.xml, a 1280x720 window,
// here scaled to 1920x1080): the background, the heading, the message and a small picture. The labels
// have no height or aligny in the window: the skin's default label gives them 30 and centre.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080

    property var note: null            // {heading, message, image} or null
    property string media: ""
    property string fontFamily: "Bebas Neue"
    // NotificationsAnimations (IncludesAnimations.xml): up 35 into place over 300 ms (quadratic out) and in over
    // 200 ms; down and out the same way. While it goes it shows the note it had (`drawn`); one note after another
    // changes in place.
    property var drawn: null
    onNoteChanged: if (note) drawn = note
    visible: toast.opacity > 0

    function file(path) { return path ? "file://" + path : "" }

    Item {
        id: toast
        // skin.paragon's 1280x720 coordinates; fonts there are drawn at their own size
        width: 1280; height: 720
        opacity: 0
        y: 35 * 1.5
        transformOrigin: Item.TopLeft
        scale: 1.5
        Image { anchors.fill: parent; source: root.media ? root.media + "NOTIFICATIONS BG.png" : "" }
        KodiLabel {
            x: 45 + 350; y: 645 - 155; width: 890; height: 30; font: 104 / 1.5; shadow: "black"; valign: Text.AlignVCenter
            family: root.fontFamily; scroll: true; text: root.drawn ? root.drawn.heading : ""
        }
        KodiLabel {
            x: 45 + 350; y: 645 - 95; width: 890; height: 30; font: 50 / 1.5; shadow: "black"; valign: Text.AlignVCenter
            family: root.fontFamily; color: "#99ffffff"; scroll: true; text: root.drawn ? root.drawn.message : ""
        }
        Image {
            x: 45 - 8; y: 645 - 216 + 11; width: 320; height: 180
            source: root.drawn ? root.file(root.drawn.image) : ""
        }
    }

    states: State {
        name: "open"; when: !!root.note
        PropertyChanges { target: toast; opacity: 1; y: 0 }
    }
    transitions: [
        Transition {
            to: "open"
            NumberAnimation { target: toast; property: "y"; duration: 300; easing.type: Easing.OutQuad }
            NumberAnimation { target: toast; property: "opacity"; duration: 200 }
        },
        Transition {
            from: "open"
            NumberAnimation { target: toast; property: "y"; to: 35 * 1.5; duration: 300; easing.type: Easing.OutQuad }
            NumberAnimation { target: toast; property: "opacity"; duration: 200 }
        }
    ]
}
