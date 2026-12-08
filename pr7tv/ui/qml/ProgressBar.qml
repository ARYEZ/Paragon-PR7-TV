// Kodi's background progress bar as skin.paragon draws it (720p DialogExtendedProgressBar.xml, window 151: a
// 1280x720 window here scaled to 1920x1080). A right-aligned horizontal grouplist at (55, 615), 1190 wide, 5 apart:
// an 840-wide group with the heading (30, 30 px up, FontSize_40, white) and the message (31, 40 px down,
// FontSize_26, 99white), both right-aligned, then the percentage (label 1, FontSize_110, its own width).
// Their heights are given empty (<height/>), so Kodi takes them to the window's bottom: the grouplist and the
// percentage 105 (720 - 615), the heading 135, the message 65, the text centred in that (the skin's default label
// is aligny center). Shadows 77000000. ProgressBar (progress.py) decides what, as `view`.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: !!view.open

    property var view: ({ open: false })
    property string fontFamily: "Bebas Neue"

    component Label: KodiLabel { family: root.fontFamily; shadow: "#77000000" }

    Item {
        width: 1280; height: 720
        transformOrigin: Item.TopLeft
        scale: 1.5
        Item {
            x: 55; y: 615; width: 1190; height: 105
            Label {
                id: percent
                x: parent.width - width; width: Math.max(1, textWidth); height: 105; font: 110 / 1.5
                valign: Text.AlignVCenter; text: (root.view.percent || 0) + "%"
            }
            Item {
                x: percent.x - 5 - 840; width: 840; height: 105
                Label {
                    y: -30; width: 840; height: 135; font: 40 / 1.5; align: Text.AlignRight; valign: Text.AlignVCenter
                    text: root.view.heading || ""
                }
                Label {
                    y: 40; width: 840; height: 65; font: 26 / 1.5; color: "#99ffffff"; align: Text.AlignRight
                    valign: Text.AlignVCenter; text: root.view.text || ""
                }
            }
        }
    }
}
