// Kodi's volume bar as skin.paragon draws it (720p/DialogVolumeBar.xml, window 104, a 1280x720 window here
// scaled to 1920x1080): VOLUME BG.png over the whole window ("PARAGON MASTER VOLUME") and Player.Volume
// ("-12.0 dB") in FontSize_120, white over a black copy 5 px left and down; "Muted" (string 31300) at
// -60.0 dB, "passed" while the sound is passed through. The labels' group is at (45 - 465, 645 - 165), each
// label 1230 x 29, centred both ways. The line at (76, 952) is below the window and never shows.
// NotificationsAnimations: in and out, CommonVisibleEffect / CommonHiddenEffect (35 px slide in 300 ms,
// fade in 200 ms).
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080

    property var view: ({ open: false })     // {open, label: "-12.0 dB" / "Muted" / "passed"}
    property string media: ""
    property string fontFamily: "Bebas Neue"
    property string shown: ""                // the last label, kept while the bar fades out
    onViewChanged: if (view.open) shown = view.label
    visible: bar.opacity > 0

    Item {
        id: bar
        width: 1280; height: 720
        transformOrigin: Item.TopLeft
        scale: 1.5
        opacity: 0
        Image { anchors.fill: parent; source: root.media ? root.media + "VOLUME BG.png" : "" }
        KodiLabel {
            x: 45 - 465 - 5; y: 645 - 165 + 5; width: 1230; height: 29; font: 120 / 1.5; color: "black"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; family: root.fontFamily; text: root.shown
        }
        KodiLabel {
            x: 45 - 465 + (root.shown === "passed" ? -5 : 0); y: 645 - 165 + (root.shown === "passed" ? 5 : 0)
            width: 1230; height: 29; font: 120 / 1.5; color: "white"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; family: root.fontFamily; text: root.shown
        }
    }

    states: State {
        name: "open"; when: !!root.view.open
        PropertyChanges { target: bar; opacity: 1; y: 0 }
    }
    transitions: [
        Transition {
            to: "open"
            NumberAnimation { target: bar; property: "y"; from: 35 * 1.5; to: 0; duration: 300; easing.type: Easing.OutQuad }
            NumberAnimation { target: bar; property: "opacity"; duration: 200 }
        },
        Transition {
            from: "open"
            NumberAnimation { target: bar; property: "y"; from: 0; to: 35 * 1.5; duration: 300; easing.type: Easing.OutQuad }
            NumberAnimation { target: bar; property: "opacity"; duration: 200 }
        }
    ]
}
