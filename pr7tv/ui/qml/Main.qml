// The whole screen: the picture (from the video engine, behind), then the overlay, scaled from 1920x1080.
import QtQuick

Rectangle {
    id: screen
    color: "black"
    property alias view: overlay.view
    property alias media: overlay.media
    property alias fontFamily: overlay.fontFamily
    property string picture: ""        // a still, for screenshots and while there's no video engine

    Image { anchors.fill: parent; source: screen.picture; fillMode: Image.PreserveAspectCrop; visible: source != "" }

    Overlay {
        id: overlay
        transformOrigin: Item.TopLeft
        scale: Math.min(screen.width / 1920, screen.height / 1080)
        x: (screen.width - 1920 * scale) / 2
        y: (screen.height - 1080 * scale) / 2
    }
}
