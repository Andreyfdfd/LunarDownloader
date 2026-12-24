import QtQuick
import QtQuick.Controls

AbstractButton {
    id: control

    property bool primary: false
    property bool selected: false
    property bool reducedMotion: false

    implicitHeight: 44
    implicitWidth: 120
    hoverEnabled: true

    scale: down && !reducedMotion ? 0.975 : 1

    Behavior on scale {
        enabled: !control.reducedMotion
        NumberAnimation {
            duration: control.down ? 100 : 230
            easing.type: Easing.OutCubic
        }
    }

    background: Rectangle {
        radius: 13

        color: control.primary
            ? (control.hovered ? "#FFE95A" : "#FFDF00")
            : control.selected
                ? "#29292F"
                : control.hovered ? "#222228" : "transparent"

        border.width: control.activeFocus ? 1 : 0
        border.color: "#FFDF00"

        Behavior on color {
            enabled: !control.reducedMotion
            ColorAnimation { duration: 180 }
        }
    }

    contentItem: Text {
        text: control.text
        font.family: "Segoe UI"
        font.pixelSize: 14
        font.weight: control.primary ? Font.DemiBold : Font.Normal

        color: !control.enabled
            ? "#74747D"
            : control.primary ? "#141414" : "#E8E8EC"

        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
}