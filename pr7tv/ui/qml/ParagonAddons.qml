// skin.paragon's Paragon Add-ons window (720p/Custom_ParagonAddons.xml, window 1115: 1280x720 scaled to 1920x1080).
// It only draws; ParagonAddons (paragonaddons.py) decides what, as `view`.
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

    component Label: KodiLabel { family: root.fontFamily }

    Item {
        width: 1280; height: 720
        transformOrigin: Item.TopLeft
        scale: 1.5
        Image { anchors.fill: parent; source: root.art("SETTINGS1 BG.png") }
        Label {
            x: 100; y: 200; width: 450; height: 40; font: 70 / 1.5; shadow: "black"; valign: Text.AlignVCenter
            text: "Paragon Add-ons"
        }
        Item {
            x: 100; y: 269; width: 450; height: 190; clip: true
            // grouplist 9000: glides 200 ms to keep the focused one in view; rows by count
            Item {
              y: -(root.view.offset || 0)
              Behavior on y { NumberAnimation { duration: 200 } }
              Repeater {
                model: root.view.rows ? root.view.rows.length : 0
                Item {
                    readonly property var modelData: root.view.rows[index] || ({})
                    y: (modelData.y || 0) + (root.view.offset || 0); width: 450; height: modelData.kind === "radio" ? 50 : 42
                    BorderImage { anchors.fill: parent; visible: modelData.focused; source: root.art("buttons/focus.png") }
                    Label {
                        x: modelData.kind === "radio" ? 40 : 70; width: 330; height: parent.height
                        font: (modelData.kind === "radio" ? 32 : 28) / 1.5; valign: Text.AlignVCenter
                        color: modelData.focused ? "black" : modelData.kind === "radio" ? "white" : "#77ffffff"
                        text: modelData.label || ""
                    }
                    Image {
                        visible: modelData.kind === "radio"
                        x: 405; y: 5; width: 40; height: 40
                        source: root.art(modelData.on ? (modelData.focused ? "buttons/radio_button_on_fo.png"
                                                                           : "buttons/radio_button_on_nf.png")
                                                      : "buttons/radio_button_off_fo.png")
                    }
                }
              }
            }
        }
    }
}
