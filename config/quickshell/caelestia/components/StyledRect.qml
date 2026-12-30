import QtQuick

Rectangle {
    id: root

    property url backgroundImage: ""
    property real backgroundImageOpacity: 0.65
    property real backgroundImageZoom: 1.35

    color: "transparent"

    ClipRect {
        anchors.fill: parent
        radius: root.radius
        color: "transparent"
        visible: root.backgroundImage.toString().length > 0

        Image {
            width: parent.width * root.backgroundImageZoom
            height: parent.height * root.backgroundImageZoom
            anchors.centerIn: parent
            source: root.backgroundImage
            fillMode: Image.PreserveAspectCrop
            opacity: root.backgroundImageOpacity
            asynchronous: true
            cache: true
            smooth: true
            mipmap: true
        }
    }

    Behavior on color {
        CAnim {}
    }
}
