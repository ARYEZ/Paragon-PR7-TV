// Video Info: Paragon TV's script.paragontv.VideoInfo.xml at its 1920x1080 positions. It only draws;
// VideoInfo (videoinfo.py) decides what, as `view`. Pictures keep their shape, centred in their boxes
// (aspectratio keep); the whole window fades in and out over 0.2 s.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: opacity > 0
    opacity: view.open ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: 200 } }

    property var view: ({ open: false })
    property string media: ""
    property var shown: ({})                 // what's drawn, kept while it fades out
    onViewChanged: if (view.open) shown = view

    function file(path) { return path ? "file://" + path : "" }
    function art(name) { return root.media ? root.media + name : "" }

    component Badge: Image {
        y: 690; width: 345; height: 150
        fillMode: Image.PreserveAspectFit
    }

    Image { anchors.fill: parent; source: root.art("VID INFO BG.png") }
    Image {
        x: 68; y: 630; width: 488; height: 330
        fillMode: Image.PreserveAspectFit
        source: root.file(root.shown.landscape)
    }
    Badge { x: 575; source: root.file(root.shown.resolution) }
    Badge { x: 885; source: root.file(root.shown.audio_codec) }
    Badge { x: 1194; source: root.file(root.shown.channels) }
    Badge { x: 1502; source: root.file(root.shown.video_codec) }
}
