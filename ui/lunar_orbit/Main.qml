import QtQuick.Dialogs as NativeDialogs
import QtQuick.Layouts
import Lunar.Mascot 1.0
import QtQuick.Window
import QtQuick
import QtQuick.Controls

ApplicationWindow {
    id: root

    width: 1280
    height: 800
    minimumWidth: 800
    minimumHeight: 600

    visible: true
    title: "Lunar Downloader — Orbit"
    color: "#111114"

    readonly property bool compact: width < 1040
    readonly property bool reducedMotion: orbit.reduced

    OrbitAtmosphere {
        anchors.fill: parent
        reducedMotion: root.reducedMotion

        windowAvailable:
            root.visible && root.visibility !== Window.Minimized
    }

    OrbitNav {
        id: navigation

        height: parent.height
        compact: root.compact
        currentIndex: orbit.section
        reducedMotion: root.reducedMotion

        onRequested: function(index) {
            if (index === 0 || index === 1) orbit.selectSource(index)
            orbit.navigate(index)
        }
    }

    Item {
        id: workspace

        x: navigation.width
        width: root.width - navigation.width
        height: root.height

        readonly property real gutter:
            root.compact ? 30 : 52

        readonly property real contentWidth:
            Math.min(width - gutter * 2, 1040)

        readonly property real contentLeft:
            (width - contentWidth) / 2

        Text {
            x: workspace.contentLeft
            y: 42

            text: [
                "ОБЗОР", "ИСТОЧНИК / YOUTUBE",
                "ИСТОЧНИК / ЯНДЕКС МУЗЫКА",
                "АКТИВНОСТЬ", "МЕДИАТЕКА", "ПАРАМЕТРЫ"
            ][orbit.section]

            font.pixelSize: 10
            font.letterSpacing: 2.4
            font.weight: Font.Medium
            color: "#9696A0"
        }

        OrbitButton {
            anchors.right: parent.right
            anchors.rightMargin: workspace.gutter
            y: 26

            width: 142
            text: orbit.reduced
                ? "Движение: выкл."
                : "Движение: вкл."

            reducedMotion: root.reducedMotion
            onClicked: orbit.toggleMotion()
        }

        Item {
            id: home

            anchors.fill: parent
            visible: orbit.section <= 2

            NativeDialogs.FileDialog {
                id: logPicker
                title: "Журнал Яндекс Музыки"
                nameFilters: ["Журналы (*.log)"]
                onAccepted: {
                    operations.analyzeYandex(selectedFile)
                    orbit.navigate(3)
                }
            }

            ColumnLayout {
                visible: orbit.section === 2
                x: workspace.contentLeft
                width: workspace.contentWidth
                y: Math.max(100, workspace.height * 0.23)
                spacing: 18
                Text {
                    text: "Яндекс Музыка"
                    font.pixelSize: root.compact ? 36 : 52
                    font.weight: Font.DemiBold
                    color: "#F2F2F5"
                }
                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    color: "#A6A6B0"
                    font.pixelSize: 15
                    text: "Загрузка разрешённых материалов через существующий backend. Требуется сохранённый токен DPAPI."
                }
                TextField { id: yandexUrl; Layout.fillWidth: true; placeholderText: "HTTPS-ссылка Яндекс Музыки" }
                TextField { id: yandexDestination; Layout.fillWidth: true; placeholderText: "Путь к существующей папке" }
                ComboBox { id: yandexQuality; model: ["aac", "flac", "mp3"] }
                CheckBox { id: yandexPermission; text: "Подтверждаю разрешение на загрузку" }
                OrbitActionButton {
                    text: "Скачать"
                    enabled: yandexPermission.checked && !!yandexUrl.text && !!yandexDestination.text
                    onClicked: {
                        operations.downloadYandex(yandexUrl.text, yandexDestination.text, yandexQuality.currentText, yandexPermission.checked)
                        yandexPermission.checked = false
                    }
                }
                OrbitActionButton {
                    text: "Проверить журнал .log"
                    primary: true
                    onClicked: logPicker.open()
                }

            }

            Item {
                id: hero
                visible: orbit.section !== 2

                x: workspace.contentLeft
                width: workspace.contentWidth

                y: Math.max(100, workspace.height * 0.23)

                Text {
                    id: eyebrow

                    text: "ВАША МУЗЫКА. ВАШИ ПРАВИЛА."
                    font.pixelSize: 11
                    font.letterSpacing: 2.2
                    color: "#C9AE63"
                }

                Text {
                    id: headline

                    y: 27
                    width: parent.width

                    text: orbit.section === 1
                        ? "Откройте YouTube."
                        : orbit.section === 2
                            ? "Найдите свою музыку."
                            : "Всё, что хочется\nсохранить."

                    font.family: "Segoe UI"
                    font.pixelSize: root.compact ? 42 : 57
                    font.weight: Font.DemiBold
                    font.letterSpacing: -1.7

                    lineHeight: 0.98
                    color: "#F2F2F5"
                    wrapMode: Text.WordWrap
                }

                Text {
                    id: description

                    y: headline.y + headline.height + 22
                    width: parent.width

                    text: "Найдите нужное медиа или вставьте ссылку."
                    font.family: "Segoe UI"
                    font.pixelSize: 15
                    color: "#A6A6B0"
                    wrapMode: Text.WordWrap
                }

                Rectangle {
                    id: searchSurface
                    objectName: "searchSurface"

                    y: description.y + description.height + 30
                    width: Math.min(parent.width, 760)
                    height: 70
                    radius: 21

                    color: "#202025"

                    border.width: 1
                    property color outlineColor: queryField.activeFocus
                        ? "#9B873D" : "#34343D"

                    border.color: outlineColor

                    Behavior on outlineColor {
                        enabled: !root.reducedMotion
                        ColorAnimation { duration: 180 }
                    }

                    Canvas {
                        width: 24
                        height: 24
                        x: 21
                        anchors.verticalCenter: parent.verticalCenter

                        onPaint: {
                            let c = getContext("2d")
                            c.reset()
                            c.strokeStyle = "#A6A6B0"
                            c.lineWidth = 1.7
                            c.lineCap = "round"
                            c.beginPath()
                            c.arc(10, 10, 6, 0, Math.PI * 2)
                            c.moveTo(14.5, 14.5)
                            c.lineTo(20, 20)
                            c.stroke()
                        }
                    }

                    TextField {
                        id: queryField
                        objectName: "queryField"

                        x: 55
                        width: parent.width - 181
                        height: parent.height

                        padding: 0
                        color: "#F4F4F6"
                        placeholderText: "Название, исполнитель или ссылка"
                        placeholderTextColor: "#888892"

                        font.family: "Segoe UI"
                        font.pixelSize: 15

                        text: orbit.query
                        background: Item {}

                        selectByMouse: true
                        onTextEdited: orbit.editQuery(text)
                        onAccepted: {
                        if (orbit.section === 0 || orbit.section === 1)
                            functionalSearch.submit(orbit.query)
                        else
                            orbit.submit()
                    }
                    }

                    OrbitButton {
                        anchors.right: parent.right
                        anchors.rightMargin: 10
                        anchors.verticalCenter: parent.verticalCenter

                        width: 106
                        height: 48
                        primary: true
                        enabled: orbit.query.trim().length > 0
                        reducedMotion: root.reducedMotion

                        text: "Найти"
                        onClicked: {
                        if (orbit.section === 0 || orbit.section === 1)
                            functionalSearch.submit(orbit.query)
                        else
                            orbit.submit()
                    }
                    }
                }

                Row {
                    y: searchSurface.y + searchSurface.height + 15
                    spacing: 6

                    Repeater {
                        model: ["Все источники", "YouTube", "Яндекс Музыка"]

                        delegate: OrbitButton {
                            required property int index
                            required property string modelData

                            width: index === 2 ? 132 : 120
                            height: 37
                            text: modelData
                            selected: orbit.source === index
                            reducedMotion: root.reducedMotion

                            onClicked: {
                                orbit.selectSource(index)
                                if (index === 2) orbit.navigate(2)
                                else if (index === 0) orbit.navigate(0)
                            }
                        }
                    }
                }

                Text {
                    y: searchSurface.y + searchSurface.height + 72
                    width: parent.width

                    visible: orbit.submitted
                    text: "Поиск YouTube"
                    color: "#C9AE63"
                    font.pixelSize: 13
                    wrapMode: Text.WordWrap
                }
            }

            Item {
                x: workspace.contentLeft
                y: workspace.height - 116
                width: workspace.contentWidth
                height: 70

                Rectangle {
                    width: parent.width
                    height: 1
                    color: "#29292F"
                }

                Text {
                    y: 20
                    text: "Недавняя активность"
                    color: "#DADAE0"
                    font.pixelSize: 15
                    font.weight: Font.Medium
                }

                Text {
                    y: 46
                    text: "Здесь появятся ваши загрузки."
                    color: "#797983"
                    font.pixelSize: 12
                }

                OrbitButton {
                    anchors.right: parent.right
                    y: 19
                    text: "История"
                    reducedMotion: root.reducedMotion
                    onClicked: orbit.navigate(4)
                }
            }
        }

        Item {
            anchors.fill: parent
            visible: orbit.section >= 3

            Text {
                x: workspace.contentLeft
                y: 120

                text: [
                    "Загрузки", "История", "Настройки"
                ][Math.max(0, orbit.section - 3)]

                font.family: "Segoe UI"
                font.pixelSize: 46
                font.weight: Font.DemiBold
                color: "#F4F4F6"
            }

            OrbitQueue {
                x: workspace.contentLeft
                y: 190
                width: workspace.contentWidth
                height: parent.height - y - 20
                visible: orbit.section === 3 || orbit.section === 4
                history: orbit.section === 4
            }
            Text {
                x: workspace.contentLeft
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 16
                width: workspace.contentWidth
                visible: orbit.section === 5
                color: "#9696A0"
                linkColor: "#C9B6FF"
                text: "Lunar Downloader · Код Lunar — <a href='license'>MIT</a> · Сторонние компоненты имеют свои лицензии."
                wrapMode: Text.WordWrap
                onLinkActivated: Qt.openUrlExternally(Qt.resolvedUrl("../../LICENSE"))
            }
            ColumnLayout {
                x: workspace.contentLeft
                y: 190
                width: workspace.contentWidth
                visible: orbit.section === 5
                spacing: 16

                Text {
                    text: "Поиск"
                    color: "#F4F4F6"
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                }

                Text {
                    Layout.fillWidth: true
                    text: "Количество результатов по умолчанию"
                    color: "#B8B8C0"
                    font.pixelSize: 15
                    wrapMode: Text.WordWrap
                }

                OrbitChoice {
                    objectName: "searchLimitChoice"
                    Layout.preferredWidth: 180
                    model: ["20", "50", "100", "500", "1000"]
                    currentIndex: [20, 50, 100, 500, 1000].indexOf(
                        functionalSearch.searchLimit
                    )
                    onActivated: function(index) {
                        functionalSearch.setSearchLimit(
                            [20, 50, 100, 500, 1000][index]
                        )
                    }
                }

                Text {
                    Layout.fillWidth: true
                    text: "Результаты появляются постепенно. "
                        + "Большие запросы могут занимать больше времени. "
                        + "Фактическое количество зависит от источника."
                    color: "#9696A0"
                    font.pixelSize: 14
                    wrapMode: Text.WordWrap
                }

                Text {
                    Layout.fillWidth: true
                    visible: functionalSearch.settingsError !== ""
                    text: functionalSearch.settingsError
                    color: "#E8A080"
                    wrapMode: Text.WordWrap
                }
            }
        }
    }

    Shortcut {
        sequence: "Ctrl+F" 

        onActivated: {
            orbit.navigate(0)
            queryField.forceActiveFocus()
        }
    }

    Shortcut {
        sequence: "Ctrl+J"
        onActivated: orbit.navigate(3)
    }

    Shortcut {
        sequence: "Ctrl+,"
        onActivated: orbit.navigate(5)
    }

    Shortcut {
        sequence: "Escape"
        onActivated: orbit.resetSearch()
    }

    LunarCatItem {
        id: lunarMascot
        objectName: "lunarMascot"

        width: Math.min(300, root.width * 0.24)
        height: width * 250 / 360

        anchors.right: parent.right
        anchors.rightMargin: 36
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 64

        z: 1

        visible: orbit.section === 0
                 && !orbit.submitted
                 && root.width >= 1100
                 && root.height >= 650

        motionEnabled: visible
                       && !root.reducedMotion
                       && root.visible
                       && root.visibility !== Window.Minimized
    }

    TapHandler {
        acceptedButtons: Qt.LeftButton
        gesturePolicy: TapHandler.DragThreshold

        enabled: lunarMascot.visible
                 && lunarMascot.motionEnabled

        onTapped: function(eventPoint, button) {
            let p = lunarMascot.mapFromItem(
                root.contentItem,
                eventPoint.position.x,
                eventPoint.position.y
            )

            lunarMascot.reactAt(p.x, p.y)
        }
    }


    Item {
        id: functionalSearchWorkspace
        objectName: "functionalSearchWorkspace"

        z: 20

        x: root.width < 1040 ? 76 : 196
        y: 0

        width: root.width - x
        height: root.height

        visible: functionalSearch.active
                 && (orbit.section === 0 || orbit.section === 1)

        Rectangle {
            anchors.fill: parent
            color: "#111114"
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.leftMargin: root.width < 1040 ? 20 : 36
            anchors.rightMargin: root.width < 1040 ? 20 : 36
            anchors.topMargin: 34
            anchors.bottomMargin: 24
            spacing: 24

            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                TextField {
                    id: functionalSearchInput
                    objectName: "functionalSearchInput"

                    Layout.fillWidth: true
                    Layout.preferredHeight: 52

                    text: functionalSearch.query
                    placeholderText: "Название или ссылка YouTube"
                    color: "#F4F4F6"
                    selectByMouse: true
                    font.pixelSize: 16
                    maximumLength: 2048

                    onTextEdited:
                        functionalSearch.edit(text)

                    onAccepted:
                        functionalSearch.submit(text)

                    background: Rectangle {
                        radius: 14
                        color: "#19191D"

                        border.color:
                            functionalSearchInput.activeFocus
                            ? "#8F7D24" : "#303036"
                    }
                }

                OrbitActionButton {

                    primary: true

                    reducedMotion: root.reducedMotion
                    Layout.preferredHeight: 52
                    text: "Найти"

                    onClicked:
                        functionalSearch.submit(
                            functionalSearchInput.text
                        )
                }
            }

            OrbitSearchResults {
                Layout.fillWidth: true
                Layout.fillHeight: true

                search: functionalSearch
                reducedMotion: root.reducedMotion
            }
        }

        opacity: visible ? 1 : 0

        Behavior on opacity {
            enabled: !root.reducedMotion

            NumberAnimation {
                duration: 260
                easing.type: Easing.OutCubic
            }
        }
    }

}