// The home screen, as skin.paragon draws it (720p Home.xml, a 1280x720 window, here scaled to 1920x1080): PTVL BG.png,
// and the selected menu item's name under the PARAGON TV mark, FontSize_90, a black copy then a white one 3 px right and
// 4 px up (IncludesHome.xml HomeMenuWraplist). The label's group slides 35 px up and fades in on opening
// (HomeMenu_OpenCloseSlideAnimation: CommonVisibleEffect, 300 / 200 ms); the background (BackgroundItems46) doesn't.
// It only draws; Home (home.py) decides what, as `view`.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: !!view.open || menu.opacity > 0

    property var view: ({ open: false })
    property string media: ""
    property string fontFamily: "Bebas Neue"

    function art(name) { return root.media ? root.media + name : "" }

    component Label: KodiLabel { family: root.fontFamily }

    Item {
        width: 1280; height: 720
        transformOrigin: Item.TopLeft
        scale: 1.5

        Image { anchors.fill: parent; source: root.art("PTVL BG.png"); visible: !!root.view.open }

        Item {
            id: menu
            width: 1280; height: 720
            opacity: 0
            // HomeMenuExtraInfo: System.Time in the group at (668, 275), posx -835 posy -76, 1000x200, centred
            Label {
                x: 668 - 835; y: 275 - 76; width: 1000; height: 200; font: 200 / 1.5; color: "white"
                align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.time || ""
            }
            // System.Date: the group (668 - 17, 275 - 38), black at (-683, 170) and white at (-678, 175), 680x50
            Label {
                x: 651 - 683; y: 237 + 170; width: 680; height: 50; font: 50 / 1.5; color: "black"; shadow: "#ff0d0d0d"
                align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.date || ""
            }
            Label {
                x: 651 - 678; y: 237 + 175; width: 680; height: 50; font: 50 / 1.5; color: "white"; shadow: "#ff0d0d0d"
                align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.date || ""
            }
            // a label's box runs off the right edge (left 300, width 1280): centred on x 940, under the panel
            Label {
                x: 300; y: 443; width: 1280; height: 84; font: 90 / 1.5; color: "black"
                align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.label || ""
            }
            Label {
                x: 303; y: 439; width: 1280; height: 84; font: 90 / 1.5; color: "white"
                align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.label || ""
            }
        }
    }

    states: State {
        name: "open"; when: !!root.view.open
        PropertyChanges { target: menu; opacity: 1; y: 0 }
    }
    transitions: [
        Transition {
            to: "open"
            NumberAnimation { target: menu; property: "y"; from: 35; to: 0; duration: 300; easing.type: Easing.OutQuad }
            NumberAnimation { target: menu; property: "opacity"; duration: 200 }
        },
        Transition {    // CommonHiddenEffectTwo: down 35 over 300 ms (quadratic out) as it fades over 200
            from: "open"
            NumberAnimation { target: menu; property: "y"; from: 0; to: 35; duration: 300; easing.type: Easing.OutQuad }
            NumberAnimation { target: menu; property: "opacity"; duration: 200 }
        }
    ]
}
