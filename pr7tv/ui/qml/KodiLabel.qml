// A Kodi label: text, optionally with a shadow 1 px down and right, cut off with "..." when too long.
// Sizes: Paragon's fonts are skin.paragon's (a 720p skin), and Kodi sizes fonts for the skin, not the
// window, so FontSize_N is 1.5 * N in these 1920x1080 windows. Pass `font: N` (the FontSize_ number).
import QtQuick

Item {
    property alias text: main.text
    property real font: 26                 // FontSize_N
    property string family: "Bebas Neue"
    property color color: "white"
    property color shadow: "black"
    property int align: Text.AlignLeft
    property int valign: Text.AlignVCenter
    property bool wrap: false

    Text {
        x: 1; y: 1; width: parent.width; height: parent.height
        visible: parent.shadow.a > 0
        text: main.text; color: parent.shadow; font: main.font
        horizontalAlignment: main.horizontalAlignment; verticalAlignment: main.verticalAlignment
        elide: main.elide; wrapMode: main.wrapMode; clip: main.clip
    }
    Text {
        id: main
        anchors.fill: parent
        color: parent.color
        font.family: parent.family
        font.pixelSize: Math.round(parent.font * 1.5)
        horizontalAlignment: parent.align
        verticalAlignment: parent.valign
        elide: parent.wrap ? Text.ElideNone : Text.ElideRight
        wrapMode: parent.wrap ? Text.WordWrap : Text.NoWrap
        clip: parent.wrap
    }
}
