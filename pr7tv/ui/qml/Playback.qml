// Playback, as skin.paragon draws it (720p windows: 1280x720, here scaled to 1920x1080): the panel
// (VideoOSD.xml's VideoOSDStyleDefault: "playback settings", Video and Audio), Kodi's settings page over it
// (DialogSettings.xml) and Kodi's slider pop-up (DialogSlider.xml). It only draws; Playback (playback.py)
// decides what, as `view`. While the pop-up is up, the page and the panel's buttons hide (their
// <visible> conditions) and only the panel's background stays.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: !!view.open || panel.opacity > 0

    property var view: ({ open: false })
    property var drawn: ({ open: false })     // what it showed last, while the panel slides away
    onViewChanged: if (view && view.open) drawn = view
    property string media: ""
    property string fontFamily: "Bebas Neue"

    readonly property var page: drawn.page || ({ open: false })
    readonly property var popup: view.popup || ({ open: false })
    property var shownPopup: ({})             // kept while it fades away
    onPopupChanged: if (popup.open) shownPopup = popup

    function art(name) { return root.media ? root.media + name : "" }

    component Label: KodiLabel { family: root.fontFamily }

    Item {
        width: 1280; height: 720
        transformOrigin: Item.TopLeft
        scale: 1.5

        // ---- the panel ------------------------------------------------------------------------
        Image { anchors.fill: parent; source: root.art("SETTINGS1 BG.png") }
        Item {
            // the panel's buttons (IncludesOSD's group, CommonDialogsAnimation): in from 35 above as the window
            // opens and back up as it closes; down 35 and out while the slider pop-up is up, and back
            id: panel
            opacity: 0
            y: -35
            states: [
                State { name: "shown"; when: !!root.view.open && !root.popup.open
                        PropertyChanges { target: panel; opacity: 1; y: 0 } },
                State { name: "hidden"; when: !!root.view.open && !!root.popup.open
                        PropertyChanges { target: panel; opacity: 0; y: 35 } }
            ]
            transitions: Transition {
                NumberAnimation { target: panel; property: "y"; duration: 300; easing.type: Easing.OutQuad }
                NumberAnimation { target: panel; property: "opacity"; duration: 200 }
            }
            Label {   // label 999 at (15 + 60, 170 + 33); a label's textoffsetx moves left-aligned text
                x: 75 + 40; y: 203; width: 585 - 40; height: 45; font: 70 / 1.5
                valign: Text.AlignVCenter; text: "playback settings"
            }
            Repeater {
                model: ["Video", "Audio"]
                Item {
                    x: 115; y: 270 + 50 * index; width: 285; height: 45
                    property bool focused: root.drawn.focus === (index === 0 ? "video" : "audio")
                    Image {
                        anchors.fill: parent; visible: !parent.focused
                        source: root.art("buttons/catbullet_nofo.png")
                    }
                    BorderImage {
                        anchors.fill: parent; visible: parent.focused
                        border { left: 30; right: 30 }
                        source: root.art("buttons/focus.png")
                    }
                    Label {
                        x: 40; width: 245; height: 45; font: 32 / 1.5; valign: Text.AlignVCenter
                        color: parent.focused ? "black" : "white"; text: modelData
                    }
                }
            }
        }

        // ---- a settings page ------------------------------------------------------------------
        Item {
            width: 1280; height: 720
            visible: !!root.view.open && !!root.page.open && !root.popup.open && !popupBox.visible
            Image { anchors.fill: parent; source: root.art("SETTINGS1 BG.png") }
            Label {
                x: 44; y: 200; width: 584; height: 40; font: 70 / 1.5; shadow: "#99000000"
                align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.page.heading || ""
            }
            Item {    // the settings (grouplist 5): 148 high, scrolled to keep the focused one in view
                x: 44; y: 279; width: 584; height: 148
                clip: true
                Item {
                    y: -(root.page.scroll || 0)
                    Behavior on y { NumberAnimation { duration: 200 } }
                    Repeater {
                        model: root.page.rows || []
                        Item {
                            id: row
                            y: modelData.top
                            width: 584
                            height: modelData.type === "slider" || modelData.type === "toggle" ? 40 : 50
                            property bool focused: root.page.focus === index
                            property color text: !modelData.enabled ? "#33ffffff" : focused ? "black"
                                                 : modelData.type === "toggle" ? "#99ffffff" : "white"
                            BorderImage {
                                anchors.fill: parent
                                border { left: 20; right: 20 }
                                source: root.art(row.focused ? "buttons/focus.png" : "buttons/MenuItemNF.png")
                            }
                            Label {     // the setting's name
                                x: modelData.type === "slider" ? 10 : 15
                                width: modelData.type === "toggle" ? 490 : 400; height: row.height
                                font: (modelData.type === "slider" || modelData.type === "toggle" ? 28 : 28) / 1.5
                                valign: Text.AlignVCenter; shadow: "#99000000"; color: row.text
                                text: modelData.label
                            }
                            Label {     // a button's value (label2), on the right
                                visible: modelData.type === "popup" || modelData.type === "list"
                                x: 15; width: 584 - 30; height: row.height; font: 28 / 1.5
                                align: Text.AlignRight; valign: Text.AlignVCenter; shadow: "#99000000"; color: row.text
                                text: visible ? modelData.value : ""
                            }
                            Item {      // sliderex: the bar (200x25, 10 from the right) and its value before it
                                visible: modelData.type === "slider"
                                Label {
                                    x: 10; width: 584 - 200 - 10 - 10 - 10; height: 40; font: 28 / 1.5
                                    align: Text.AlignRight; valign: Text.AlignVCenter; color: row.text
                                    text: modelData.type === "slider" ? modelData.value : ""
                                }
                                Image { x: 584 - 200 - 10; y: 7.5; width: 200; height: 25; source: root.art("osd/osd_slider_bg.png") }
                                Image {
                                    x: 584 - 200 - 10 + (200 - 25) * (modelData.fraction || 0); y: 7.5; width: 25; height: 25
                                    source: root.art(row.focused ? "osd/osd_slider_nib_fo.png" : "osd/osd_slider_nib_nf.png")
                                }
                            }
                            Image {     // a toggle's radio (60x82, 8 from the right edge, centred)
                                visible: modelData.type === "toggle"
                                x: 584 - 8 - 60; y: (40 - 82) / 2; width: 60; height: 82
                                fillMode: Image.PreserveAspectFit
                                source: modelData.type !== "toggle" ? ""
                                        : root.art(modelData.value ? (row.focused ? "buttons/radio_button_on_fo.png" : "buttons/radio_button_on_nf.png")
                                                                   : "buttons/radio_button_off_fo.png")
                            }
                        }
                    }
                }
            }
            Item {    // Close (button 29, Kodi's string 15067), alone in the grouplist at (108, 648)
                x: 108; y: 648; width: 170; height: 55
                property bool focused: root.page.focus === "close"
                Image { anchors.fill: parent; visible: parent.focused; source: root.art("buttons/focus.png") }
                Label {
                    width: 170; height: 55; font: 40 / 1.5; align: Text.AlignHCenter; valign: Text.AlignVCenter
                    color: parent.focused ? "black" : "#44ffffff"; text: "Close"
                }
            }
        }

        // ---- Kodi's slider pop-up -------------------------------------------------------------
        Item {
            id: popupBox
            x: 478; y: 40
            width: 325; height: 138
            opacity: 0
            visible: opacity > 0
            BorderImage {
                anchors.fill: parent
                border { left: 39; right: 39; top: 39; bottom: 39 }
                source: root.art("osd/volume/volume_bg.png")
            }
            Label {
                x: 25; y: 25; width: 275; height: 30; font: 20 / 1.5; color: "#d0d0d0"; shadow: "#77000000"
                align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.shownPopup.label || ""
            }
            Image { x: 42; y: 56; width: 240; height: 26; source: root.art("osd/osd_slider_bg_fo.png") }
            Image {
                x: 42 + (240 - 26) * (root.shownPopup.fraction || 0); y: 56; width: 26; height: 26
                source: root.art("osd/osd_slider_nib_fo.png")
            }
            Label {
                x: 25; y: 80; width: 275; height: 30; font: 20 / 1.5; color: "#d0d0d0"; shadow: "#77000000"
                align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.shownPopup.text || ""
            }
            states: State {
                name: "open"; when: !!root.popup.open
                PropertyChanges { target: popupBox; opacity: 1; y: 40 }
            }
            transitions: [
                Transition {
                    to: "open"
                    NumberAnimation { target: popupBox; property: "opacity"; duration: 250; easing.type: Easing.OutSine }
                    NumberAnimation { target: popupBox; property: "y"; from: 5; to: 40; duration: 300; easing.type: Easing.OutCubic }
                },
                Transition {
                    from: "open"
                    NumberAnimation { target: popupBox; property: "opacity"; duration: 300; easing.type: Easing.OutSine }
                    SequentialAnimation {
                        NumberAnimation { target: popupBox; property: "y"; from: 40; to: 5; duration: 350; easing.type: Easing.OutSine }
                        PropertyAction { target: popupBox; property: "y"; value: 40 }
                    }
                }
            ]
        }
    }
}
