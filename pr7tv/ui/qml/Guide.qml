// The guide: Paragon TV's script.paragontv.EPG.xml and the buttons EPGWindow adds to it, at its
// 1920x1080 positions. It only draws; Guide (guide.py) decides what, as `view`.
// Kodi places a right-aligned label given by <posx> with its right edge there, hence the x - width below.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    // the window fades in and out over 200 ms (EPG.xml's WindowOpen / WindowClose); while it fades out it keeps
    // showing what it showed last (`drawn`)
    opacity: view.open ? 1 : 0
    visible: opacity > 0
    Behavior on opacity { NumberAnimation { duration: 200 } }

    property var view: ({ open: false })
    property var drawn: ({ open: false })
    onViewChanged: if (view && view.open) drawn = view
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
    Label { x: 1891 - 800; y: -75; width: 800; height: 200; font: 26; align: Text.AlignRight; valign: Text.AlignVCenter; text: root.drawn.date || "" }
    Label { x: 1895 - 750; y: -10; width: 750; height: 200; font: 80; align: Text.AlignRight; valign: Text.AlignVCenter; text: root.drawn.clock || "" }

    // the half hours
    Repeater {
        model: 3
        Label {
            x: [400, 845, 1315][index]; y: 107; width: 270; height: 26; font: 30; valign: Text.AlignVCenter
            text: root.drawn.times ? root.drawn.times[index] : ""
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
            property var row: root.drawn.rows ? root.drawn.rows[index] : null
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

    // the grid: Paragon's buttons (text 10 px in, centred up and down, white with a faint shadow). Made per row by
    // count, so a key press changes what the cells show rather than making every cell again; the focused cell's
    // text runs along when it's too long (a Kodi button scrolls its label while focused)
    Repeater {
        model: 5
        Item {
            id: gridRow
            property var row: root.drawn.rows ? root.drawn.rows[index] : null
            Repeater {
                model: gridRow.row ? gridRow.row.cells.length : 0
                Item {
                    property var cell: gridRow.row && gridRow.row.cells[index] ? gridRow.row.cells[index] : ({})
                    x: cell.x || 0; y: gridRow.row ? gridRow.row.y : 0; width: cell.width || 0; height: 80
                    Image {
                        anchors.fill: parent
                        source: root.art(parent.cell.focused ? "ptvButtonFocus.png" : "ptvButtonNoFocus.png")
                    }
                    KodiLabel {
                        x: 10; width: parent.width - 20; height: parent.height
                        family: root.fontFamily; font: 22; shadow: "#aa000000"; valign: Text.AlignVCenter
                        scroll: !!parent.cell.focused
                        text: parent.cell.label || ""
                    }
                }
            }
        }
    }

    // now
    Image { x: root.drawn.time_bar_x || 388; y: 197; width: 32; height: 580; source: root.art("ptvTimeBar.png") }

    // the selected show
    Label {
        x: 10; y: 717; width: 1255; height: 40; font: 60; valign: Text.AlignVCenter; shadow: "black"; scroll: true
        text: root.drawn.info ? root.drawn.info.title : ""
    }
    Label {
        x: 10; y: 767; width: 1210; height: 40; font: 22; valign: Text.AlignVCenter; color: "#99ffffff"
        text: root.drawn.info ? root.drawn.info.line2 : ""
    }
    Label {
        x: 10; y: 920; width: 1267; height: 190; font: 18; valign: Text.AlignTop; color: "#99ffffff"; wrap: true
        autoscroll: true; scrollTime: 4000; scrollDelay: 6000; scrollRepeat: 6000
        text: root.drawn.info ? root.drawn.info.plot : ""
    }
    Image {
        x: 1300; y: 703; width: 520; height: 330
        fillMode: Image.PreserveAspectFit
        opacity: 0.95
        source: root.drawn.info ? root.file(root.drawn.info.art) : ""
    }
}
