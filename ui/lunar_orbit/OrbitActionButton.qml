import QtQuick
import QtQuick.Controls

Button {
    id: control

    property bool primary: false
    property bool reducedMotion: false

    implicitHeight: 40
    implicitWidth: Math.max(100, label.implicitWidth + 32)

    leftPadding: 16
    rightPadding: 16
    hoverEnabled: true

    contentItem: Text {
        id: label

        text: control.text
        font.pixelSize: 14
        font.weight: Font.Medium

        color: !control.enabled
            ? "#74747C"
            : control.primary ? "#111114" : "#F4F4F6"

        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    background: Rectangle {
        radius: 12

        color: {
            if (!control.enabled)
                return "#1A1A1F"

            if (control.primary)
                return control.down
                    ? "#D4B52C"
                    : control.hovered ? "#FFE95C" : "#FFDF00"

            return control.down
                ? "#34343C"
                : control.hovered ? "#29292F" : "#202025"
        }

        border.width: 1

        border.color: control.activeFocus
            ? "#FFDF00"
            : control.primary ? "transparent" : "#303036"

        Behavior on color {
            enabled: !control.reducedMotion

            ColorAnimation {
                duration: 180
            }
        }
    }

    scale: down && !reducedMotion ? 0.975 : 1

    Behavior on scale {
        enabled: !control.reducedMotion

        NumberAnimation {
            duration: control.down ? 100 : 220
            easing.type: Easing.OutCubic
        }
    }
}