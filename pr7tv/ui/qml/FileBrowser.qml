// Kodi's file browser as skin.paragon draws it (720p FileBrowser.xml, a 1280x720 window, here scaled to
// 1920x1080). It only draws; FileBrowser (filebrowser.py) decides what, as `view`. The list's unfocused rows
// have their MenuItemNF.png drawn over the label (the skin lists the image after it). The content slides and
// fades (CommonDialogsAnimation); the background (BackgroundItems46) has no animation.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: !!view.open || content.opacity > 0 || slideOut.running

    property var view: ({ open: false })
    property string media: ""
    property string fontFamily: "Bebas Neue"

    function file(path) { return path ? "file://" + path : "" }
    function art(name) { return root.media ? root.media + name : "" }

    component Label: KodiLabel { family: root.fontFamily }

    component Button: Item {
        property string label: ""
        property bool focused: false
        property bool enabled: true
        y: 648; width: 160; height: 55
        BorderImage {
            anchors.fill: parent
            border { left: 10; right: 10 }
            source: root.art(parent.focused ? "dialogs/keyboard/focus.png" : "dialogs/keyboard/MenuItemNF.png")
        }
        Label {
            width: 160; height: 55; font: 40 / 1.5; align: Text.AlignHCenter; valign: Text.AlignVCenter
            color: !parent.enabled ? "#44ffffff" : parent.focused ? "black" : "#99dddddd"
            shadow: "#55000000"; text: parent.label
        }
    }

    Item {
        width: 1280; height: 720
        transformOrigin: Item.TopLeft
        scale: 1.5

        Image { anchors.fill: parent; source: root.art("PTVL BG.png") }

        Item {
            id: content
            width: 1280; height: 720
            opacity: 0

            Image {     // the playing show's genre (VideoPlayer.Genre), else Paragon Landscape v4.png
                x: 660; y: 196; width: 576; height: 314
                fillMode: Image.PreserveAspectFit
                source: root.view.genre ? root.file(root.view.genre) : root.art("Paragon Landscape v4.png")
            }

            Item {
                x: 28; y: 202; width: 617; height: 260
                clip: true
                Item {
                    y: -51 * (root.view.offset || 0)
                    Behavior on y { NumberAnimation { duration: 250; easing.type: Easing.OutQuad } }
                    Repeater {
                        model: root.view.labels || []
                        Item {
                            y: 51 * index
                            property bool focused: index === (root.view.offset || 0) + (root.view.cursor || 0)
                            property bool listFocused: root.view.focus === "list"
                            Label {
                                x: 10; width: 427; height: 47; font: 26 / 1.5; color: "#77ffffff"; shadow: "#99000000"
                                valign: Text.AlignVCenter; text: modelData; visible: !parent.focused
                            }
                            BorderImage {
                                width: 625; height: 41; visible: !parent.focused
                                border { top: 2; bottom: 2 }
                                source: root.art("MenuItemNF.png")
                            }
                            Image {
                                width: 620; height: 47; visible: parent.focused
                                source: root.art("buttons/focus.png")
                            }
                            Label {
                                x: 10; width: 427; height: 47; font: 26 / 1.5; color: "black"
                                shadow: parent.listFocused ? "transparent" : "#99000000"
                                valign: Text.AlignVCenter; text: modelData; visible: parent.focused
                            }
                        }
                    }
                }
            }

            // the scrollbar (60): only with more than a page; its nib only while it has the focus
            Item {
                x: 1255; y: 202; width: 25; height: 260
                visible: !!root.view.scrollable
                BorderImage {
                    anchors.fill: parent
                    border { top: 14; bottom: 14 }
                    source: root.art("osd_slider_bg.png")
                }
                Image {
                    visible: root.view.focus === "scroll"
                    width: 25; height: 25
                    fillMode: Image.PreserveAspectFit
                    y: (root.view.labels && root.view.labels.length > 5)
                       ? (260 - 25) * (root.view.offset || 0) / (root.view.labels.length - 5) : 0
                    source: root.art("osd_slider_nib_nf.png")
                }
            }

            Button {
                x: 168; label: "Save"; enabled: !!root.view.save_enabled
                focused: root.view.focus === "save"
            }
            Button {
                x: 168 + 160 + 5; label: "Cancel"
                focused: root.view.focus === "cancel"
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
            NumberAnimation { target: content; property: "y"; from: -35; to: 0; duration: 300; easing.type: Easing.OutQuad }
            NumberAnimation { target: content; property: "opacity"; duration: 200 }
        },
        Transition {
            from: "open"
            SequentialAnimation {
                id: slideOut
                NumberAnimation { target: content; property: "y"; from: 0; to: -35; duration: 300; easing.type: Easing.OutQuad }
                PropertyAction { target: content; property: "y"; value: 0 }
            }
            NumberAnimation { target: content; property: "opacity"; duration: 200 }
        }
    ]
}
