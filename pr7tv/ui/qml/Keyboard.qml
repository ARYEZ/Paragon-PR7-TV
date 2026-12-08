// Kodi's on-screen keyboard as skin.paragon draws it (720p DialogKeyboard.xml, window 103: a 1280x720 window,
// here scaled to 1920x1080). It only draws; Keyboard (keyboard.py) decides what, as `view`, with each key's
// place already worked out. KEYBOARD BG.png (BackgroundItems22); the heading (311, FontSize_36, centred) and
// the text (312, FontSize_28, 99white, centred); the keys (KeyboardButton: 48 high, MenuItemNF.png / focus.png
// with 6,8,6,8 borders, font14 = Roboto 22, white / black when focused, centred, text offset 10, 5).
// CommonDialogsAnimation: in from 35 px above (0.3 s) fading in (0.2 s), out the same way.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: !!view.open || content.opacity > 0

    property var view: ({ open: false })
    property string media: ""
    property string fontFamily: "Bebas Neue"

    function art(name) { return root.media ? root.media + name : "" }

    FontLoader { id: roboto; source: root.media ? root.media + "../fonts/Roboto-Regular.ttf" : "" }

    component Label: KodiLabel { family: root.fontFamily }

    Item {
        id: content
        width: 1280; height: 720
        transformOrigin: Item.TopLeft
        scale: 1.5
        opacity: 0

        Image { anchors.fill: parent; source: root.art("KEYBOARD BG.png") }
        Label {
            x: 245; y: 190; width: 785; height: 30; font: 36 / 1.5; align: Text.AlignHCenter
            text: root.view.heading || ""
        }
        Label {
            x: 245; y: 223; width: 800; height: 30; font: 28 / 1.5; color: "#99ffffff"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.text || ""
        }
        Repeater {
            model: root.view.keys || []
            Item {
                x: modelData.x; y: modelData.y; width: modelData.width; height: 48
                BorderImage {
                    anchors.fill: parent
                    border { left: 6; right: 6; top: 8; bottom: 8 }
                    source: root.art(modelData.focused ? "dialogs/keyboard/focus.png" : "dialogs/keyboard/MenuItemNF.png")
                }
                Text {
                    x: 10; y: 5; width: parent.width - 20; height: parent.height - 10
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    font.family: roboto.status === FontLoader.Ready ? roboto.font.family : root.fontFamily
                    font.pixelSize: 22
                    color: modelData.focused ? "black" : "white"
                    text: modelData.label
                }
            }
        }
    }

    states: State {
        name: "open"; when: !!root.view.open
        PropertyChanges { target: content; opacity: 1; y: 0 }
    }
    transitions: [
        Transition {
            to: "open"
            NumberAnimation { target: content; property: "y"; from: -35 * 1.5; to: 0; duration: 300; easing.type: Easing.OutQuad }
            NumberAnimation { target: content; property: "opacity"; duration: 200 }
        },
        Transition {
            from: "open"
            NumberAnimation { target: content; property: "y"; from: 0; to: -35 * 1.5; duration: 300; easing.type: Easing.OutQuad }
            NumberAnimation { target: content; property: "opacity"; duration: 200 }
        }
    ]
}
