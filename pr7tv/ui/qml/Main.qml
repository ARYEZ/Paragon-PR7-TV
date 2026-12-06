// The whole screen: the picture (from the video engine, behind), then the overlay, the guide and
// notifications, drawn at 1920x1080 and scaled to the screen.
import QtQuick

Rectangle {
    id: screen
    color: "black"
    property alias view: overlay.view
    property alias guide: guide.view
    property alias note: note.note
    property string media: ""
    property string fontFamily: "Bebas Neue"
    property string picture: ""        // a still, for screenshots and while there's no video engine

    Image { anchors.fill: parent; source: screen.picture; fillMode: Image.PreserveAspectCrop; visible: source != "" }

    Item {
        width: 1920
        height: 1080
        transformOrigin: Item.TopLeft
        scale: Math.min(screen.width / 1920, screen.height / 1080)
        x: (screen.width - 1920 * scale) / 2
        y: (screen.height - 1080 * scale) / 2

        Overlay { id: overlay; media: screen.media; fontFamily: screen.fontFamily }
        Guide { id: guide; media: screen.media; fontFamily: screen.fontFamily }
        Notification { id: note; media: screen.media; fontFamily: screen.fontFamily }
    }
}
