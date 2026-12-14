// The whole screen: the picture (mpv's, drawn under this scene by video.py), then the overlay (with the
// blackout over it, as Paragon TV adds it to the overlay window), the dialogs (guide, speed dial, sidebar, Kodi's select)
// and notifications, drawn at 1920x1080 and scaled to the screen.
import QtQuick

Rectangle {
    id: screen
    color: video ? "transparent" : "black"
    property alias view: overlay.view
    property alias guide: guide.view
    property alias note: note.note
    property alias sidebar: sidebar.view
    property alias speedDial: speedDial.view
    property alias select: selectDialog.view
    property alias selectRows: selectDialog.rows
    property alias confirm: confirmDialog.view
    property alias keyboard: keyboard.view
    property alias progressBar: progressBar.view
    property alias addonSettings: addonSettings.view
    property alias paragonAddons: paragonAddons.view
    property alias browser: fileBrowser.view
    property alias browserRows: fileBrowser.rows
    property alias playback: playbackScreens.view
    property alias favorite: overlay.favorite
    property alias episodes: episodes.view
    property alias videoInfo: videoInfo.view
    property alias home: home.view
    property alias volumeBar: volumeBar.view
    property alias sentry: sentry.view
    property alias addonWindow: addonWindow.view
    property bool blackout: false
    property string media: ""
    property string fontFamily: "Bebas Neue"
    property string picture: ""        // a still, for screenshots
    property bool video: false         // mpv's picture is drawn under the scene (video.py): see-through

    Image { anchors.fill: parent; source: screen.picture; fillMode: Image.PreserveAspectCrop; visible: source != "" }

    Item {
        width: 1920
        height: 1080
        transformOrigin: Item.TopLeft
        scale: Math.min(screen.width / 1920, screen.height / 1080)
        x: (screen.width - 1920 * scale) / 2
        y: (screen.height - 1080 * scale) / 2

        Overlay { id: overlay; media: screen.media; fontFamily: screen.fontFamily }
        Rectangle { anchors.fill: parent; color: "black"; visible: screen.blackout }   // black.png, 1920x1080
        Home { id: home; media: screen.media; fontFamily: screen.fontFamily }      // the television off
        ParagonAddons { id: paragonAddons; media: screen.media; fontFamily: screen.fontFamily }
        AddonSettings { id: addonSettings; media: screen.media; fontFamily: screen.fontFamily }
        Guide { id: guide; media: screen.media; fontFamily: screen.fontFamily }
        SpeedDial { id: speedDial; media: screen.media }
        VideoInfo { id: videoInfo; media: screen.media }
        Episodes { id: episodes; media: screen.media; fontFamily: screen.fontFamily }
        Sidebar { id: sidebar; media: screen.media; fontFamily: screen.fontFamily }
        Playback { id: playbackScreens; media: screen.media; fontFamily: screen.fontFamily }
        Sentry { id: sentry; media: screen.media; fontFamily: screen.fontFamily }      // Paragon Sentry, over all but dialogs
        AddonWindow { id: addonWindow; fontFamily: screen.fontFamily }      // Paragon Transit's speed dial
        SelectDialog { id: selectDialog; media: screen.media; fontFamily: screen.fontFamily }
        FileBrowser { id: fileBrowser; media: screen.media; fontFamily: screen.fontFamily }
        ConfirmDialog { id: confirmDialog; media: screen.media; fontFamily: screen.fontFamily }
        Keyboard { id: keyboard; media: screen.media; fontFamily: screen.fontFamily }
        ProgressBar { id: progressBar; fontFamily: screen.fontFamily }
        Notification { id: note; media: screen.media; fontFamily: screen.fontFamily }
        VolumeBar { id: volumeBar; media: screen.media; fontFamily: screen.fontFamily }
    }
}
