// A Kodi add-on's own window (Paragon Transit's speed dial: its 1080i XML), drawn as the window's XML says. It only
// draws; AddonWindow (addonwindow.py) has placed every control by Kodi's rules and filled in the script's labels, as
// `view`: images (stretched over their rectangle, Kodi's default aspect), buttons (their focus or no-focus texture,
// their label in the button: Kodi centres it in the whole button, or puts it textoffsetx in) and labels.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: !!view.open && !view.covered

    property var view: ({ open: false })
    property string fontFamily: "Bebas Neue"

    function file(path) { return path ? "file://" + path : "" }
    function halign(name) { return name === "center" ? Text.AlignHCenter : name === "right" ? Text.AlignRight
                                                                                             : Text.AlignLeft }

    Repeater {
        model: root.view.controls ? root.view.controls.length : 0
        Item {
            readonly property var control: root.view.controls[index] || ({})
            x: control.x || 0; y: control.y || 0; width: control.width || 0; height: control.height || 0
            Image {
                anchors.fill: parent
                visible: control.type === "image" && source != ""
                source: control.type === "image" ? root.file(control.texture) : ""
                asynchronous: false
            }
            Image {
                anchors.fill: parent
                visible: control.type === "button" && source != ""
                source: control.type !== "button" ? "" : root.file(control.focused ? control.focus_texture
                                                                                     : control.nofocus_texture)
            }
            KodiLabel {
                visible: (control.type === "label" || control.type === "button") && (control.font || 0) > 0
                // a button's label: across the button less textoffsetx each side (CGUILabel's max width); centred
                // in the whole button when it's centred
                x: control.type === "button" && control.align !== "center" ? (control.offset_x || 0) : 0
                width: control.type === "button" ? parent.width - 2 * (control.offset_x || 0) + (control.align === "center" ? 2 * (control.offset_x || 0) : 0)
                                                 : parent.width
                height: parent.height
                family: root.fontFamily
                font: control.font || 30
                align: root.halign(control.align)
                valign: control.aligny === "center" ? Text.AlignVCenter : Text.AlignTop
                color: control.type === "button" && control.focused ? control.focused_color : (control.color || "white")
                text: control.text || ""
            }
        }
    }
}
