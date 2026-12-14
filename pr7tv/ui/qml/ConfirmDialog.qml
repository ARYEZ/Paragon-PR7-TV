// Kodi's yes/no and OK dialogs as skin.paragon draws them (720p DialogConfirm.xml, a 1280x720 window, here
// scaled to 1920x1080). It only draws; Confirm (confirm.py) decides what, as `view`. The headings have no
// height: the skin's default label gives them 30. The background has no animation: it's there until the
// rest has slid away.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: !!view.open || content.opacity > 0 || slideOut.running

    property var view: ({ open: false })
    property string media: ""
    property string fontFamily: "Bebas Neue"

    function art(name) { return root.media ? root.media + name : "" }

    component Label: KodiLabel { family: root.fontFamily }

    component Button: Item {
        property string label: ""
        property bool focused: false
        y: 628; width: 160; height: 55
        BorderImage {
            anchors.fill: parent
            border { left: 10; right: 10 }
            source: root.art(parent.focused ? "dialogs/keyboard/focus.png" : "dialogs/keyboard/MenuItemNF.png")
        }
        Label {
            width: 160; height: 55; font: 40 / 1.5; align: Text.AlignHCenter; valign: Text.AlignVCenter
            color: parent.focused ? "black" : "#99dddddd"; shadow: "#55000000"; text: parent.label
        }
    }

    Item {
        width: 1280; height: 720
        transformOrigin: Item.TopLeft
        scale: 1.5

        // BackgroundItems11: TRANSIT SLOT BG.png while Paragon Transit is on screen (its questions and its progress)
        Image { anchors.fill: parent; source: root.art(root.view.transit ? "TRANSIT SLOT BG.png" : "CONFIRM BG.png") }
        Label {
            x: 20; y: 205; width: 625; height: 30; font: 70 / 1.5; shadow: "black"; scroll: true; scrollSpeed: 20
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.heading || ""
        }
        // Kodi's progress dialog (the same window): the busy ring at (800, 208), 300 x 300, its two rings turning
        // opposite ways in 2.5 s, and System.Progressbar's percentage (FontSize_200) once above 0, white over a
        // black copy 3 px left and down
        Item {
            x: 800; y: 208; width: 300; height: 300
            visible: !!root.view.progress
            Image { anchors.fill: parent; fillMode: Image.PreserveAspectFit; source: root.art("dialogs/busy/static_busy.png") }
            Image {
                anchors.fill: parent; fillMode: Image.PreserveAspectFit; source: root.art("dialogs/busy/animation_1.png")
                RotationAnimation on rotation { from: 0; to: 360; duration: 2500; loops: Animation.Infinite; running: !!root.view.progress }
            }
            Image {
                anchors.fill: parent; fillMode: Image.PreserveAspectFit; source: root.art("dialogs/busy/animation_2.png")
                RotationAnimation on rotation { from: 0; to: -360; duration: 2500; loops: Animation.Infinite; running: !!root.view.progress }
            }
            Label {
                x: -53; y: 123; width: 400; height: 40; font: 200 / 1.5; color: "black"; shadow: "black"
                align: Text.AlignHCenter; valign: Text.AlignVCenter
                visible: (root.view.percent || 0) > 0; text: (root.view.percent || 0) + "%"
            }
            Label {
                x: -50; y: 120; width: 400; height: 40; font: 200 / 1.5; shadow: "black"
                align: Text.AlignHCenter; valign: Text.AlignVCenter
                visible: (root.view.percent || 0) > 0; text: (root.view.percent || 0) + "%"
            }
        }
        Label {     // textbox 9: its group sits at (-5, 350), the box 20 right and 81 up from there
            x: 15; y: 269; width: 615; height: 200; font: 30 / 1.5; color: "#99ffffff"; wrap: true
            autoscroll: true; scrollTime: 3000; scrollDelay: 4000; scrollRepeat: 5000
            align: Text.AlignHCenter; text: root.view.text || ""
        }

        Item {      // CommonDialogsAnimation
            id: content
            width: 1280; height: 720
            opacity: 0
            // (a second label 1 at (420, 270) keeps its "-": Kodi gives the heading to the first one only)
            Button {        // a progress dialog hides Yes
                x: root.view.yes_no === false ? 225 : 135; visible: !root.view.progress
                label: root.view.yes_label || (root.view.yes_no === false ? "OK" : "Yes")
                focused: !root.view.on_no
            }
            Button {        // alone (progress: Cancel) it sits where OK does
                x: root.view.progress ? 225 : 315; visible: root.view.yes_no !== false || !!root.view.progress
                label: root.view.no_label || "No"; focused: !!root.view.on_no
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
