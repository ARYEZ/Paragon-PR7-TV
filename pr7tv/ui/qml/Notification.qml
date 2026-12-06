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
    visible: !!note

    function file(path) { return path ? "file://" + path : "" }

    Item {
        // skin.paragon's 1280x720 coordinates; fonts there are drawn at their own size
        width: 1280; height: 720
        transformOrigin: Item.TopLeft
        scale: 1.5
        Image { anchors.fill: parent; source: root.media ? root.media + "NOTIFICATIONS BG.png" : "" }
        KodiLabel {
            x: 45 + 350; y: 645 - 155; width: 890; height: 30; font: 104 / 1.5; shadow: "black"; valign: Text.AlignVCenter
            family: root.fontFamily; text: root.note ? root.note.heading : ""
        }
        KodiLabel {
            x: 45 + 350; y: 645 - 95; width: 890; height: 30; font: 50 / 1.5; shadow: "black"; valign: Text.AlignVCenter
            family: root.fontFamily; color: "#99ffffff"; text: root.note ? root.note.message : ""
        }
        Image {
            x: 45 - 8; y: 645 - 216 + 11; width: 320; height: 180
            source: root.note ? root.file(root.note.image) : ""
        }
    }
}
