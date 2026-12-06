// The whole screen: the picture (mpv's, drawn under this scene by video.py), then the overlay, the guide and
// notifications, drawn at 1920x1080 and scaled to the screen.
import QtQuick

Rectangle {
    id: screen
    color: video ? "transparent" : "black"
    property alias view: overlay.view
    property alias guide: guide.view
    property alias note: note.note
    property string media: ""
    property string fontFamily: "Bebas Neue"
    property string picture: ""        // a still, for screenshots
    property bool video: false         // mpv's picture is drawn under the scene (video.py): see-through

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
