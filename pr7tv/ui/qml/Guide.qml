// The guide: Paragon TV's script.paragontv.EPG.xml and the buttons EPGWindow adds to it, at its
// 1920x1080 positions. It only draws; Guide (guide.py) decides what, as `view`.
// Kodi places a right-aligned label given by <posx> with its right edge there, hence the x - width below.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: !!view.open

    property var view: ({ open: false })
    property string media: ""
    property string fontFamily: "Bebas Neue"

    function file(path) { return path ? "file://" + path : "" }
    function art(name) { return root.media ? root.media + name : "" }

    component Label: KodiLabel { family: root.fontFamily }

    readonly property var numberY: [293, 378, 463, 548, 633]
    readonly property var nameY: [293, 378, 463, 548, 631]
    readonly property var logoY: [231, 313, 398, 484, 568]

    Image { anchors.fill: parent; source: root.art("EPG BG.png") }

    // the header: date and time, top right (the group sits 10 px up)
    Label { x: 1891 - 800; y: -75; width: 800; height: 200; font: 26; align: Text.AlignRight; valign: Text.AlignVCenter; text: root.view.date || "" }
    Label { x: 1895 - 750; y: -10; width: 750; height: 200; font: 80; align: Text.AlignRight; valign: Text.AlignVCenter; text: root.view.clock || "" }

    // the half hours
    Repeater {
        model: 3
        Label {
            x: [400, 845, 1315][index]; y: 107; width: 270; height: 26; font: 30; valign: Text.AlignVCenter
            text: root.view.times ? root.view.times[index] : ""
        }
    }

    // separators, as placed in Paragon's window
    Image { x: 0; y: 547; width: 480; height: 61; source: root.art("ptv_separator.png"); mirrorVertically: true }
    Repeater {
        model: [548, 608, 668, 728, 788]
        Image { x: 0; y: modelData; width: 480; height: 61; source: root.art("ptv_separator.png") }
    }

    // the channels: number, then the logo, or the name when no logo is set (Kodi: the name shows
    // while the logo image has no file name; a logo that's named but missing shows nothing)
    Repeater {
        model: 5
        Item {
            property var row: root.view.rows ? root.view.rows[index] : null
            Label {
                x: 50 - 80; y: root.numberY[index]; width: 80; height: 42; font: 32; align: Text.AlignRight; valign: Text.AlignVCenter
                text: row ? String(row.number) : ""
            }
            Label {
                x: 75; y: root.nameY[index]; width: index == 4 ? 215 : 220; height: 42; font: 24; color: "#99ffffff"; valign: Text.AlignVCenter
                visible: !!row && !row.logo_set
                text: row ? row.name : ""
            }
            Image {
                x: 75; y: root.logoY[index]; width: 220; height: 115
                visible: !!row && !!row.logo
                source: row ? root.file(row.logo) : ""
            }
        }
    }

    // the grid: Paragon's buttons (text 10 px in, centred up and down, white with a faint shadow)
    Repeater {
        model: root.view.rows || []
        Repeater {
            property var row: modelData
            model: modelData.cells
            Item {
                x: modelData.x; y: row.y; width: modelData.width; height: 80
                Image {
                    anchors.fill: parent
                    source: root.art(modelData.focused ? "ptvButtonFocus.png" : "ptvButtonNoFocus.png")
                }
                KodiLabel {
                    x: 10; width: parent.width - 20; height: parent.height
                    family: root.fontFamily; font: 22; shadow: "#aa000000"; valign: Text.AlignVCenter
                    text: modelData.label
                }
            }
        }
    }

    // now
    Image { x: root.view.time_bar_x || 388; y: 197; width: 32; height: 580; source: root.art("ptvTimeBar.png") }

    // the selected show
    Label {
        x: 10; y: 717; width: 1255; height: 40; font: 60; valign: Text.AlignVCenter; shadow: "black"
        text: root.view.info ? root.view.info.title : ""
    }
    Label {
        x: 10; y: 767; width: 1210; height: 40; font: 22; valign: Text.AlignVCenter; color: "#99ffffff"
        text: root.view.info ? root.view.info.line2 : ""
    }
    Label {
        x: 10; y: 920; width: 1267; height: 190; font: 18; valign: Text.AlignTop; color: "#99ffffff"; wrap: true
        text: root.view.info ? root.view.info.plot : ""
    }
    Image {
        x: 1300; y: 703; width: 520; height: 330
        fillMode: Image.PreserveAspectFit
        opacity: 0.95
        source: root.view.info ? root.file(root.view.info.art) : ""
    }
}
