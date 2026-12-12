// Kodi's add-on settings dialog as skin.paragon draws it (720p DialogAddonSettings.xml, a 1280x720 window here scaled
// to 1920x1080). It only draws; AddonSettings (addonsettings.py) decides what, as `view`.
// SETTINGS BG.png (BackgroundItems51); the heading (20) at (-199, 200), 1075 x 50, FontSize_54, centred; the
// categories (grouplist 9) at (100, 270), 652 x 185, buttons 450 x 45 (catbullet_fo / catbullet_nofo, borders 30,
// FontSize_32, white / black, text 40 in); the current category, when the categories aren't focused, as focused at
// half alpha (Kodi's DoProcess). The settings (grouplist 2) at (698, 200), 515 x 303, 2 apart: 40 high,
// catbullet_fo (borders 20) focused, MenuItemNF.png (0,2) not, fontsize_26 text 10 in; buttons white, radio
// buttons / spins / sliders 99white, focused black, disabled 33white; the radio at 448 (Kodi: a 60 x 82 box, the square picture 60 x 60; the owner's choice: 52 x 52 on that centre); a heading (lsep)
// 50 high, white, 12 in. The scrollbar (60) at (1218, 200), 25 x 303: its background only (the skin gives the nib
// no picture unfocused). OK / Cancel / Defaults (grouplist 10001) at (70, 630), 20 apart, 51 high, FontSize_40,
// text 30 in, focus.png / catbullet_nofo_short / _medium. The whole window is hidden while a dialog it opened
// (the keyboard, a list) is up.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: !!view.open && !view.covered

    property var view: ({ open: false })
    property string media: ""
    property string fontFamily: "Bebas Neue"

    function art(name) { return root.media ? root.media + name : "" }
    function textColor(row, normal) { return !row.enabled ? "#33ffffff" : row.focused ? "black" : normal }

    component Label: KodiLabel { family: root.fontFamily }

    Item {
        width: 1280; height: 720
        transformOrigin: Item.TopLeft
        scale: 1.5

        Image { anchors.fill: parent; source: root.art("SETTINGS BG.png") }
        Label {
            x: -199; y: 200; width: 1075; height: 50; font: 54 / 1.5; shadow: "#99000000"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.heading || ""
        }

        // the categories
        Item {
            x: 100; y: 270; width: 652; height: 185; clip: true
            // a grouplist: it glides to keep the focused one in view (Kodi's default 200 ms); made by count, so a
            // key press changes what the rows show rather than making them again
            Item {
              y: -(root.view.sectionsOffset || 0)
              Behavior on y { NumberAnimation { duration: 200 } }
              Repeater {
                model: root.view.sections ? root.view.sections.length : 0
                Item {
                    readonly property var modelData: root.view.sections[index] || ({})
                    y: index * 47; width: 450; height: 45
                    readonly property bool lit: modelData.focused || modelData.current
                    opacity: modelData.current && !modelData.focused ? 0.5 : 1
                    BorderImage {
                        anchors.fill: parent; border { left: 30; right: 30 }
                        source: root.art(parent.lit ? "buttons/catbullet_fo.png" : "buttons/catbullet_nofo.png")
                    }
                    Label {
                        x: 40; width: 410; height: 45; font: 32 / 1.5; valign: Text.AlignVCenter
                        color: parent.lit ? "black" : "white"; text: modelData.label || ""
                    }
                }
              }
            }
        }

        // the settings
        Item {
            x: 698; y: 200; width: 515; height: 303; clip: true
            // a grouplist, as the categories: glides 200 ms; rows by count
            Item {
              y: -(root.view.scroll ? root.view.scroll.offset : 0)
              Behavior on y { NumberAnimation { duration: 200 } }
              Repeater {
                model: root.view.rows ? root.view.rows.length : 0
                Item {
                    readonly property var row: root.view.rows[index] || ({ kind: "sep", y: 0 })
                    y: row.y + (root.view.scroll ? root.view.scroll.offset : 0)
                    width: 515; height: row.kind === "lsep" ? 50 : row.kind === "sep" ? 0 : 40
                    readonly property bool control: row.kind !== "lsep" && row.kind !== "sep"
                    BorderImage {
                        anchors.fill: parent; visible: parent.control
                        border { left: parent.row.focused ? 20 : 0; right: parent.row.focused ? 20 : 0;
                                 top: parent.row.focused ? 0 : 2; bottom: parent.row.focused ? 0 : 2 }
                        source: root.art(parent.row.focused ? "buttons/catbullet_fo.png" : "MenuItemNF.png")
                    }
                    // a heading
                    Label {
                        visible: parent.row.kind === "lsep"
                        x: 12; width: 553; height: 50; font: 26 / 1.5; valign: Text.AlignVCenter; text: parent.row.label
                    }
                    // the label
                    Label {
                        visible: parent.control
                        x: 10; height: 40; font: 26 / 1.5; valign: Text.AlignVCenter
                        width: parent.row.kind === "bool" ? 400 : parent.row.kind === "slider" ? 300
                               : (parent.row.kind === "enum" || parent.row.kind === "labelenum") ? 350 : 480
                        color: root.textColor(parent.row, parent.row.kind === "bool" || parent.row.kind === "slider"
                                              || parent.row.kind === "enum" || parent.row.kind === "labelenum"
                                              ? "#99ffffff" : "white")
                        text: parent.row.label
                    }
                    // a button's value (label2), right-aligned
                    Label {
                        visible: parent.control && parent.row.kind !== "bool" && parent.row.kind !== "slider"
                                 && parent.row.kind !== "enum" && parent.row.kind !== "labelenum"
                        x: 10; width: 495; height: 40; font: 26 / 1.5; valign: Text.AlignVCenter; align: Text.AlignRight
                        color: root.textColor(parent.row, "white"); text: parent.row.value || ""
                    }
                    // a radio button: defaults.xml's 60 x 82 box, the picture kept square in it as Kodi keeps it
                    // (CGUIRadioButtonControl: AR_KEEP); stretched to 82 high it was too big, and the owner wanted
                    // it a size smaller than Kodi's still (2026-12-12): 52 x 52, on the same centre
                    Image {
                        visible: parent.row.kind === "bool"
                        x: 448 + 4; y: -21 + 5; width: 52; height: 72
                        fillMode: Image.PreserveAspectFit
                        opacity: parent.row.enabled ? 1 : 0.38
                        source: root.art(parent.row.on ? (parent.row.focused ? "buttons/radio_button_on_fo.png"
                                                                             : "buttons/radio_button_on_nf.png")
                                                       : "buttons/radio_button_off_fo.png")
                    }
                    // a spin: its value, then its two arrows
                    Item {
                        visible: parent.row.kind === "enum" || parent.row.kind === "labelenum"
                        anchors.fill: parent
                        Label {
                            x: 10; width: 449; height: 40; font: 26 / 1.5; valign: Text.AlignVCenter; align: Text.AlignRight
                            color: root.textColor(parent.parent.row, "#99ffffff"); text: parent.parent.row.value || ""
                        }
                        Image {
                            x: 467; y: -1; width: 20; height: 42
                            source: root.art(parent.parent.row.focused ? "buttons/arrow_down_fo.png" : "buttons/arrow_down_nf.png")
                        }
                        Image {
                            x: 489; y: -1; width: 20; height: 42
                            source: root.art(parent.parent.row.focused ? "buttons/arrow_up_fo.png" : "buttons/arrow_up_nf.png")
                        }
                    }
                    // a slider: its value, then the bar (150 x 20) and its nib
                    Item {
                        visible: parent.row.kind === "slider"
                        anchors.fill: parent
                        Label {
                            x: 10; width: 335; height: 40; font: 26 / 1.5; valign: Text.AlignVCenter; align: Text.AlignRight
                            color: root.textColor(parent.parent.row, "#99ffffff"); text: parent.parent.row.value || ""
                        }
                        Image { id: bar; x: 355; y: 10; width: 150; height: 20; source: root.art("osd/osd_slider_bg.png") }
                        Image {
                            x: bar.x + (bar.width - 20) * (parent.parent.row.fraction || 0); y: 10; width: 20; height: 20
                            source: root.art(parent.parent.row.focused ? "osd/osd_slider_nib_fo.png" : "osd/osd_slider_nib_nf.png")
                        }
                    }
                }
              }
            }
        }
        BorderImage {       // the scrollbar's background
            x: 1218; y: 200; width: 25; height: 303
            visible: (root.view.scroll || {}).total > 303
            border { top: 14; bottom: 14 }
            source: root.art("osd_slider_bg.png")
        }

        // OK / Cancel / Defaults
        Row {
            x: 70; y: 630; spacing: 20
            Repeater {
                model: root.view.buttons || []
                Item {
                    width: modelData.width; height: 51
                    BorderImage {
                        anchors.fill: parent; border { left: 20; right: 20 }
                        source: root.art(modelData.focused ? "buttons/focus.png"
                                         : index === 2 ? "buttons/catbullet_nofo_medium.png" : "buttons/catbullet_nofo_short.png")
                    }
                    Label {
                        x: 30; width: parent.width - 30; height: 51; font: 40 / 1.5; valign: Text.AlignVCenter
                        color: modelData.focused ? "black" : "#77ffffff"; text: modelData.label
                    }
                }
            }
        }
    }
}
